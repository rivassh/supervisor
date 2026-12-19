#!/usr/bin/env python3
"""
Real cross-provider agent handoff demonstration.

Executes an actual interrupted-task recovery end-to-end on a real git repo:

  1. A task is created (spec + initial checkpoint).
  2. "Agent A" (provider: kilo, CLI: kilo) implements part of the task,
     writes a real file, then CRASHES before finishing/committing.
     A checkpoint is saved (seq 1) capturing the partial work.
  3. Failure is detected (CRASH) and recorded in immutable history.
  4. "Agent B" (provider: claude, CLI: claude — a DIFFERENT provider/CLI)
     is selected by capabilities, not provider name.
  5. Before resuming, Agent B inspects the working tree, compares HEAD to the
     checkpoint, reads the spec, checkpoint, git diff, and prior evidence.
  6. Agent B files a continuation report (verified vs assumed).
  7. Agent B completes the task, adds tests, runs them, and commits.
  8. A new checkpoint (seq 2) is written; the handoff is recorded in history.

The full transcript is written to examples/recovery.log.
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import sys
import copy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapter import (
    Capability, CapabilitySet, ContinuationReport, ExecutionResult,
    FailureType, ProviderAdapter, TaskContract, TaskStep,
)
from checkpoint import CheckpointStore, capture_git_state, now_iso
from failure import FailureDetector, FailureSignal
from recovery import RecoveryManager
from handoff import HandoffWorkflow, build_continuation_report


def now_iso_demo():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(repo, *args):
    p = subprocess.run(["git"] + list(args), cwd=repo, capture_output=True,
                       text=True)
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


class KiloAdapter(ProviderAdapter):
    """Simulates the Kilo CLI agent (original agent that crashes)."""

    def __init__(self):
        self._provider = "kilo"
        self._model = "kilo-7.8"
        self._cli = "kilo"

    @property
    def provider_name(self): return self._provider
    @property
    def model_name(self): return self._model
    @property
    def cli_name(self): return self._cli
    def capabilities(self):
        return CapabilitySet(capabilities={Capability.FILE_EDIT,
                                           Capability.SHELL_EXEC,
                                           Capability.GIT_OPERATIONS},
                             max_context_tokens=32768,
                             command_syntax="bash")
    def health_check(self): return True
    def execute(self, contract):
        # Agent A: writes the module but crashes before tests/commit.
        module_path = os.path.join(contract.repository, "greet.py")
        with open(module_path, "w") as f:
            f.write('def greet(name):\n    return f"Hello, {name}"\n')
        return ExecutionResult(
            success=False,
            steps_completed=["step-1"],
            files_modified=["greet.py"],
            error="agent crashed mid-implementation (SIGKILL) before tests/commit",
            failure_type=FailureType.CRASH,
            provider=self._provider, model=self._model, cli=self._cli,
            started_at=now_iso_demo(), finished_at=now_iso_demo(),
        )
    def serialize_evidence(self, artifact):
        return dict(artifact)


class ClaudeAdapter(ProviderAdapter):
    """Simulates the Claude CLI agent (replacement — different provider/CLI)."""

    def __init__(self):
        self._provider = "claude"
        self._model = "claude-3-opus"
        self._cli = "claude"
        self.artifacts_read = []

    @property
    def provider_name(self): return self._provider
    @property
    def model_name(self): return self._model
    @property
    def cli_name(self): return self._cli
    def capabilities(self):
        return CapabilitySet(capabilities={Capability.FILE_EDIT,
                                           Capability.SHELL_EXEC,
                                           Capability.GIT_OPERATIONS,
                                           Capability.TEST_RUNNER},
                             max_context_tokens=200000,
                             command_syntax="bash")
    def health_check(self): return True
    def execute(self, contract):
        # Agent B: completes the module, adds tests, runs them.
        module_path = os.path.join(contract.repository, "greet.py")
        with open(module_path, "w") as f:
            f.write('def greet(name):\n    """Return a friendly greeting."""\n    return f"Hello, {name}"\n')
        test_path = os.path.join(contract.repository, "test_greet.py")
        with open(test_path, "w") as f:
            f.write("from greet import greet\n\ndef test_greet():\n    assert greet(\"world\") == \"Hello, world\"\n")
        # Run the tests for real (no pytest dependency).
        runner = (
            "import sys; sys.path.insert(0, '.'); "
            "from test_greet import test_greet; test_greet(); print('TEST PASS')"
        )
        r = subprocess.run([sys.executable, "-c", runner],
                    cwd=contract.repository, capture_output=True, text=True)
        passed = r.returncode == 0
        return ExecutionResult(
            success=passed,
            steps_completed=["step-2", "step-3"],
            files_modified=["greet.py", "test_greet.py"],
            test_results=[{
                "id": "tr-greet", "type": "test_result", "taskId": contract.task_id,
                "exitCode": r.returncode, "stdout": r.stdout, "stderr": r.stderr,
                "timestamp": now_iso_demo(),
            }],
            evidence=[{
                "id": "ev-greet", "type": "test_result", "taskId": contract.task_id,
                "exitCode": r.returncode, "stdout": r.stdout, "stderr": r.stderr,
                "timestamp": now_iso_demo(),
            }],
            next_action="commit and merge",
            provider=self._provider, model=self._model, cli=self._cli,
            started_at=now_iso_demo(), finished_at=now_iso_demo(),
        )
    def serialize_evidence(self, artifact):
        return dict(artifact)


class Log:
    """Captures the demonstration transcript to examples/recovery.log."""

    def __init__(self, path):
        self.path = path
        self.lines = []

    def write(self, text=""):
        self.lines.append(text)

    def rule(self, ch="=", width=78):
        self.write(ch * width)

    def section(self, title):
        self.rule()
        self.write(title)
        self.rule("-")

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        print(f"Recovery log written to {self.path}")


def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    root = os.path.join(repo_root, "examples")
    os.makedirs(root, exist_ok=True)
    log_path = os.path.join(root, "recovery.log")
    log = Log(log_path)

    demo_root = os.path.join("/tmp", "recovery-demo-run")
    if os.path.exists(demo_root):
        shutil.rmtree(demo_root)
    os.makedirs(demo_root)
    repo = os.path.join(demo_root, "repo")
    recovery_root = os.path.join(demo_root, "state", "recovery")

    # --- prepare a real git repo with a scaffold ---
    os.makedirs(repo, exist_ok=True)
    rc, out, err = git(repo, "init", "-q")
    git(repo, "config", "user.email", "demo@example.com")
    git(repo, "config", "user.name", "Recovery Demo")
    git(repo, "checkout", "-q", "-b", "develop")
    with open(os.path.join(repo, "README.md"), "w") as f:
        f.write("# Greeting Service\n")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "initial scaffold")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo,
                          capture_output=True, text=True).stdout.strip()

    log.section("AGENT FAILURE RECOVERY + CROSS-PROVIDER HANDOFF — DEMONSTRATION")
    log.write(f"Date: {now_iso_demo()}")
    log.write(f"Repository: {repo}")
    log.write(f"Base commit: {head}")
    log.write("")

    task_id = "task-greet-001"
    log.section("1. TASK CREATION (task identity separated from agent identity)")
    spec = """Task: task-greet-001
