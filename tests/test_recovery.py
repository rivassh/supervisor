#!/usr/bin/env python3
"""
Automated recovery tests for the Agent Failure Recovery and Cross-Provider
Handoff system.

Covers all 8 required scenarios:
  1. Agent crash during implementation
  2. Agent crash after modifying files but before committing (uncommitted changes)
  3. Provider quota exhaustion
  4. Replacement by a different CLI (provider independence)
  5. Replacement with uncommitted changes (work preserved, not discarded)
  6. Conflicting branch modifications (concurrency guard)
  7. Interrupted QA execution
  8. Recovery from the last valid checkpoint

Plus: capability-based replacement selection and test-evidence invalidation.

Run:  python3 tests/test_recovery.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "packages", "recovery"))

from adapter import (
    Capability, CapabilitySet, ContinuationReport, ExecutionResult,
    FailureType, ProviderAdapter, TaskContract, TaskStep,
)
from checkpoint import CheckpointStore, capture_git_state
from failure import FailureDetector, FailureSignal
from lease import LeaseManager, LeaseHeldError
from recovery import RecoveryManager, RecoveryPlan
from handoff import HandoffWorkflow, build_continuation_report


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- fixtures
def make_git_repo(path):
    """Create a git repo with an initial commit and return its path."""
    os.makedirs(path, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, capture_output=True)
    subprocess.run(["git", "checkout", "-q", "-b", "develop"], cwd=path,
                   capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=path,
                   capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path,
                   capture_output=True)
    with open(os.path.join(path, "README.md"), "w") as f:
        f.write("# initial\n")
    subprocess.run(["git", "add", "README.md"], cwd=path, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=path,
                   capture_output=True)
    return path


def make_contract(task_id, repo, branch="develop", provider="kilo",
                  model="kilo-7", cli="kilo"):
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo,
                          capture_output=True, text=True).stdout.strip()
    return TaskContract(
        task_id=task_id, title=f"Task {task_id}",
        requirements="Implement a small feature.",
        repository=repo, branch=branch, base_commit=head,
        assigned_provider=provider, assigned_model=model, assigned_cli=cli,
        completed_steps=[
            TaskStep(id="step-1", description="setup", status="done",
                     completed_at=now_iso()),
        ],
        remaining_steps=[
            TaskStep(id="step-2", description="implement feature", status="pending"),
            TaskStep(id="step-3", description="run tests", status="pending"),
        ],
        modified_files=["README.md"],
        test_results=[],
        evidence=[{
            "id": "ev-qa-1", "type": "qa_evidence", "taskId": task_id,
            "exitCode": 0, "stdout": "12 tests pass", "stderr": "",
            "evidenceHash": "abc", "timestamp": now_iso(),
        }],
        blockers=[], next_action="implement feature",
        created_at=now_iso(), updated_at=now_iso(),
    )


# --------------------------------------------------------------------------- mock adapters
class MockAdapter(ProviderAdapter):
    """Configurable mock adapter simulating a provider/CLI agent."""

    def __init__(self, provider, model, cli, capabilities=None,
                 fail=None, failure_type=FailureType.CRASH,
                 complete_steps=None, modify_files=None,
                 test_results=None, evidence=None, error_msg=None,
                 read_artifacts=None):
        self._provider = provider
        self._model = model
        self._cli = cli
        self._caps = capabilities or CapabilitySet(
            capabilities={Capability.FILE_EDIT, Capability.SHELL_EXEC,
                          Capability.GIT_OPERATIONS})
        self.fail = fail or {}  # {step_id: failure_type} to trigger mid-execution
        self.failure_type = failure_type
        self.complete_steps = complete_steps or []
        self.modify_files = modify_files or []
        self.test_results = test_results or []
        self.evidence = evidence or []
        self.error_msg = error_msg
        self.read_artifacts = read_artifacts or []
        self.executed_with = None  # last contract passed to execute

    @property
    def provider_name(self): return self._provider
    @property
    def model_name(self): return self._model
    @property
    def cli_name(self): return self._cli
    def capabilities(self): return self._caps
    def health_check(self): return True

    def execute(self, contract):
        self.executed_with = contract
        # Record which artifacts the adapter claims to have read.
        for a in self.read_artifacts:
            pass
        result = ExecutionResult(
            success=False, provider=self._provider, model=self._model,
            cli=self._cli, started_at=now_iso(), finished_at=now_iso(),
        )
        # Simulate crash mid-way through remaining steps.
        for step in contract.remaining_steps:
            if step.id in self.fail:
                result.error = f"agent crashed during {step.description}"
                result.failure_type = self.fail[step.id]
                result.steps_completed = [s.id for s in contract.completed_steps]
                return result
        # Normal completion.
        result.success = True
        completed_ids = [s.id for s in contract.completed_steps]
        for s in self.complete_steps:
            completed_ids.append(s.id if hasattr(s, "id") else s)
        result.steps_completed = completed_ids
        result.files_modified = list(self.modify_files)
        result.test_results = list(self.test_results)
        result.evidence = list(self.evidence)
        result.next_action = "task complete"
        return result

    def serialize_evidence(self, artifact):
        return dict(artifact)


class QuotaAdapter(MockAdapter):
    def __init__(self):
        super().__init__("quota-provider", "quota-model", "quota-cli",
                         capabilities=CapabilitySet(
                             capabilities={Capability.FILE_EDIT,
                                           Capability.SHELL_EXEC}),
                         fail={"step-2": FailureType.QUOTA_EXHAUSTED},
                         error_msg="quota exceeded: 429 Too Many Requests")


class CrashAdapter(MockAdapter):
    def __init__(self):
        super().__init__("crash-provider", "crash-model", "crash-cli",
                         capabilities=CapabilitySet(
                             capabilities={Capability.FILE_EDIT,
                                           Capability.SHELL_EXEC,
                                           Capability.GIT_OPERATIONS}),
                         fail={"step-2": FailureType.CRASH},
                         error_msg="process exited with signal SIGKILL")


class DifferentCliAdapter(MockAdapter):
    def __init__(self):
        super().__init__("claude-provider", "claude-3", "claude",
                         capabilities=CapabilitySet(
                             capabilities={Capability.FILE_EDIT,
                                           Capability.SHELL_EXEC,
                                           Capability.GIT_OPERATIONS,
                                           Capability.TEST_RUNNER}),
                         complete_steps=["step-2", "step-3"],
                         modify_files=["feature.py"],
                         test_results=[{
                             "id": "tr-1", "type": "test_result",
                             "taskId": "X", "exitCode": 0,
                             "stdout": "all tests pass", "stderr": "",
                         }],
                         evidence=[{
                             "id": "ev-2", "type": "test_result",
                             "taskId": "X", "exitCode": 0,
                             "stdout": "post-handoff tests", "stderr": "",
                         }])


# --------------------------------------------------------------------------- test base
class RecoveryTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="recovery-test-")
        self.recovery_root = os.path.join(self.tmp, "state", "recovery")
        self.repo = make_git_repo(os.path.join(self.tmp, "repo"))
        self.store = CheckpointStore(self.recovery_root)
        self.manager = RecoveryManager(self.recovery_root)
        self.workflow = HandoffWorkflow(self.recovery_root)
        self.task_id = "task-wbs-TEST"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_checkpoint(self, contract):
        git_state = capture_git_state(self.repo)
        return self.store.write_checkpoint(
            self.task_id, contract, git_state,
            contract.assigned_provider, contract.assigned_model,
            contract.assigned_cli, note="initial",
        )


# --------------------------------------------------------------------------- 1. crash during implementation
class TestCrashDuringImplementation(RecoveryTestCase):
    def test_crash_during_implementation_detected_and_recovered(self):
        contract = make_contract(self.task_id, self.repo)
        self._write_checkpoint(contract)

        # Simulate failure signals: agent process dead while executing step-2.
        signals = [
            FailureSignal(kind="process_dead", source="process",
                          detail="kilo pid 12345 no longer running",
                          evidence={"pid": 12345}),
        ]
        report = self.manager.detect_failure(
            signals, last_checkpoint_seq=contract.version)
        self.assertEqual(report.failure_type, FailureType.CRASH)
        self.assertTrue(report.retryable)

        # Handoff to a replacement (different provider) by capabilities.
        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.GIT_OPERATIONS}),
                                  complete_steps=["step-2", "step-3"],
                                  modify_files=["feature.py"])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS],
            failed_provider="crash-provider",
            replacement_agent_id="ses-replacement",
        )
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.replacement_provider, "replacement-provider")
        self.assertTrue(outcome.recovery_plan.safe_to_resume)
        self.assertEqual(outcome.recovery_plan.checkpoint_seq, 1)

        # Resume requires a continuation report (R9/R10).
        report_obj = build_continuation_report(
            self.task_id, "replacement-provider", "replacement-model",
            "replacement-cli", outcome.recovery_plan.checkpoint_ref,
            verified=["read spec", "read checkpoint seq 1", "inspected git diff",
                      "confirmed HEAD == checkpoint base"],
            assumed=["no other agent touched the branch"],
            artifacts_read=["spec", "checkpoint", "diff", "evidence"],
            working_tree_clean=True,
            head_matches_checkpoint=True,
            partial_modifications=[], conflicting_modifications=[],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, replacement)
        self.assertTrue(result.success)
        self.assertEqual(result.steps_completed, ["step-1", "step-2", "step-3"])
        self.assertIn("feature.py", result.files_modified)
        # New checkpoint written (append-only, seq 2).
        cps = self.store.list_checkpoints(self.task_id)
        self.assertEqual(len(cps), 2)


# --------------------------------------------------------------------------- 2. crash after modifying files, before committing
class TestCrashAfterModifyingFiles(RecoveryTestCase):
    def test_crash_with_uncommitted_changes_preserved_and_resumed(self):
        contract = make_contract(self.task_id, self.repo)
        # Simulate agent already modified an uncommitted file.
        with open(os.path.join(self.repo, "feature.py"), "w") as f:
            f.write("print('feature')\n")
        contract.modified_files = ["README.md", "feature.py"]
        self._write_checkpoint(contract)

        signals = [FailureSignal(kind="process_dead", source="process",
                                 detail="crashed before commit",
                                 evidence={"pid": 999})]
        report = self.manager.detect_failure(signals)
        self.assertEqual(report.failure_type, FailureType.CRASH)

        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.GIT_OPERATIONS}),
                                  complete_steps=["step-3"],
                                  modify_files=[])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS],
            failed_provider="crash-provider",
            replacement_agent_id="ses-replacement",
        )
        self.assertTrue(outcome.success)
        # Working tree is dirty (feature.py uncommitted) — detected, not discarded.
        wt = outcome.recovery_plan.working_tree
        self.assertTrue(wt.is_dirty)
        self.assertIn("feature.py", wt.untracked_files)
        # Never discard unfinished work: feature.py still present.
        self.assertTrue(os.path.exists(os.path.join(self.repo, "feature.py")))

        report_obj = build_continuation_report(
            self.task_id, "replacement-provider", "replacement-model",
            "replacement-cli", outcome.recovery_plan.checkpoint_ref,
            verified=["read checkpoint", "confirmed uncommitted feature.py present"],
            assumed=["feature.py is the agent's unfinished work, keep it"],
            artifacts_read=["spec", "checkpoint", "diff", "evidence"],
            working_tree_clean=False,
            head_matches_checkpoint=True,
            partial_modifications=["feature.py"], conflicting_modifications=[],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, replacement)
        self.assertTrue(result.success)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "feature.py")))


# --------------------------------------------------------------------------- 3. provider quota exhaustion
class TestQuotaExhaustion(RecoveryTestCase):
    def test_quota_exhaustion_detected_and_replaced_by_capable_provider(self):
        contract = make_contract(self.task_id, self.repo)
        self._write_checkpoint(contract)

        failing = QuotaAdapter()
        self.workflow.register_adapter("quota-provider", failing)

        signals = [FailureDetector.from_adapter_error(
            type("E", (), {"failure_type": FailureType.QUOTA_EXHAUSTED,
                           "retryable": True, "__str__": lambda s: "quota exhausted: 429"})())]
        report = self.manager.detect_failure(signals)
        self.assertEqual(report.failure_type, FailureType.QUOTA_EXHAUSTED)
        self.assertTrue(report.retryable)

        # Replacement must be a different provider, selected by capabilities.
        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.GIT_OPERATIONS}),
                                  complete_steps=["step-2", "step-3"])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS],
            failed_provider="quota-provider",
            replacement_agent_id="ses-replacement",
        )
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.replacement_provider, "replacement-provider")
        self.assertNotEqual(outcome.replacement_provider, "quota-provider")


# --------------------------------------------------------------------------- 4. replacement by different CLI
class TestReplacementByDifferentCli(RecoveryTestCase):
    def test_different_cli_replacement_resumes_same_task(self):
        contract = make_contract(self.task_id, self.repo, cli="kilo")
        self._write_checkpoint(contract)

        # Original agent was kilo; it failed.
        signals = [FailureSignal(kind="session_interrupt", source="session",
                                 detail="kilo session interrupted",
                                 evidence={"pane": "2:0.1"})]
        report = self.manager.detect_failure(signals)
        self.assertEqual(report.failure_type, FailureType.INTERRUPTED)

        # Replacement is a different CLI (claude), selected by capabilities,
        # not provider name.
        claude = DifferentCliAdapter()
        self.workflow.register_adapter("claude-provider", claude)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS,
             Capability.TEST_RUNNER],
            failed_provider="kilo",
            replacement_agent_id="ses-claude",
        )
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.replacement_provider, "claude-provider")
        self.assertEqual(outcome.recovery_plan.checkpoint_seq, 1)

        report_obj = build_continuation_report(
            self.task_id, "claude-provider", "claude-3", "claude",
            outcome.recovery_plan.checkpoint_ref,
            verified=["read kilo checkpoint seq 1", "read git diff",
                      "confirmed capabilities match task needs"],
            assumed=["kilo's partial work is intact"],
            artifacts_read=["spec", "checkpoint", "diff", "evidence"],
            working_tree_clean=True, head_matches_checkpoint=True,
            partial_modifications=[], conflicting_modifications=[],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, claude)
        self.assertTrue(result.success)
        self.assertEqual(result.provider, "claude-provider")
        self.assertEqual(result.cli, "claude")


# --------------------------------------------------------------------------- 5. replacement with uncommitted changes
class TestReplacementWithUncommittedChanges(RecoveryTestCase):
    def test_uncommitted_changes_not_discarded_on_resume(self):
        contract = make_contract(self.task_id, self.repo)
        # Uncommitted modification present in working tree but not in checkpoint.
        with open(os.path.join(self.repo, "draft.py"), "w") as f:
            f.write("draft\n")
        contract.modified_files = ["README.md"]
        self._write_checkpoint(contract)

        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.GIT_OPERATIONS}),
                                  complete_steps=["step-2", "step-3"])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS],
            failed_provider="kilo",
            replacement_agent_id="ses-replacement",
        )
        self.assertTrue(outcome.success)
        wt = outcome.recovery_plan.working_tree
        self.assertTrue(wt.is_dirty)
        self.assertIn("draft.py", wt.untracked_files)
        # Unfinished work preserved.
        self.assertTrue(os.path.exists(os.path.join(self.repo, "draft.py")))

        report_obj = build_continuation_report(
            self.task_id, "replacement-provider", "replacement-model",
            "replacement-cli", outcome.recovery_plan.checkpoint_ref,
            verified=["confirmed draft.py present and untracked"],
            assumed=["draft.py belongs to previous agent; keep it"],
            artifacts_read=["spec", "checkpoint", "diff", "evidence"],
            working_tree_clean=False, head_matches_checkpoint=True,
            partial_modifications=[], conflicting_modifications=["draft.py"],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, replacement)
        self.assertTrue(result.success)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "draft.py")))


# --------------------------------------------------------------------------- 6. conflicting branch modifications
class TestConflictingBranchModifications(RecoveryTestCase):
    def test_conflicting_modifications_block_resume_until_acknowledged(self):
        contract = make_contract(self.task_id, self.repo)
        # conflict.py is tracked (committed) but then modified out-of-band and
        # NOT recorded in the checkpoint -> a conflicting modification.
        with open(os.path.join(self.repo, "conflict.py"), "w") as f:
            f.write("v1\n")
        subprocess.run(["git", "add", "conflict.py"], cwd=self.repo,
                       capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "add conflict.py"],
                       cwd=self.repo, capture_output=True)
        # Out-of-band modification to a tracked file.
        with open(os.path.join(self.repo, "conflict.py"), "w") as f:
            f.write("v2-out-of-band\n")
        self._write_checkpoint(contract)

        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.GIT_OPERATIONS}),
                                  complete_steps=["step-2", "step-3"])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS],
            failed_provider="kilo",
            replacement_agent_id="ses-replacement",
        )
        wt = outcome.recovery_plan.working_tree
        self.assertIn("conflict.py", wt.conflicting_modifications)
        # Safe to resume is False because of unacknowledged conflicting changes.
        self.assertFalse(outcome.recovery_plan.safe_to_resume)
        self.assertTrue(any("conflict" in b for b in outcome.recovery_plan.blockers))

        # Without acknowledging in the continuation report, resume is rejected.
        report_obj = build_continuation_report(
            self.task_id, "replacement-provider", "replacement-model",
            "replacement-cli", outcome.recovery_plan.checkpoint_ref,
            verified=["read checkpoint", "read git diff"],
            assumed=[],
            artifacts_read=["spec", "checkpoint", "diff"],
            working_tree_clean=True, head_matches_checkpoint=True,
            partial_modifications=[], conflicting_modifications=["conflict.py"],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, replacement)
        self.assertFalse(result.success)
        self.assertIsNotNone(result.error)


# --------------------------------------------------------------------------- 7. interrupted QA execution
class TestInterruptedQA(RecoveryTestCase):
    def test_interrupted_qa_execution_resumed_from_checkpoint(self):
        contract = make_contract(self.task_id, self.repo)
        contract.remaining_steps = [
            TaskStep(id="step-2", description="implement", status="pending"),
            TaskStep(id="step-3", description="run QA tests", status="pending"),
        ]
        self._write_checkpoint(contract)

        signals = [FailureSignal(kind="session_interrupt", source="session",
                                 detail="QA run interrupted: exit code 137",
                                 evidence={"exit_code": 137})]
        report = self.manager.detect_failure(signals)
        self.assertEqual(report.failure_type, FailureType.INTERRUPTED)
        self.assertTrue(report.retryable)

        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.TEST_RUNNER}),
                                  complete_steps=["step-2", "step-3"],
                                  test_results=[{
                                      "id": "tr-qa", "type": "test_result",
                                      "taskId": self.task_id, "exitCode": 0,
                                      "stdout": "QA passed", "stderr": "",
                                  }])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.TEST_RUNNER],
            failed_provider="kilo",
            replacement_agent_id="ses-replacement",
        )
        self.assertTrue(outcome.success)

        report_obj = build_continuation_report(
            self.task_id, "replacement-provider", "replacement-model",
            "replacement-cli", outcome.recovery_plan.checkpoint_ref,
            verified=["re-ran QA tests from checkpoint state"],
            assumed=["QA environment unchanged"],
            artifacts_read=["spec", "checkpoint", "diff", "evidence"],
            working_tree_clean=True, head_matches_checkpoint=True,
            partial_modifications=[], conflicting_modifications=[],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, replacement)
        self.assertTrue(result.success)
        self.assertIn("step-3", result.steps_completed)
        self.assertEqual(len(result.test_results), 1)


# --------------------------------------------------------------------------- 8. recovery from last valid checkpoint
class TestRecoveryFromLastValidCheckpoint(RecoveryTestCase):
    def test_resumes_from_last_valid_checkpoint_not_from_scratch(self):
        contract = make_contract(self.task_id, self.repo)
        self._write_checkpoint(contract)  # seq 1

        # Advance: modify contract and write a second checkpoint (seq 2).
        contract2 = make_contract(self.task_id, self.repo)
        contract2.completed_steps.append(TaskStep(id="step-2",
                                                  description="implement feature",
                                                  status="done",
                                                  completed_at=now_iso()))
        contract2.remaining_steps = [
            TaskStep(id="step-3", description="run tests", status="pending"),
        ]
        contract2.modified_files = ["README.md", "feature.py"]
        self._write_checkpoint(contract2)  # seq 2

        # Simulate failure after seq 2; recovery must resume from seq 2 (last valid).
        signals = [FailureSignal(kind="process_dead", source="process",
                                 detail="crashed after checkpoint 2",
                                 evidence={"pid": 555})]
        report = self.manager.detect_failure(signals)
        self.assertEqual(report.failure_type, FailureType.CRASH)

        replacement = MockAdapter("replacement-provider", "replacement-model",
                                  "replacement-cli",
                                  capabilities=CapabilitySet(
                                      capabilities={Capability.FILE_EDIT,
                                                    Capability.SHELL_EXEC,
                                                    Capability.GIT_OPERATIONS}),
                                  complete_steps=["step-3"],
                                  modify_files=[])
        self.workflow.register_adapter("replacement-provider", replacement)

        outcome = self.workflow.handoff(
            self.task_id, self.repo,
            [Capability.FILE_EDIT, Capability.SHELL_EXEC, Capability.GIT_OPERATIONS],
            failed_provider="kilo",
            replacement_agent_id="ses-replacement",
        )
        self.assertEqual(outcome.recovery_plan.checkpoint_seq, 2)
        self.assertEqual(outcome.recovery_plan.task_contract.completed_steps[-1].id,
                         "step-2")
        self.assertEqual(len(outcome.recovery_plan.task_contract.remaining_steps), 1)

        report_obj = build_continuation_report(
            self.task_id, "replacement-provider", "replacement-model",
            "replacement-cli", outcome.recovery_plan.checkpoint_ref,
            verified=["resumed from checkpoint seq 2 (last valid)"],
            assumed=["step-2 already complete per checkpoint"],
            artifacts_read=["spec", "checkpoint", "diff", "evidence"],
            working_tree_clean=True, head_matches_checkpoint=True,
            partial_modifications=[], conflicting_modifications=[],
        )
        result, plan = self.manager.resume(
            self.task_id, self.repo, report_obj, replacement)
        self.assertTrue(result.success)
        self.assertIn("step-3", result.steps_completed)


# --------------------------------------------------------------------------- capability-based selection
class TestCapabilityBasedSelection(RecoveryTestCase):
    def test_replacement_selected_by_capabilities_not_provider_name(self):
        kilo = MockAdapter("kilo", "kilo-m", "kilo",
                           capabilities=CapabilitySet(
                               capabilities={Capability.FILE_EDIT}))
        claude = MockAdapter("claude", "claude-m", "claude",
                             capabilities=CapabilitySet(
                                 capabilities={Capability.FILE_EDIT,
                                               Capability.SHELL_EXEC,
                                               Capability.GIT_OPERATIONS,
                                               Capability.TEST_RUNNER}))
        self.workflow.register_adapter("kilo", kilo)
        self.workflow.register_adapter("claude", claude)

        # Task needs git_operations + test_runner: kilo lacks them; claude qualifies.
        sel = self.workflow.select_replacement(
            [Capability.FILE_EDIT, Capability.GIT_OPERATIONS,
             Capability.TEST_RUNNER], exclude_providers=["kilo"])
        self.assertIsNotNone(sel)
        self.assertEqual(sel.provider, "claude")

        # Excluding claude leaves kilo which lacks required caps -> best-effort only.
        sel2 = self.workflow.select_replacement(
            [Capability.TEST_RUNNER], exclude_providers=["claude"])
        self.assertIsNotNone(sel2)
        self.assertFalse(sel2.capabilities.has_all([Capability.TEST_RUNNER]))


# --------------------------------------------------------------------------- evidence invalidation
class TestEvidenceInvalidation(RecoveryTestCase):
    def test_test_invalidated_when_source_changed(self):
        contract = make_contract(self.task_id, self.repo)
        contract.modified_files = ["app/core.py"]
        self._write_checkpoint(contract)

        # Now source changed since checkpoint: app/core.py modified again.
        os.makedirs(os.path.join(self.repo, "app"), exist_ok=True)
        with open(os.path.join(self.repo, "app", "core.py"), "w") as f:
            f.write("changed\n")

        checkpoint = self.store.read_checkpoint(self.task_id)
        wt = self.manager.inspect_working_tree(self.repo, checkpoint)
        self.assertTrue(wt.working_tree_changed_since_checkpoint)

        invalidated = self.manager.invalidate_stale_evidence(contract, wt)
        self.assertGreater(len(invalidated), 0)
        # Invalidated evidence should be marked invalidated.
        for ev in contract.evidence:
            if ev.get("invalidated"):
                self.assertEqual(ev["invalidated_reason"],
                                 "source code changed since evidence gathered")


# --------------------------------------------------------------------------- lease concurrency
class TestLeaseConcurrency(RecoveryTestCase):
    def test_two_agents_cannot_hold_same_branch_lease(self):
        lm = LeaseManager(self.recovery_root)
        lm.acquire(self.task_id, "agent-a", "develop")
        with self.assertRaises(LeaseHeldError):
            lm.acquire(self.task_id, "agent-b", "develop")
        # agent-a can release its own lease.
        lease = lm._load(self.task_id)
        self.assertTrue(lm.release(self.task_id, "agent-a", lease.lease_id))
        # Now agent-b can acquire.
        lm.acquire(self.task_id, "agent-b", "develop")


if __name__ == "__main__":
    unittest.main(verbosity=2)
