# ADR-004: Agent Failure Recovery and Cross-Provider Handoff

## Status
Accepted

## Date
2026-12-19

## Context
The Multiagent orchestration system runs tasks through agents (Kilo CLI and other
CLI/LLM providers) on task branches. When an agent crashes, hits a provider quota,
times out, or a session is interrupted, the task currently stalls: there is no
durable separation of task identity from agent identity, no checkpoint to resume
from, and no safe path to reassign a task to a different provider, model, or CLI.

We must guarantee that a task survives agent failure independently of the agent
that originally executed it, and that a replacement agent — possibly from a
different provider — can resume from the last valid checkpoint without discarding
unfinished work or corrupting the branch.

## Requirements
- R1: Separate task identity/state from agent identity (`TaskContract`).
- R2: Durable task checkpoints (`CheckpointStore`, append-only/immutable).
- R3: Persist task ID, requirements, repo/branch/base commit, assigned provider/model/CLI,
  completed/remaining steps, modified files, test results+evidence, blockers, next action.
- R4: Detect crash, timeout, provider error, quota exhaustion, interrupted sessions (`FailureDetector`).
- R5: Explicit reassignment to a different provider/agent type, selected by capabilities (`HandoffWorkflow`).
- R6: Before resuming — inspect working tree, uncommitted changes, HEAD vs checkpoint, partial/conflicting modifications.
- R7: Never discard unfinished work automatically (checkpoints immutable, append-only).
- R8: Never two agents on the same task branch concurrently without explicit coordination (`LeaseManager`).
- R9: Replacement agent reads spec, checkpoint, git diff, previous evidence (`ContinuationReport.artifacts_read`).
- R10: Continuation report: what verified independently vs what assumed (`ContinuationReport`).
- R11: Invalidate test evidence when source code changes (`RecoveryManager.invalidate_stale_evidence`).
- R12: Immutable handoff/recovery history (`CheckpointStore.append_history`, JSONL append-only).

## Design

### Provider independence (adapter contract)
`packages/recovery/adapter.py` defines `ProviderAdapter`, an abstract interface every
agent type implements:
- `provider_name`, `model_name`, `cli_name`
- `capabilities() -> CapabilitySet` (file_edit, shell_exec, git_operations, test_runner, llm_completion, context_window_large, streaming; max_context_tokens; command_syntax)
- `health_check()`, `execute(TaskContract) -> ExecutionResult`, `serialize_evidence()`

Adapters are selected by *required capabilities*, never by provider name. No
assumption that all agents share tools, context windows, command syntax, or
capabilities. An `ExecutionResult` carries `failure_type` (crash/timeout/quota/
provider_error/interrupt) rather than relying on exceptions for expected failures.

### Task contract (task identity vs agent identity)
`TaskContract` holds everything a task needs to resume, independent of any agent:
task_id, title, requirements, repository, branch, base_commit, assigned_provider/
model/cli, completed/remaining `TaskStep`s, modified_files, test_results, evidence,
blockers, next_action. The assigned provider/model/cli are recorded fields — they
change on reassignment; the task_id is stable.

### Durable checkpoint store
`CheckpointStore` writes append-only, immutable JSON checkpoints under
`recovery_root/checkpoints/<task_id>/<seq>.json` plus a `current.json` pointer.
Each checkpoint stores the full `TaskContract`, the `GitState` (HEAD commit,
branch, dirty flag, status hash, tracked-file hash, untracked files), the
producing adapter/provider/model/cli, timestamp, seq, and note.
History is an append-only JSONL at `recovery_root/history/<task_id>.jsonl`.
Checkpoints are never modified or deleted once written (R7).

### Failure detection
`FailureDetector.classify()` inspects signals (process dead, adapter error,
result error, session interrupt, quota message, timeout exceeded) and classifies
into `FailureType` with precedence crash > interrupted > quota > timeout >
provider_error > unknown. Keyword matching on provider output detects quota
("quota", "429", "rate limit") and interrupt ("^c", "killed", "pane dead").

### Concurrency lease
`LeaseManager` guards each task branch with a file-based lease (holder, unique
lease_id, acquired_at, expires_at). Acquisition is atomic (temp file + os.replace
after an existence check) so two agents cannot both acquire the same lease.
Only the holder may modify the branch; force-release requires a coordinator
authorization (explicit coordination, R8).

### Recovery manager
`RecoveryManager.prepare_recovery()`:
1. loads the latest checkpoint (last valid checkpoint),
2. acquires the branch lease for the replacement agent (R8),
3. inspects the working tree (`git status --porcelain`) and compares HEAD to the
   checkpoint base_commit (R6),
4. identifies partial and conflicting modifications,
5. invalidates test evidence when source changed (R11),
6. persists a git diff snapshot and lists artifacts the replacement must read (R9),
7. records the recovery in history (R12).

`RecoveryManager.resume()` requires a `ContinuationReport` confirming the
replacement read spec/checkpoint/diff/evidence (R9) and separating verified vs
assumed (R10), then executes via the replacement adapter and writes a new
checkpoint.

### Handoff workflow
`HandoffWorkflow.handoff()` detects the failure, records it, selects a
replacement adapter by capabilities (excluding the failed provider), and prepares
recovery. `HandoffWorkflow.resume_with_report()` executes the resume.

## Files
- `packages/recovery/adapter.py` — provider adapter contract
- `packages/recovery/checkpoint.py` — durable checkpoint store
- `packages/recovery/failure.py` — failure detector
- `packages/recovery/lease.py` — concurrency lease
- `packages/recovery/recovery.py` — recovery manager
- `packages/recovery/handoff.py` — handoff/reassignment workflow
- `packages/recovery/recovery_cli.py` — CLI entrypoint
- `tests/test_recovery.py` — automated recovery tests (8 scenarios)
- `examples/recovery.log` — example recovery log from a real interrupted task

## Testing
Automated tests cover all 8 required recovery scenarios plus capability-based
replacement and evidence invalidation. See `tests/test_recovery.py`. A real
cross-agent handoff was executed end-to-end and logged in `examples/recovery.log`.

## Security
- Leases prevent silent concurrent branch modification; force-release requires a
  coordinator.
- No secrets or tokens are persisted in checkpoints/evidence.
- Checkpoints/history are append-only and never auto-deleted.