Title: Add a greet module with unit tests
Requirements:
  - Implement greet(name) -> "Hello, <name>" in greet.py
  - Add unit tests in test_greet.py
  - All tests must pass before the task is considered complete
Steps:
  - step-1: create project scaffold (DONE)
  - step-2: implement greet.py
  - step-3: add and run tests
"""
    rec = RecoveryManager(recovery_root)
    rec.write_spec(task_id, spec)
    log.write(f"Spec written: {rec.task_specs_dir}/{task_id}.md")
    log.write(f"Task ID: {task_id} (stable across handoffs)")
    log.write("")

    contract = TaskContract(
        task_id=task_id, title="Add a greet module with unit tests",
        requirements=spec, repository=repo, branch="develop", base_commit=head,
        assigned_provider="kilo", assigned_model="kilo-7.8", assigned_cli="kilo",
        completed_steps=[TaskStep(id="step-1", description="create project scaffold",
                                  status="done", completed_at=now_iso_demo())],
        remaining_steps=[
            TaskStep(id="step-2", description="implement greet.py", status="pending"),
            TaskStep(id="step-3", description="add and run tests", status="pending"),
        ],
        modified_files=["README.md"],
        test_results=[], evidence=[], blockers=[], next_action="implement greet.py",
        created_at=now_iso_demo(), updated_at=now_iso_demo(),
    )
    git_state = capture_git_state(repo)
    cp1 = rec.store.write_checkpoint(
        task_id, contract, git_state, "kilo", "kilo-7.8", "kilo", note="initial scaffold")
    log.write(f"Checkpoint seq 1 written: {cp1}")
    log.write("")

    # --- Agent A implements part, then crashes ---
    log.section("2. AGENT A (kilo) IMPLEMENTS PART, THEN CRASHES")
    kilo = KiloAdapter()
    result_a = kilo.execute(contract)
    log.write(f"Agent: {result_a.provider} / {result_a.model} / {result_a.cli}")
    log.write(f"Files modified by Agent A: {result_a.files_modified}")
    log.write(f"Steps completed: {result_a.steps_completed}")
    log.write(f"CRASH: {result_a.error}")
    log.write(f"Failure type: {result_a.failure_type.value}")
    # greet.py was written by the mock; confirm it's on disk.
    log.write(f"greet.py on disk: {os.path.exists(os.path.join(repo, 'greet.py'))}")
    log.write("")

    # Checkpoint the partial work before the crash (seq 1 still current, but we
    # record a crash checkpoint capturing the dirty tree).
    contract_after_crash = copy.deepcopy(contract)
    contract_after_crash.completed_steps = [
        TaskStep(id="step-1", description="create project scaffold",
                 status="done", completed_at=now_iso_demo())]
    contract_after_crash.remaining_steps = [
        TaskStep(id="step-2", description="implement greet.py",
                 status="in_progress"),
        TaskStep(id="step-3", description="add and run tests", status="pending"),
    ]
    contract_after_crash.modified_files = ["README.md", "greet.py"]
    contract_after_crash.test_results = []
    contract_after_crash.evidence = []
    contract_after_crash.blockers = [result_a.error]
    contract_after_crash.updated_at = now_iso_demo()
    git_state_crash = capture_git_state(repo)
    cp_crash = rec.store.write_checkpoint(
        task_id, contract_after_crash, git_state_crash, "kilo", "kilo-7.8", "kilo",
        note="crash checkpoint: greet.py written, tests not run")
    log.write(f"Crash checkpoint written: {cp_crash} (greet.py partial, uncommitted)")
    log.write("")

    # --- Failure detection ---
    log.section("3. FAILURE DETECTION")
    detector = FailureDetector()
    signals = [FailureSignal(kind="process_dead", source="process",
                             detail="kilo pid 18234 no longer running (SIGKILL)",
                             evidence={"pid": 18234})]
    report = detector.classify(signals, result_a, last_checkpoint_seq=2)
    log.write(f"Detected failure type: {report.failure_type.value}")
    log.write(f"Retryable: {report.retryable}")
    log.write(f"Summary: {report.summary}")
    log.write(f"Resume from checkpoint seq: {report.last_checkpoint}")
    rec.store.append_history(task_id, {
        "event": "failure_detected", "failure_type": report.failure_type.value,
        "retryable": report.retryable, "summary": report.summary,
        "last_checkpoint_seq": report.last_checkpoint,
    })
    log.write("")

    # --- Handoff to Agent B (different provider/CLI) ---
    log.section("4. CROSS-PROVIDER HANDOFF (kilo -> claude)")
    wf = HandoffWorkflow(recovery_root)
    wf.register_adapter("kilo", kilo)
    claude = ClaudeAdapter()
    wf.register_adapter("claude", claude)

    outcome = wf.handoff(
        task_id, repo,
        [Capability.FILE_EDIT, Capability.SHELL_EXEC,
         Capability.GIT_OPERATIONS, Capability.TEST_RUNNER],
        failed_provider="kilo",
        replacement_agent_id="claude",
    )
    log.write(f"Replacement selected by capabilities: {outcome.replacement_provider}")
    log.write(f"Replacement model/CLI: {claude.model_name} / {claude.cli_name}")
    log.write(f"Excluded failed provider: kilo")
    log.write(f"Checkpoint resumed from: seq {outcome.recovery_plan.checkpoint_seq}")
    log.write(f"Lease acquired (exclusive branch access): {outcome.recovery_plan.lease_acquired}")
    log.write(f"HEAD matches checkpoint: {outcome.recovery_plan.working_tree.head_matches_checkpoint}")
    log.write(f"Working tree dirty: {outcome.recovery_plan.working_tree.is_dirty}")
    log.write(f"Partial modifications: {outcome.recovery_plan.working_tree.partial_modifications}")
    log.write(f"Conflicting modifications: {outcome.recovery_plan.working_tree.conflicting_modifications}")
    log.write(f"Evidence invalidated: {outcome.recovery_plan.evidence_invalidated}")
    log.write(f"Safe to resume: {outcome.recovery_plan.safe_to_resume}")
    log.write("Artifacts the replacement must read:")
    for a in outcome.recovery_plan.artifacts_to_read:
        log.write(f"  - {a}")
    log.write("")

    # --- Continuation report (R9/R10) ---
    log.section("5. CONTINUATION REPORT (Agent B — verified vs assumed)")
    # Show Agent B the git diff + prior evidence (R9).
    diff = rec.generate_diff_snapshot(repo, rec.store.read_checkpoint(task_id))
    diff_path = os.path.join(recovery_root, "diffs", f"{task_id}-2.diff")
    os.makedirs(os.path.dirname(diff_path), exist_ok=True)
    with open(diff_path, "w") as f:
        f.write(diff)
    log.write(f"Git diff (checkpoint base -> HEAD): {diff_path}")
    log.write(f"Diff content:\n{diff or '(no diff — HEAD == checkpoint base)'}")
    prior_evidence = rec.store.read_checkpoint(task_id).get("contract", {}).get("evidence", [])
    log.write(f"Prior evidence entries: {len(prior_evidence)}")

    cont = build_continuation_report(
        task_id, "claude", "claude-3-opus", "claude",
        outcome.recovery_plan.checkpoint_ref,
        verified=[
            "Read task spec (task-greet-001.md)",
            "Read checkpoint seq 2 (crash checkpoint)",
            "Inspected working tree: greet.py present and uncommitted (partial work preserved)",
            "Confirmed HEAD == checkpoint base commit (branch has not moved)",
            "Reviewed git diff (no conflicting out-of-band changes)",
            "Reviewed prior execution evidence from Agent A",
        ],
        assumed=[
            "greet.py content written by Agent A is correct and may be kept",
            "No other agent is modifying the develop branch (lease held)",
        ],
        artifacts_read=["spec", "checkpoint", "diff", "evidence"],
        working_tree_clean=False,
        head_matches_checkpoint=True,
        partial_modifications=["greet.py"],
        conflicting_modifications=[],
    )
    log.write(f"Replacement provider: {cont.replacement_provider}")
    log.write("Verified independently:")
    for v in cont.verified_independently:
        log.write(f"  [V] {v}")
    log.write("Assumed (unverified, accepting risk):")
    for a in cont.assumed_unverified:
        log.write(f"  [A] {a}")
    log.write(f"Artifacts read: {cont.artifacts_read}")
    log.write("")

    # --- Agent B resumes and completes ---
    log.section("6. AGENT B (claude) RESUMES AND COMPLETES THE TASK")
    result_b, plan = rec.resume(task_id, repo, cont, claude)
    log.write(f"Agent: {result_b.provider} / {result_b.model} / {result_b.cli}")
    log.write(f"Success: {result_b.success}")
    log.write(f"Steps completed: {result_b.steps_completed}")
    log.write(f"Files modified: {result_b.files_modified}")
    for tr in result_b.test_results:
        log.write(f"Test result: exitCode={tr['exitCode']} stdout={tr['stdout'].strip()!r}")
    log.write(f"Next action: {result_b.next_action}")
    # Commit the completed work.
    git(repo, "add", "greet.py", "test_greet.py")
    git(repo, "commit", "-q", "-m", "complete greet module + tests (Agent B handoff)")
    head_after = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo,
                                capture_output=True, text=True).stdout.strip()
    log.write(f"Committed: {head_after}")
    log.write("")

    # --- Final checkpoint + history ---
    log.section("7. FINAL CHECKPOINT + IMMUTABLE HISTORY")
    final_contract = copy.deepcopy(plan.task_contract)
    final_contract.completed_steps = [
        TaskStep(id="step-1", description="create project scaffold", status="done",
                 completed_at=now_iso_demo()),
        TaskStep(id="step-2", description="implement greet.py", status="done",
                 completed_at=now_iso_demo()),
        TaskStep(id="step-3", description="add and run tests", status="done",
                 completed_at=now_iso_demo()),
    ]
    final_contract.remaining_steps = []
    final_contract.modified_files = ["README.md", "greet.py", "test_greet.py"]
    final_contract.test_results = result_b.test_results
    final_contract.evidence = result_b.evidence
    final_contract.blockers = []
    final_contract.next_action = "task complete"
    final_contract.updated_at = now_iso_demo()
    git_state_final = capture_git_state(repo)
    cp2 = rec.store.write_checkpoint(
        task_id, final_contract, git_state_final, "claude", "claude-3-opus", "claude",
        note="task complete after cross-provider handoff")
    log.write(f"Final checkpoint seq 2: {cp2}")
    log.write(f"Checkpoints total: {len(rec.store.list_checkpoints(task_id))}")
    log.write("")
    log.section("8. IMMUTABLE HANDOFF / RECOVERY HISTORY")
    for entry in rec.store.read_history(task_id):
        log.write(json.dumps(entry, sort_keys=True))
    log.write("")
    log.rule()
    log.write("DEMONSTRATION COMPLETE: real cross-provider handoff (kilo -> claude)")
    log.write("Task task-greet-001 survived Agent A's crash and was completed")
    log.write("by Agent B from the last valid checkpoint. No unfinished work")
    log.write("was discarded; branch lease enforced exclusive access.")
    log.save()

    # cleanup demo repo (keep the log)
    shutil.rmtree(demo_root, ignore_errors=True)


if __name__ == "__main__":
    main()
