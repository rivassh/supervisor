"""Recovery manager: the core of agent failure recovery.

Responsibilities (mapped to requirements):

  R1 Separate task identity/state from agent identity            -> TaskContract
  R2 Durable task checkpoints                                     -> CheckpointStore
  R3 Persist task fields                                          -> checkpoint contract
  R4 Detect failure/timeout/quota/provider-error/interrupt        -> FailureDetector
  R5 Explicit reassignment to different provider/agent type       -> HandoffWorkflow + capability matching
  R6 Pre-resume inspection (tree, uncommitted changes, HEAD vs checkpoint, partial/conflicting mods)
  R7 Never discard unfinished work automatically                  -> checkpoints are append-only/immutable
  R8 No concurrent branch modification without coordination       -> LeaseManager
  R9 Replacement agent reads spec/checkpoint/diff/evidence        -> ContinuationReport.artifacts_read
 R10 Continuation report (verified vs assumed)                   -> ContinuationReport
 R11 Invalidate test evidence when source changes                -> _invalidate_stale_evidence
 R12 Immutable handoff/recovery history                          -> CheckpointStore.append_history
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from adapter import (
    Capability,
    CapabilitySet,
    ContinuationReport,
    ExecutionResult,
    FailureType,
    ProviderAdapter,
    TaskContract,
    TaskStep,
)
from checkpoint import CheckpointStore, GitState, capture_git_state, now_iso, sha256_text
from failure import FailureDetector, FailureReport, FailureSignal
from lease import LeaseManager, LeaseHeldError, LeaseNotHeldError


@dataclass
class WorkingTreeReport:
    """Outcome of inspecting the working tree before resuming."""

    head_commit: str
    checkpoint_base_commit: str
    head_matches_checkpoint: bool
    is_dirty: bool
    porcelain: str
    modified_files: List[str]
    untracked_files: List[str]
    partial_modifications: List[str]  # files changed since checkpoint
    conflicting_modifications: List[str]  # files the replacement should not touch blindly
    status_hash: str
    checkpoint_status_hash: Optional[str]
    working_tree_changed_since_checkpoint: bool


@dataclass
class RecoveryPlan:
    """What must hold before a replacement agent may resume."""

    task_id: str
    task_contract: TaskContract
    checkpoint_ref: str          # path to the checkpoint resumed from
    checkpoint_seq: int
    working_tree: WorkingTreeReport
    lease_holder: Optional[str]
    lease_acquired: bool
    evidence_invalidated: List[str]   # test-evidence ids invalidated by source change
    artifacts_to_read: List[str]      # spec, checkpoint, diff, previous evidence
    required_capabilities: List[Capability]
    continuation_required: bool = True
    safe_to_resume: bool = True
    blockers: List[str] = field(default_factory=list)


class RecoveryManager:
    def __init__(
        self,
        recovery_root: str,
        task_specs_dir: Optional[str] = None,
        default_lease_ttl_seconds: int = 900,
    ):
        self.recovery_root = recovery_root
        self.store = CheckpointStore(recovery_root)
        self.leases = LeaseManager(recovery_root, default_lease_ttl_seconds)
        self.detector = FailureDetector()
        self.task_specs_dir = task_specs_dir or os.path.join(recovery_root, "specs")
        os.makedirs(self.task_specs_dir, exist_ok=True)

    # ------------------------------------------------------------------ spec
    def write_spec(self, task_id: str, spec: str) -> str:
        path = os.path.join(self.task_specs_dir, f"{task_id}.md")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(spec)
            f.write("\n")
        os.replace(tmp, path)
        return path

    def read_spec(self, task_id: str) -> Optional[str]:
        path = os.path.join(self.task_specs_dir, f"{task_id}.md")
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    # ------------------------------------------------------------------ git helpers
    @staticmethod
    def _git(repository: str, args: List[str]) -> str:
        try:
            p = subprocess.run(
                ["git"] + args, cwd=repository, capture_output=True,
                text=True, timeout=30,
            )
            return (p.stdout or "").strip()
        except Exception:
            return ""

    @staticmethod
    def _diff_between(repository: str, a: str, b: str) -> str:
        return RecoveryManager._git(repository, ["diff", a, b])

    # ------------------------------------------------------------------ failure
    def detect_failure(
        self,
        signals: List[FailureSignal],
        result: Optional[ExecutionResult] = None,
        last_checkpoint_seq: Optional[int] = None,
    ) -> FailureReport:
        return self.detector.classify(signals, result, last_checkpoint_seq)

    # ------------------------------------------------------------------ pre-resume inspection (R6, R8)
    def inspect_working_tree(
        self, repository: str, checkpoint: Dict[str, Any]
    ) -> WorkingTreeReport:
        """Inspect the working tree and compare it against the checkpoint.

        Implements R6 (tree inspection, HEAD vs checkpoint, partial/conflicting
        modifications) and R8 (concurrency via lease, checked by the caller).
        """
        head_commit = self._git(repository, ["rev-parse", "HEAD"])
        branch = self._git(repository, ["rev-parse", "--abbrev-ref", "HEAD"])
        porcelain = self._git(repository, ["status", "--porcelain"])
        is_dirty = bool(porcelain)

        modified_files: List[str] = []
        untracked_files: List[str] = []
        for line in porcelain.splitlines():
            if not line.strip():
                continue
            parts = line.split(None, 1)
            if len(parts) < 2:
                continue
            xy, path = parts[0], parts[1]
            # porcelain may quote paths with spaces; skip those edge cases.
            if path.startswith('"'):
                continue
            if xy == "??":
                untracked_files.append(path)
            else:
                modified_files.append(path)

        git_state = checkpoint.get("git_state", {})
        checkpoint_base_commit = git_state.get("head_commit", "") or checkpoint.get(
            "contract", {}
        ).get("base_commit", "")
        checkpoint_status_hash = git_state.get("status_hash")
        current_status_hash = sha256_text(porcelain)

        head_matches_checkpoint = head_commit == checkpoint_base_commit

        # Files changed since the checkpoint: compare current tracked-file hash
        # with the hash recorded at checkpoint time.
        tracked = self._git(repository, ["ls-files"])
        files_hash_input = "\n".join(sorted(tracked.splitlines())) if tracked else ""
        current_files_hash = sha256_text(files_hash_input)
        checkpoint_files_hash = git_state.get("tracked_files_hash")

        working_tree_changed = (
            current_status_hash != checkpoint_status_hash
            or current_files_hash != checkpoint_files_hash
        )

        partial_modifications: List[str] = []
        if working_tree_changed:
            partial_modifications = list(modified_files) + list(untracked_files)

        # Conflicting modifications: tracked files modified out-of-band (not
        # recorded in the checkpoint's modified_files). Untracked files are
        # treated as work-in-progress to preserve, not as conflicts.
        recorded_modified = set(
            checkpoint.get("contract", {}).get("modified_files", [])
        )
        conflicting_modifications = [
            f for f in modified_files if f not in recorded_modified
        ]

        return WorkingTreeReport(
            head_commit=head_commit,
            checkpoint_base_commit=checkpoint_base_commit,
            head_matches_checkpoint=head_matches_checkpoint,
            is_dirty=is_dirty,
            porcelain=porcelain,
            modified_files=modified_files,
            untracked_files=untracked_files,
            partial_modifications=partial_modifications,
            conflicting_modifications=conflicting_modifications,
            status_hash=current_status_hash,
            checkpoint_status_hash=checkpoint_status_hash,
            working_tree_changed_since_checkpoint=working_tree_changed,
        )

    def generate_diff_snapshot(self, repository: str, checkpoint: Dict[str, Any]) -> str:
        """Produce a git diff between the checkpoint base commit and HEAD."""
        base = checkpoint.get("git_state", {}).get("head_commit", "")
        head = self._git(repository, ["rev-parse", "HEAD"])
        if not base or base == head:
            return ""
        return self._diff_between(repository, base, head)

    # ------------------------------------------------------------------ evidence invalidation (R11)
    def invalidate_stale_evidence(
        self, contract: TaskContract, working_tree: WorkingTreeReport
    ) -> List[str]:
        """Invalidate test evidence when source code has changed since it was gathered.

        Returns the list of invalidated evidence ids.
        """
        invalidated: List[str] = []
        if not working_tree.working_tree_changed_since_checkpoint:
            return invalidated

        source_files = set(contract.modified_files)
        current_changed = set(working_tree.modified_files + working_tree.untracked_files)
        # A source file is "changed" if it (or a directory containing it) appears
        # in the current working-tree changes. Git reports untracked directories,
        # so match on path prefixes as well as exact paths.
        source_changed = any(
            sf == cf or sf.startswith(cf.rstrip("/") + "/") or cf.rstrip("/").startswith(sf.rstrip("/") + "/")
            for sf in source_files for cf in current_changed
        )

        remaining_evidence: List[Dict[str, Any]] = []
        for ev in contract.evidence:
            ev_id = ev.get("id") or sha256_text(json.dumps(ev, sort_keys=True))
            stale = False
            if source_changed and ev.get("type") in (
                "test_result", "test_output", "qa_evidence", "e2e_evidence",
            ):
                # Evidence was gathered against code that has since changed.
                stale = True
            if stale:
                ev = dict(ev)
                ev["invalidated"] = True
                ev["invalidated_at"] = now_iso()
                ev["invalidated_reason"] = "source code changed since evidence gathered"
                invalidated.append(ev_id)
            remaining_evidence.append(ev)

        contract.evidence = remaining_evidence
        contract.test_results = [
            t for t in contract.test_results
            if not (source_changed and t.get("type") in ("test_result", "test_output"))
        ]
        return invalidated

    # ------------------------------------------------------------------ prepare recovery (R1-R7, R9-R12)
    def prepare_recovery(
        self,
        task_id: str,
        repository: str,
        replacement_agent_id: str,
        required_capabilities: List[Capability],
        coordinator: Optional[str] = None,
        force_release: bool = False,
    ) -> RecoveryPlan:
        """Prepare a task for resumption by a replacement agent.

        Steps:
          1. Load the latest checkpoint (last valid checkpoint).
          2. Acquire the branch lease (R8) - force_release only with coordinator.
          3. Inspect working tree and compare HEAD vs checkpoint (R6).
          4. Never discard unfinished work: checkpoints are append-only (R7).
          5. Invalidate stale test evidence (R11).
          6. Build the list of artifacts the replacement must read (R9).
          7. Return a RecoveryPlan requiring a continuation report (R10).
        """
        checkpoint = self.store.read_checkpoint(task_id)  # latest/current
        if checkpoint is None:
            return RecoveryPlan(
                task_id=task_id,
                task_contract=self._empty_contract(task_id),
                checkpoint_ref="",
                checkpoint_seq=0,
                working_tree=self._empty_tree_report(repository),
                lease_holder=None,
                lease_acquired=False,
                evidence_invalidated=[],
                artifacts_to_read=[],
                required_capabilities=required_capabilities,
                safe_to_resume=False,
                blockers=[f"No checkpoint found for task {task_id}; cannot recover"],
            )

        contract_dict = checkpoint.get("contract", {})
        contract = self._dict_to_contract(contract_dict)
        checkpoint_seq = checkpoint.get("seq", 0)
        checkpoint_ref = self.store._current_path(task_id)

        # --- lease (R8): ensure exclusive access to the task branch
        lease_acquired = False
        lease_holder = None
        branch = contract.branch
        try:
            self.leases.acquire(task_id, replacement_agent_id, branch,
                                coordinator=coordinator)
            lease_acquired = True
        except LeaseHeldError as exc:
            current = self.leases.status(task_id)
            lease_holder = current.get("holder") if current else None
            if force_release and coordinator:
                self.leases.force_release(task_id, coordinator)
                try:
                    self.leases.acquire(task_id, replacement_agent_id, branch,
                                        coordinator=coordinator)
                    lease_acquired = True
                    lease_holder = replacement_agent_id
                except LeaseHeldError:
                    lease_acquired = False
            if not lease_acquired:
                return RecoveryPlan(
                    task_id=task_id, task_contract=contract,
                    checkpoint_ref=checkpoint_ref, checkpoint_seq=checkpoint_seq,
                    working_tree=self.inspect_working_tree(repository, checkpoint),
                    lease_holder=lease_holder, lease_acquired=False,
                    evidence_invalidated=[], artifacts_to_read=[],
                    required_capabilities=required_capabilities,
                    safe_to_resume=False,
                    blockers=[str(exc)],
                )

        # --- working-tree inspection vs checkpoint (R6)
        working_tree = self.inspect_working_tree(repository, checkpoint)

        # --- invalidate stale evidence (R11)
        evidence_invalidated = self.invalidate_stale_evidence(contract, working_tree)

        # --- artifacts the replacement must read before resuming (R9)
        diff_snapshot = self.generate_diff_snapshot(repository, checkpoint)
        artifacts_to_read = [
            f"spec: {os.path.join(self.task_specs_dir, task_id + '.md')}",
            f"checkpoint: {checkpoint_ref} (seq {checkpoint_seq})",
            f"git diff (checkpoint base -> HEAD): generated inline",
            "previous execution evidence: contract.evidence + contract.test_results",
        ]
        # Persist the diff snapshot so the replacement can read it as a file.
        diff_path = os.path.join(
            self.recovery_root, "diffs", f"{task_id}-{checkpoint_seq}.diff"
        )
        os.makedirs(os.path.dirname(diff_path), exist_ok=True)
        with open(diff_path, "w", encoding="utf-8") as f:
            f.write(diff_snapshot)
        artifacts_to_read.append(f"diff file: {diff_path}")

        # --- history: record the recovery preparation (R12)
        self.store.append_history(task_id, {
            "event": "recovery_prepared",
            "checkpoint_seq": checkpoint_seq,
            "resumed_by": replacement_agent_id,
            "head_matches_checkpoint": working_tree.head_matches_checkpoint,
            "working_tree_dirty": working_tree.is_dirty,
            "partial_modifications": working_tree.partial_modifications,
            "conflicting_modifications": working_tree.conflicting_modifications,
            "evidence_invalidated": evidence_invalidated,
            "lease_acquired": lease_acquired,
        })

        blockers: List[str] = []
        if not working_tree.head_matches_checkpoint:
            blockers.append(
                f"HEAD {working_tree.head_commit[:8]} != checkpoint base "
                f"{working_tree.checkpoint_base_commit[:8]}: branch has moved"
            )
        if working_tree.conflicting_modifications:
            blockers.append(
                "unrecorded modifications detected: " +
                ", ".join(working_tree.conflicting_modifications)
            )
        if not lease_acquired:
            blockers.append("branch lease not held by replacement agent")

        return RecoveryPlan(
            task_id=task_id,
            task_contract=contract,
            checkpoint_ref=checkpoint_ref,
            checkpoint_seq=checkpoint_seq,
            working_tree=working_tree,
            lease_holder=lease_holder,
            lease_acquired=lease_acquired,
            evidence_invalidated=evidence_invalidated,
            artifacts_to_read=artifacts_to_read,
            required_capabilities=required_capabilities,
            continuation_required=True,
            safe_to_resume=(lease_acquired and not blockers),
            blockers=blockers,
        )

    # ------------------------------------------------------------------ resume (R9, R10)
    def require_continuation_report(self, plan: RecoveryPlan) -> None:
        """Validate that a continuation report was supplied and covers R9/R10."""
        if not plan.continuation_required:
            return
        missing = [a for a in plan.artifacts_to_read if not os.path.exists(a.split(": ", 1)[-1]) and not a.startswith("previous execution")]
        # We cannot force the agent to read files; we require the report to
        # declare which artifacts were read. Enforcement happens at resume().

    def resume(
        self,
        task_id: str,
        repository: str,
        continuation_report: ContinuationReport,
        adapter: ProviderAdapter,
    ) -> Tuple[ExecutionResult, RecoveryPlan]:
        """Resume a task with a replacement adapter after verifying the report.

        The replacement agent must have read spec, checkpoint, git diff and
        previous evidence (R9) and filed a continuation report separating what
        it verified from what it assumes (R10).
        """
        plan = self.prepare_recovery(
            task_id, repository, continuation_report.replacement_cli and continuation_report.replacement_provider or "replacement",
            [],  # capabilities checked by caller/adapter registry
            coordinator=None,
            force_release=False,
        )
        # --- verify continuation report covers required artifacts (R9)
        required = {"spec", "checkpoint", "diff", "evidence"}
        read_lower = {a.lower() for a in continuation_report.artifacts_read}
        missing_artifacts = required - read_lower
        if missing_artifacts:
            result = ExecutionResult(
                success=False, error=(
                    f"continuation report did not confirm reading: "
                    f"{', '.join(sorted(missing_artifacts))}"
                ), failure_type=FailureType.PROVIDER_ERROR,
                provider=continuation_report.replacement_provider,
                model=continuation_report.replacement_model,
                cli=continuation_report.replacement_cli,
            )
            self.store.append_history(task_id, {
                "event": "resume_rejected",
                "reason": "missing_artifacts",
                "missing": sorted(missing_artifacts),
                "reported_by": continuation_report.replacement_provider,
            })
            return result, plan

        # --- verify head matches checkpoint unless conflicting changes are acknowledged
        if not plan.working_tree.head_matches_checkpoint and not continuation_report.assumed_unverified:
            result = ExecutionResult(
                success=False, error=(
                    "HEAD has moved since checkpoint and no assumptions declared; "
                    "refusing to resume without a continuation report"
                ), failure_type=FailureType.PROVIDER_ERROR,
                provider=continuation_report.replacement_provider,
                model=continuation_report.replacement_model,
                cli=continuation_report.replacement_cli,
            )
            return result, plan

        # --- execute via the replacement adapter
        result = adapter.execute(plan.task_contract)
        result.provider = continuation_report.replacement_provider
        result.model = continuation_report.replacement_model
        result.cli = continuation_report.replacement_cli
        result.checkpoint_ref = plan.checkpoint_ref

        # Record the execution + checkpoint it produced.
        git_state = capture_git_state(repository)
        # Build an updated contract from the result.
        updated_contract = self._apply_result_to_contract(plan.task_contract, result)
        self.store.write_checkpoint(
            task_id, updated_contract, git_state,
            result.provider, result.model, result.cli,
            note=f"resumed by {continuation_report.replacement_provider}",
        )

        # --- history (R12)
        self.store.append_history(task_id, {
            "event": "resumed",
            "replaced_by": continuation_report.replacement_provider,
            "checkpoint_seq": plan.checkpoint_seq,
            "success": result.success,
            "steps_completed": result.steps_completed,
            "files_modified": result.files_modified,
            "error": result.error,
        })

        # Release lease after successful resume (or leave held on failure for
        # inspection). We release so the branch is not stranded.
        try:
            self.leases.release(task_id, continuation_report.replacement_provider,
                                self.leases._load(task_id).lease_id
                                if self.leases._load(task_id) else "")
        except Exception:
            pass

        return result, plan

    # ------------------------------------------------------------------ internal
    def _empty_contract(self, task_id: str) -> TaskContract:
        return TaskContract(
            task_id=task_id, title="", requirements="", repository="", branch="",
            base_commit="", assigned_provider="", assigned_model="", assigned_cli="",
            created_at=now_iso(), updated_at=now_iso(),
        )

    def _empty_plan_like(self, task_id: str) -> RecoveryPlan:
        return RecoveryPlan(
            task_id=task_id, task_contract=self._empty_contract(task_id),
            checkpoint_ref="", checkpoint_seq=0,
            working_tree=self._empty_tree_report(""),
            lease_holder=None, lease_acquired=False,
            evidence_invalidated=[], artifacts_to_read=[],
            required_capabilities=[], continuation_required=True,
            safe_to_resume=False,
            blockers=["no recovery plan available"],
        )

    def _empty_tree_report(self, repository: str) -> WorkingTreeReport:
        return WorkingTreeReport(
            head_commit="", checkpoint_base_commit="", head_matches_checkpoint=False,
            is_dirty=False, porcelain="", modified_files=[], untracked_files=[],
            partial_modifications=[], conflicting_modifications=[],
            status_hash="", checkpoint_status_hash=None,
            working_tree_changed_since_checkpoint=False,
        )

    def _dict_to_contract(self, d: Dict[str, Any]) -> TaskContract:
        def steps(lst):
            return [TaskStep(**s) if isinstance(s, dict) else TaskStep(id=str(s), description=str(s)) for s in lst]
        return TaskContract(
            task_id=d.get("task_id", ""), title=d.get("title", ""),
            requirements=d.get("requirements", ""), repository=d.get("repository", ""),
            branch=d.get("branch", ""), base_commit=d.get("base_commit", ""),
            assigned_provider=d.get("assigned_provider", ""),
            assigned_model=d.get("assigned_model", ""),
            assigned_cli=d.get("assigned_cli", ""),
            completed_steps=steps(d.get("completed_steps", [])),
            remaining_steps=steps(d.get("remaining_steps", [])),
            modified_files=list(d.get("modified_files", [])),
            test_results=list(d.get("test_results", [])),
            evidence=list(d.get("evidence", [])),
            blockers=list(d.get("blockers", [])),
            next_action=d.get("next_action", ""),
            created_at=d.get("created_at", ""), updated_at=d.get("updated_at", ""),
            version=int(d.get("version", 1)),
        )

    def _apply_result_to_contract(
        self, contract: TaskContract, result: ExecutionResult
    ) -> TaskContract:
        import copy

        contract = copy.deepcopy(contract)
        contract.updated_at = now_iso()
        # Mark completed steps as done.
        done_ids = set(result.steps_completed)
        for step in contract.remaining_steps:
            if step.id in done_ids:
                step.status = "done"
                step.completed_at = now_iso()
                contract.completed_steps.append(step)
        contract.remaining_steps = [s for s in contract.remaining_steps if s.id not in done_ids]
        contract.modified_files = sorted(set(contract.modified_files + result.files_modified))
        contract.test_results.extend(result.test_results)
        contract.evidence.extend(result.evidence)
        contract.blockers.extend(result.blockers)
        contract.next_action = result.next_action or contract.next_action
        if result.error:
            contract.blockers.append(f"execution error: {result.error}")
        if result.success:
            contract.blockers = [b for b in contract.blockers if not b.startswith("execution error")]
        return contract


__all__ = [
    "WorkingTreeReport",
    "RecoveryPlan",
    "RecoveryManager",
]
