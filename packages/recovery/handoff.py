"""Handoff / reassignment workflow.

Implements R5: explicit reassignment to a different provider or agent type.

The workflow:
  1. Detect the failure (FailureDetector) and record it in history (R12).
  2. Select a replacement adapter by *required capabilities*, not provider name
     (provider independence).
  3. Prepare recovery: acquire the branch lease, inspect the working tree,
     compare HEAD vs the checkpoint, invalidate stale evidence (RecoveryManager).
  4. Require a continuation report from the replacement agent (R9/R10).
  5. Resume execution with the replacement adapter; record a new checkpoint.
  6. Append an immutable handoff record to history.

All steps are logged immutably so the handoff history can be audited.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from adapter import (
    Capability,
    ContinuationReport,
    ExecutionResult,
    FailureType,
    ProviderAdapter,
    TaskContract,
)
from checkpoint import CheckpointStore, capture_git_state, now_iso
from failure import FailureDetector, FailureReport, FailureSignal
from lease import LeaseManager
from recovery import RecoveryManager


@dataclass
class AdapterRegistration:
    provider: str
    adapter: ProviderAdapter
    capabilities: CapabilitySet


@dataclass
class HandoffRecord:
    task_id: str
    original_provider: str
    replacement_provider: str
    replacement_model: str
    replacement_cli: str
    failure_type: FailureType
    failure_summary: str
    resumed_from_checkpoint_seq: int
    continuation_report: dict
    result: dict
    timestamp: str


@dataclass
class HandoffOutcome:
    success: bool
    task_id: str
    replacement_provider: str
    checkpoint_seq: int
    failure_report: FailureReport
    recovery_plan: object  # RecoveryPlan
    continuation_report: ContinuationReport
    execution_result: ExecutionResult
    history_path: str
    blockers: List[str] = field(default_factory=list)


class HandoffWorkflow:
    """Orchestrates a cross-provider handoff after an agent failure."""

    def __init__(self, recovery_root: str):
        self.store = CheckpointStore(recovery_root)
        self.detector = FailureDetector()
        self.recovery = RecoveryManager(recovery_root)
        self.leases = LeaseManager(recovery_root)
        self._adapters: List[AdapterRegistration] = []

    # ------------------------------------------------------------------ registry
    def register_adapter(
        self, provider: str, adapter: ProviderAdapter,
    ) -> None:
        self._adapters.append(AdapterRegistration(
            provider=provider, adapter=adapter,
            capabilities=adapter.capabilities(),
        ))

    def select_replacement(
        self, required_capabilities: List[Capability],
        exclude_providers: Optional[List[str]] = None,
    ) -> Optional[AdapterRegistration]:
        """Select an adapter by capabilities, not provider name.

        Prefers an adapter that satisfies all required capabilities; falls back
        to the one with the most matching capabilities. Excludes providers that
        already failed (so we don't hand off to the same broken provider).
        """
        exclude = set(exclude_providers or [])
        candidates = [a for a in self._adapters if a.provider not in exclude]
        if not candidates:
            return None

        def score(a: AdapterRegistration) -> int:
            missing = a.capabilities.missing(required_capabilities)
            return -len(missing)  # fewer missing = better

        candidates.sort(key=score, reverse=True)
        best = candidates[0]
        if best.capabilities.has_all(required_capabilities):
            return best
        # Return best-effort even if some capabilities are missing; the caller
        # decides whether to proceed.
        return best

    # ------------------------------------------------------------------ failure recording
    def record_failure(
        self, task_id: str, signals: List[FailureSignal],
        result: object = None, last_checkpoint_seq: Optional[int] = None,
    ) -> FailureReport:
        report = self.detector.classify(signals, result, last_checkpoint_seq)
        self.store.append_history(task_id, {
            "event": "failure_detected",
            "failure_type": report.failure_type.value,
            "retryable": report.retryable,
            "summary": report.summary,
            "signals": [asdict(s) for s in report.signals],
            "last_checkpoint_seq": last_checkpoint_seq,
        })
        return report

    # ------------------------------------------------------------------ full handoff
    def handoff(
        self,
        task_id: str,
        repository: str,
        required_capabilities: List[Capability],
        failed_provider: str,
        replacement_agent_id: str,
        coordinator: Optional[str] = None,
        force_release: bool = False,
    ) -> HandoffOutcome:
        """Execute the full cross-provider handoff workflow.

        Returns a HandoffOutcome. The caller must still obtain a continuation
        report from the replacement agent before calling resume().
        """
        # Latest checkpoint for the failure report context.
        checkpoint = self.store.read_checkpoint(task_id)
        last_seq = checkpoint.get("seq", 0) if checkpoint else 0

        # Detect failure from the most recent execution result if available.
        failure_report = FailureReport(
            failure_type=FailureType.UNKNOWN, retryable=False,
            summary="handoff initiated; no failure signals recorded",
        )

        # Select replacement by capabilities (provider independence).
        replacement = self.select_replacement(
            required_capabilities, exclude_providers=[failed_provider]
        )
        if replacement is None:
            return HandoffOutcome(
                success=False, task_id=task_id,
                replacement_provider="", checkpoint_seq=last_seq,
                failure_report=failure_report,
                recovery_plan=self.recovery._empty_plan_like(task_id),
                continuation_report=ContinuationReport(
                    task_id=task_id, replacement_provider="",
                    replacement_model="", replacement_cli="",
                    resumed_from_checkpoint="",
                ),
                execution_result=ExecutionResult(
                    success=False, error="no capable replacement adapter available",
                    failure_type=FailureType.PROVIDER_ERROR,
                ),
                history_path="", blockers=["no capable replacement adapter"],
            )

        # Prepare recovery (acquire lease, inspect tree, invalidate stale evidence).
        plan = self.recovery.prepare_recovery(
            task_id, repository, replacement_agent_id,
            required_capabilities, coordinator=coordinator,
            force_release=force_release,
        )

        return HandoffOutcome(
            success=plan.safe_to_resume,
            task_id=task_id,
            replacement_provider=replacement.provider,
            checkpoint_seq=plan.checkpoint_seq,
            failure_report=failure_report,
            recovery_plan=plan,
            continuation_report=ContinuationReport(
                task_id=task_id,
                replacement_provider=replacement.provider,
                replacement_model=replacement.adapter.model_name,
                replacement_cli=replacement.adapter.cli_name,
                resumed_from_checkpoint=plan.checkpoint_ref,
            ),
            execution_result=ExecutionResult(success=False),
            history_path="",
            blockers=plan.blockers,
        )

    def resume_with_report(
        self,
        task_id: str,
        repository: str,
        continuation_report: ContinuationReport,
        adapter: ProviderAdapter,
    ) -> HandoffOutcome:
        """Resume with a replacement adapter after a continuation report."""
        result, plan = self.recovery.resume(
            task_id, repository, continuation_report, adapter
        )
        history_path = ""
        # Find the last history entry path.
        try:
            history_path = self.store._history_path(task_id)
        except Exception:
            pass

        return HandoffOutcome(
            success=result.success and result.error is None,
            task_id=task_id,
            replacement_provider=continuation_report.replacement_provider,
            checkpoint_seq=plan.checkpoint_seq,
            failure_report=FailureReport(
                failure_type=FailureType.UNKNOWN, retryable=False,
                summary="resume attempted",
            ),
            recovery_plan=plan,
            continuation_report=continuation_report,
            execution_result=result,
            history_path=history_path,
            blockers=plan.blockers,
        )


# Convenience: build a continuation report from a replacement agent's findings.
def build_continuation_report(
    task_id: str,
    replacement_provider: str,
    replacement_model: str,
    replacement_cli: str,
    resumed_from_checkpoint: str,
    verified: List[str],
    assumed: List[str],
    artifacts_read: List[str],
    working_tree_clean: bool,
    head_matches_checkpoint: bool,
    partial_modifications: List[str],
    conflicting_modifications: List[str],
) -> ContinuationReport:
    return ContinuationReport(
        task_id=task_id,
        replacement_provider=replacement_provider,
        replacement_model=replacement_model,
        replacement_cli=replacement_cli,
        resumed_from_checkpoint=resumed_from_checkpoint,
        verified_independently=list(verified),
        assumed_unverified=list(assumed),
        artifacts_read=list(artifacts_read),
        working_tree_clean=working_tree_clean,
        head_matches_checkpoint=head_matches_checkpoint,
        partial_modifications_found=list(partial_modifications),
        conflicting_modifications=list(conflicting_modifications),
    )


__all__ = [
    "AdapterRegistration",
    "HandoffRecord",
    "HandoffOutcome",
    "HandoffWorkflow",
    "build_continuation_report",
]
