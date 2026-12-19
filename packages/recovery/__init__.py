"""Agent Failure Recovery and Cross-Provider Handoff package.

Provides:
  adapter.py      - Provider adapter contract + capability model
  checkpoint.py   - Durable, append-only, immutable task checkpoints
  failure.py      - Failure detection (crash/timeout/quota/provider-error/interrupt)
  lease.py        - Concurrency lease for task branches (R8)
  recovery.py     - Recovery manager (inspect tree, compare HEAD, resume)
  handoff.py      - Handoff/reassignment workflow (provider independence, R5)

Designed so a task survives agent failure independently of the agent that
originally executed it, and so a replacement agent of a different provider,
model, or CLI can resume from the last valid checkpoint.
"""

from adapter import (
    Capability,
    CapabilitySet,
    ContinuationReport,
    ExecutionResult,
    FailureType,
    ProviderAdapter,
    ProviderError,
    QuotaExhaustedError,
    TaskContract,
    TaskStep,
)
from checkpoint import CheckpointStore, GitState, capture_git_state
from failure import FailureDetector, FailureReport, FailureSignal
from lease import LeaseManager, LeaseHeldError, LeaseNotHeldError
from recovery import RecoveryManager, RecoveryPlan, WorkingTreeReport
from handoff import (
    AdapterRegistration,
    HandoffOutcome,
    HandoffWorkflow,
    build_continuation_report,
)
from tmux_discovery import (
    AgentDescriptor,
    GitInfo,
    ManualTmuxDiscoveryAdapter,
    PaneProcess,
)

__all__ = [
    "Capability", "CapabilitySet", "ContinuationReport", "ExecutionResult",
    "FailureType", "ProviderAdapter", "ProviderError", "QuotaExhaustedError",
    "TaskContract", "TaskStep",
    "CheckpointStore", "GitState", "capture_git_state",
    "FailureDetector", "FailureReport", "FailureSignal",
    "LeaseManager", "LeaseHeldError", "LeaseNotHeldError",
    "RecoveryManager", "RecoveryPlan", "WorkingTreeReport",
    "AdapterRegistration", "HandoffOutcome", "HandoffWorkflow",
    "build_continuation_report",
    "AgentDescriptor", "GitInfo", "ManualTmuxDiscoveryAdapter", "PaneProcess",
]
