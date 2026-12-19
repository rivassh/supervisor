#!/usr/bin/env python3
"""CLI for the Agent Failure Recovery and Cross-Provider Handoff system.

Usage:
  python3 recovery_cli.py init <recovery-root>
  python3 recovery_cli.py spec <recovery-root> <task-id> <spec-file>
  python3 recovery_cli.py checkpoint <recovery-root> <task-id> <contract-json>
  python3 recovery_cli.py recover <recovery-root> <task-id> <repository> <replacement-agent> <cap1,cap2> [--force-release --coordinator <id>]
  python3 recovery_cli.py history <recovery-root> <task-id>
  python3 recovery_cli.py lease <recovery-root> <task-id> [acquire|release|status] <holder> [branch]

Examples:
  python3 recovery_cli.py init state/recovery
  python3 recovery_cli.py recover state/recovery task-wbs-072 /home/hamid/multiagent3/projects/sima ses_replacement_b file_edit,git_operations,test_runner
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapter import Capability
from checkpoint import CheckpointStore, capture_git_state
from failure import (
    FailureDetector, FailureSignal, FailureType,
)
from lease import LeaseManager
from recovery import RecoveryManager
from handoff import HandoffWorkflow, build_continuation_report


def cmd_init(recovery_root: str) -> int:
    os.makedirs(recovery_root, exist_ok=True)
    for sub in ("checkpoints", "history", "leases", "specs", "diffs"):
        os.makedirs(os.path.join(recovery_root, sub), exist_ok=True)
    print(f"Initialized recovery root: {recovery_root}")
    return 0


def cmd_spec(recovery_root: str, task_id: str, spec_file: str) -> int:
    rec = RecoveryManager(recovery_root)
    with open(spec_file, "r", encoding="utf-8") as f:
        spec = f.read()
    path = rec.write_spec(task_id, spec)
    print(f"Wrote task spec: {path}")
    return 0


def cmd_checkpoint(recovery_root: str, task_id: str, contract_json: str) -> int:
    rec = RecoveryManager(recovery_root)
    contract = json.loads(contract_json)
    repo = contract.get("repository", ".")
    git_state = capture_git_state(repo)
    from adapter import TaskContract
    tc = TaskContract(**contract)
    path = rec.store.write_checkpoint(
        task_id, tc, git_state,
        tc.assigned_provider, tc.assigned_model, tc.assigned_cli,
        note="cli checkpoint",
    )
    print(f"Wrote checkpoint: {path}")
    return 0


def cmd_recover(args: list) -> int:
    # recover <root> <task-id> <repository> <replacement-agent> <caps> [--force-release --coordinator <id>]
    if len(args) < 5:
        print("Usage: recover <root> <task-id> <repository> <replacement-agent> <cap1,cap2> [--force-release --coordinator <id>]")
        return 2
    recovery_root, task_id, repository, replacement_agent, caps_arg = args[:5]
    force_release = "--force-release" in args
    coordinator = None
    if "--coordinator" in args:
        i = args.index("--coordinator")
        coordinator = args[i + 1]

    caps = [Capability[c.strip().upper()] for c in caps_arg.split(",") if c.strip()]
    wf = HandoffWorkflow(recovery_root)
    outcome = wf.handoff(
        task_id, repository, caps, failed_provider="previous",
        replacement_agent_id=replacement_agent,
        coordinator=coordinator, force_release=force_release,
    )
    print(json.dumps({
        "success": outcome.success,
        "task_id": outcome.task_id,
        "replacement_provider": outcome.replacement_provider,
        "checkpoint_seq": outcome.checkpoint_seq,
        "safe_to_resume": outcome.recovery_plan.safe_to_resume,
        "blockers": outcome.recovery_plan.blockers,
        "evidence_invalidated": outcome.recovery_plan.evidence_invalidated,
        "lease_acquired": outcome.recovery_plan.lease_acquired,
        "working_tree": {
            "head_matches_checkpoint": outcome.recovery_plan.working_tree.head_matches_checkpoint,
            "is_dirty": outcome.recovery_plan.working_tree.is_dirty,
            "partial_modifications": outcome.recovery_plan.working_tree.partial_modifications,
            "conflicting_modifications": outcome.recovery_plan.working_tree.conflicting_modifications,
        },
        "artifacts_to_read": outcome.recovery_plan.artifacts_to_read,
    }, indent=2))
    return 0 if outcome.success else 1


def cmd_history(recovery_root: str, task_id: str) -> int:
    store = CheckpointStore(recovery_root)
    history = store.read_history(task_id)
    print(json.dumps(history, indent=2))
    return 0


def cmd_lease(args: list) -> int:
    # lease <root> <task-id> [acquire|release|status] <holder> [branch]
    if len(args) < 3:
        print("Usage: lease <root> <task-id> <acquire|release|status> <holder> [branch]")
        return 2
    recovery_root, task_id, action = args[:3]
    lm = LeaseManager(recovery_root)
    if action == "status":
        print(json.dumps(lm.status(task_id), indent=2))
        return 0
    holder = args[3] if len(args) > 3 else ""
    branch = args[4] if len(args) > 4 else task_id
    if action == "acquire":
        try:
            lm.acquire(task_id, holder, branch)
            print(f"Lease acquired for {task_id} by {holder}")
            return 0
        except Exception as e:
            print(f"Lease acquire failed: {e}")
            return 1
    if action == "release":
        lease = lm._load(task_id)
        lid = lease.lease_id if lease else ""
        ok = lm.release(task_id, holder, lid)
        print("Lease released" if ok else "No lease to release")
        return 0 if ok else 1
    print(f"Unknown action: {action}")
    return 2


def main(argv: list) -> int:
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    rest = argv[1:]
    if cmd == "init":
        return cmd_init(rest[0]) if rest else 1
    if cmd == "spec":
        return cmd_spec(rest[0], rest[1], rest[2]) if len(rest) == 3 else 1
    if cmd == "checkpoint":
        return cmd_checkpoint(rest[0], rest[1], rest[2]) if len(rest) == 3 else 1
    if cmd == "recover":
        return cmd_recover(rest)
    if cmd == "history":
        return cmd_history(rest[0], rest[1]) if len(rest) == 2 else 1
    if cmd == "lease":
        return cmd_lease(rest)
    print(f"Unknown command: {cmd}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
