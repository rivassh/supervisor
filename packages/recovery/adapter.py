"""Provider adapter contract for cross-provider agent handoff.

Defines the capability model and the abstract interface that every agent type
(CLI, LLM provider, or custom agent) must implement so the same task contract
can be executed regardless of the underlying provider, model, or CLI tool.

Design principles:
- Task identity/state is separate from agent identity (see checkpoint.py).
- Adapters are selected by *required capabilities*, not provider names.
- No assumption that all agents share tools, context windows, command syntax,
  or capabilities.
- Every execution is recorded durably so a replacement agent can resume exactly
  where the previous agent left off.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set


class FailureType(Enum):
    """Categories of agent/session failure detectable by the recovery system."""

    CRASH = "crash"              # agent process exited unexpectedly
    TIMEOUT = "timeout"          # execution exceeded its deadline
    QUOTA_EXHAUSTED = "quota_exhausted"  # provider rate/quota limit hit
    PROVIDER_ERROR = "provider_error"    # provider returned an error
    INTERRUPTED = "interrupted"          # session interrupted (tmux pane dead, ^C, etc.)
    UNKNOWN = "unknown"


class Capability(Enum):
    """Capability flags used to select a replacement agent."""

    FILE_EDIT = "file_edit"
    SHELL_EXEC = "shell_exec"
    GIT_OPERATIONS = "git_operations"
    TEST_RUNNER = "test_runner"
    LLM_COMPLETION = "llm_completion"
    CONTEXT_WINDOW_LARGE = "context_window_large"
    STREAMING = "streaming"


@dataclass
class CapabilitySet:
    """Declares what an adapter can do and its limits."""

    capabilities: Set[Capability] = field(default_factory=set)
    max_context_tokens: int = 4096
    supports_streaming: bool = False
    command_syntax: str = "bash"  # bash | powershell | zsh | fish
    default_timeout_seconds: int = 600

    def has(self, cap: Capability) -> bool:
        return cap in self.capabilities

    def has_all(self, caps: List[Capability]) -> bool:
        return all(self.has(c) for c in caps)

    def missing(self, required: List[Capability]) -> List[Capability]:
        return [c for c in required if not self.has(c)]


@dataclass
class TaskStep:
    """A single step of a task contract."""

    id: str
    description: str
    status: str = "pending"   # pending | in_progress | done | failed | blocked
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


@dataclass
class TaskContract:
    """The immutable task identity + requirements, decoupled from any agent.

    This is what travels across handoffs. The assigned provider/model/cli are
    recorded here but can change on reassignment.
    """

    task_id: str
    title: str
    requirements: str
    repository: str
    branch: str
    base_commit: str
    assigned_provider: str
    assigned_model: str
    assigned_cli: str
    completed_steps: List[TaskStep] = field(default_factory=list)
    remaining_steps: List[TaskStep] = field(default_factory=list)
    modified_files: List[str] = field(default_factory=list)
    test_results: List[Dict[str, Any]] = field(default_factory=list)
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    blockers: List[str] = field(default_factory=list)
    next_action: str = ""
    created_at: str = ""
    updated_at: str = ""
    version: int = 1


@dataclass
class ExecutionResult:
    """Outcome of an adapter execution attempt."""

    success: bool
    steps_completed: List[str] = field(default_factory=list)
    files_modified: List[str] = field(default_factory=list)
    test_results: List[Dict[str, Any]] = field(default_factory=list)
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    blockers: List[str] = field(default_factory=list)
    next_action: str = ""
    error: Optional[str] = None
    failure_type: Optional[FailureType] = None
    provider: str = ""
    model: str = ""
    cli: str = ""
    started_at: str = ""
    finished_at: str = ""
    checkpoint_ref: Optional[str] = None


@dataclass
class ContinuationReport:
    """Report a replacement agent must file before resuming a task.

    Section A: what the replacement agent independently verified.
    Section B: what it is assuming (unverified) and therefore accepting risk on.
    """

    task_id: str
    replacement_provider: str
    replacement_model: str
    replacement_cli: str
    resumed_from_checkpoint: str
    verified_independently: List[str] = field(default_factory=list)
    assumed_unverified: List[str] = field(default_factory=list)
    working_tree_clean: bool = False
    head_matches_checkpoint: bool = False
    partial_modifications_found: List[str] = field(default_factory=list)
    conflicting_modifications: List[str] = field(default_factory=list)
    artifacts_read: List[str] = field(default_factory=list)  # spec, checkpoint, diff, evidence
    signature: str = ""
    timestamp: str = ""


class ProviderError(Exception):
    """Base error raised by a provider adapter."""

    def __init__(self, message: str, failure_type: FailureType = FailureType.PROVIDER_ERROR,
                 retryable: bool = False):
        super().__init__(message)
        self.failure_type = failure_type
        self.retryable = retryable


class QuotaExhaustedError(ProviderError):
    def __init__(self, message: str = "Provider quota exhausted", retryable: bool = True):
        super().__init__(message, FailureType.QUOTA_EXHAUSTED, retryable=retryable)


class ProviderAdapter(ABC):
    """Abstract contract every agent type must implement to execute a task.

    Implementations wrap a concrete CLI/agent (Kilo, Claude Code, a shell script,
    a custom LLM harness, etc.) and translate the TaskContract into that agent's
    native invocation, then translate results back into ExecutionResult.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable provider identifier (e.g. 'kilo', 'claude', 'bash')."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Model identifier used by this adapter instance."""

    @property
    @abstractmethod
    def cli_name(self) -> str:
        """CLI/tool identifier (e.g. 'kilo', 'claude', 'bash', 'zsh')."""

    @abstractmethod
    def capabilities(self) -> CapabilitySet:
        """Return the capability set + limits of this adapter."""

    @abstractmethod
    def health_check(self) -> bool:
        """Return True if the provider/CLI is reachable and usable right now."""

    @abstractmethod
    def execute(self, contract: TaskContract) -> ExecutionResult:
        """Execute the task contract (or the next portion of it).

        The adapter must:
        - read the contract's completed/remaining steps,
        - perform the work,
        - return an ExecutionResult reflecting what was done,
        - surface failures via ExecutionResult.failure_type rather than raising
          for expected failures (crash/timeout/quota/provider_error/interrupt).
        """

    @abstractmethod
    def serialize_evidence(self, artifact: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize provider-specific evidence into a common evidence schema."""


__all__ = [
    "FailureType",
    "Capability",
    "CapabilitySet",
    "TaskStep",
    "TaskContract",
    "ExecutionResult",
    "ContinuationReport",
    "ProviderError",
    "QuotaExhaustedError",
    "ProviderAdapter",
]
