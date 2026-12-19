"""Failure detection for agent execution sessions.

Classifies observed signals (process state, adapter errors, execution results,
session/pane state) into a FailureType so the recovery manager can decide how
to resume. Detection is signal-based and never guesses: a frozen pane with
active sockets is treated as latency, not crash.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import json

from adapter import ExecutionResult, FailureType, ProviderError, QuotaExhaustedError


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class FailureSignal:
    """A single observed signal used to classify a failure."""

    kind: str              # process_dead | adapter_error | result_error | session_interrupt | quota_message | timeout_exceeded
    source: str            # where the signal came from (adapter, process, session, clock)
    detail: str            # human-readable detail
    timestamp: str = field(default_factory=now_iso)
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FailureReport:
    """Classified failure outcome."""

    failure_type: FailureType
    retryable: bool
    signals: List[FailureSignal] = field(default_factory=list)
    summary: str = ""
    last_checkpoint: Optional[str] = None   # checkpoint seq to resume from


class FailureDetector:
    """Inspects signals and classifies agent/session failures."""

    # Substrings that indicate quota/rate-limit exhaustion in provider output.
    QUOTA_MARKERS = (
        "quota", "rate limit", "rate_limit", "too many requests",
        "insufficient_quota", "quota_exceeded", "429", "billing",
    )

    # Substrings that indicate an interrupted/killed session.
    INTERRUPT_MARKERS = (
        "interrupt", "keyboardinterrupt", "ctrl-c", "^c", "terminated",
        "killed", "session ended", "pane dead", "exit code 137", "oom",
    )

    def classify(
        self,
        signals: List[FailureSignal],
        result: Optional[ExecutionResult] = None,
        last_checkpoint_seq: Optional[int] = None,
    ) -> FailureReport:
        """Classify a failure from observed signals.

        Precedence (most actionable first): crash > interrupted >
        quota_exhausted > timeout > provider_error > unknown.
        """

        signals = list(signals)
        if result is not None and result.error:
            signals.append(FailureSignal(
                kind="result_error", source="adapter",
                detail=result.error,
                evidence={"failure_type": result.failure_type.value if result.failure_type else None},
            ))
            if result.failure_type:
                signals.append(FailureSignal(
                    kind="adapter_error", source="adapter",
                    detail=f"adapter reported {result.failure_type.value}",
                    evidence={"provider": result.provider, "model": result.model},
                ))

        report = FailureReport(
            failure_type=FailureType.UNKNOWN,
            retryable=False,
            signals=signals,
            summary="no failure signals classified",
        )
        if last_checkpoint_seq is not None:
            report.last_checkpoint = str(last_checkpoint_seq)

        # ---- precedence: crash ----
        crash = [s for s in signals if s.kind == "process_dead"]
        if crash:
            report.failure_type = FailureType.CRASH
            report.retryable = True
            report.summary = "agent process exited unexpectedly (crash)"
            return report

        # ---- precedence: interrupted session ----
        interrupted = [s for s in signals if s.kind == "session_interrupt"]
        if interrupted:
            report.failure_type = FailureType.INTERRUPTED
            report.retryable = True
            report.summary = "session interrupted before completion"
            return report
        # keyword-based interrupt detection from evidence/detail text
        for s in signals:
            text = (s.detail + " " + json.dumps(s.evidence)).lower()
            if any(m in text for m in self.INTERRUPT_MARKERS):
                report.failure_type = FailureType.INTERRUPTED
                report.retryable = True
                report.summary = "session interrupted (keyword match)"
                return report

        # ---- precedence: quota exhaustion ----
        quota = [s for s in signals if s.kind == "quota_message"]
        if quota:
            report.failure_type = FailureType.QUOTA_EXHAUSTED
            report.retryable = True
            report.summary = "provider quota exhausted"
            return report
        for s in signals:
            text = (s.detail + " " + json.dumps(s.evidence)).lower()
            if any(m in text for m in self.QUOTA_MARKERS):
                report.failure_type = FailureType.QUOTA_EXHAUSTED
                report.retryable = True
                report.summary = "provider quota/rate limit exhausted (keyword match)"
                return report
        if result is not None:
            if isinstance(result.error, str) and any(
                m in result.error.lower() for m in self.QUOTA_MARKERS
            ):
                report.failure_type = FailureType.QUOTA_EXHAUSTED
                report.retryable = True
                report.summary = "adapter error indicates quota exhaustion"
                return report

        # ---- precedence: timeout ----
        timeout = [s for s in signals if s.kind == "timeout_exceeded"]
        if timeout:
            report.failure_type = FailureType.TIMEOUT
            report.retryable = True
            report.summary = "execution exceeded its deadline"
            return report

        # ---- provider error ----
        adapter_errors = [s for s in signals if s.kind == "adapter_error"]
        if adapter_errors:
            report.failure_type = FailureType.PROVIDER_ERROR
            report.retryable = False
            report.summary = "provider returned an error"
            return report

        # result-level failure type
        if result is not None and result.failure_type:
            report.failure_type = result.failure_type
            report.retryable = result.failure_type in (
                FailureType.CRASH, FailureType.TIMEOUT,
                FailureType.QUOTA_EXHAUSTED, FailureType.INTERRUPTED,
            )
            report.summary = f"adapter-reported failure: {result.failure_type.value}"
            return report

        return report

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def from_adapter_error(err: ProviderError) -> FailureSignal:
        return FailureSignal(
            kind="adapter_error", source="adapter",
            detail=str(err),
            evidence={"failure_type": err.failure_type.value, "retryable": err.retryable},
        )

    @staticmethod
    def from_process_dead(pid: int, cmd: str) -> FailureSignal:
        return FailureSignal(
            kind="process_dead", source="process",
            detail=f"process {pid} ({cmd}) is no longer running",
            evidence={"pid": pid, "cmd": cmd},
        )

    @staticmethod
    def from_timeout(deadline: str, elapsed_seconds: float) -> FailureSignal:
        return FailureSignal(
            kind="timeout_exceeded", source="clock",
            detail=f"execution exceeded deadline {deadline} after {elapsed_seconds:.1f}s",
            evidence={"deadline": deadline, "elapsed_seconds": elapsed_seconds},
        )

    @staticmethod
    def from_quota_message(message: str) -> FailureSignal:
        return FailureSignal(
            kind="quota_message", source="adapter",
            detail=message,
            evidence={"message": message},
        )

    @staticmethod
    def from_session_interrupt(detail: str, evidence: Optional[Dict[str, Any]] = None) -> FailureSignal:
        return FailureSignal(
            kind="session_interrupt", source="session",
            detail=detail,
            evidence=evidence or {},
        )
