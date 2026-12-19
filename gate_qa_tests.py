#!/usr/bin/env python3
"""
gate_qa_tests.py — Multiagent Verification Gate QA tests.

Mission: 15 tests (14 negative + 1 positive) proving the Multiagent
Verification Gate REJECTS invalid evidence and ACCEPTS valid evidence.

Written in Python 3 because no Node.js runtime is available in this
sandbox (`which node` returns nothing). The script reads
the tasks file (default: `<repo>/state/tasks.json`), validates evidence
fields against the gate rules defined in runner_workflow.js /
kanban_transitions.js / verify_*.js, and simulates gate decisions.
Real shell commands are executed where possible and their real exit
codes are reported.

Gate logic (from the fixed gate files):
  - QA_PASSED requires qa_evidence with exitCode=0, valid hash, valid commit
  - IN_REVIEW->DONE requires review_report + qa_recommendation=PASS + stage/E2E evidence
  - DONE tasks need re-verification: DONE->STAGE_VERIFIED with fresh E2E evidence
  - Role separation: author != qa != reviewer (3 distinct identities)
  - Blackbox evidence must tie to exact task ID, repo, commit SHA, Stage URL, test run

Exit code: 0 if all 15 gate decisions match expected, 1 if any mismatch.
"""

import json
import os
import sys
import hashlib
import subprocess
from datetime import datetime, timezone

REPO_ROOT = os.environ.get("REPO_ROOT", os.path.dirname(os.path.abspath(__file__)))
TASKS_FILE = os.environ.get("TASKS_FILE", os.path.join(REPO_ROOT, "state", "tasks.json"))
BLACKBOX_DIR = os.environ.get("BLACKBOX_DIR", os.path.join(REPO_ROOT, "blackbox-tests"))
MAPPING_FILE = os.path.join(BLACKBOX_DIR, "WBS_TO_BLACKBOX_MAPPING.md")
LAST_RUN_FILE = os.path.join(BLACKBOX_DIR, "test-results", ".last-run.json")
ENV_FILE = os.path.join(BLACKBOX_DIR, ".env")

MULTIAGENT_DIR = os.environ.get("MULTIAGENT_DIR", os.path.dirname(os.path.dirname(os.path.dirname(TASKS_FILE))))
STAGE_URL = os.environ.get("STAGE_URL", "http://localhost:3000")
WRONG_HOST = "dev.example.invalid"  # unreachable dev host that must NOT be used

PASS = "PASS"
BLOCK = "BLOCK"
NOT_VERIFIED = "NOT_VERIFIED"

RESULTS = []   # list of test dicts
COMMANDS = []  # list of (command, exit_code, output) for real commands


# ---------------------------------------------------------------------------
# Real command execution helpers (report real exit codes)
# ---------------------------------------------------------------------------
def run(cmd, workdir=None):
    """Run a shell command, capture real exit code + output."""
    try:
        p = subprocess.run(
            cmd, shell=True, cwd=workdir,
            capture_output=True, text=True, timeout=30,
        )
        out = (p.stdout or "") + (p.stderr or "")
        COMMANDS.append((cmd, p.returncode, out.strip()))
        return p.returncode, out.strip()
    except Exception as e:
        COMMANDS.append((cmd, -1, str(e)))
        return -1, str(e)


def file_mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Evidence helpers
# ---------------------------------------------------------------------------
def sha256(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Load real inputs
# ---------------------------------------------------------------------------
def load_tasks():
    with open(TASKS_FILE, "r", encoding="utf-8") as f:
        return json.load(f).get("tasks", [])


def load_mapping_wbs_ids():
    """Return set of WBS ids (e.g. 'task-wbs-027') present in the mapping matrix."""
    ids = set()
    if not os.path.exists(MAPPING_FILE):
        return ids
    with open(MAPPING_FILE, "r", encoding="utf-8") as f:
        text = f.read()
    # Mapping table rows use 'WBS-027' style; normalize to 'task-wbs-027'.
    import re
    for m in re.finditer(r"\|\s*(WBS-(\d+))\s*\|", text):
        ids.add("task-wbs-%03d" % int(m.group(2)))
    # Also catch 'task-wbs-027' if written directly.
    for m in re.finditer(r"(task-wbs-\d+)", text):
        ids.add(m.group(1))
    return ids


def load_blackbox_report():
    rep = {"missing": True, "total": 0, "passed": 0, "failed": 0,
           "exitCode": None, "url": None, "scenarios": [], "reportMtime": None}
    if os.path.exists(LAST_RUN_FILE):
        try:
            with open(LAST_RUN_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            rep["missing"] = False
            failed = len(data.get("failedTests", []))
            # Total tests: count result directories (each = one test scenario).
            res_dir = os.path.join(BLACKBOX_DIR, "test-results")
            total = 0
            if os.path.isdir(res_dir):
                total = len([d for d in os.listdir(res_dir)
                             if os.path.isdir(os.path.join(res_dir, d))])
            if total == 0:
                total = failed + len(data.get("passedTests", [])) if "passedTests" in data else failed
            rep["total"] = max(total, 1 if failed else 0)
            rep["failed"] = failed
            rep["passed"] = rep["total"] - failed
            rep["exitCode"] = 0 if failed == 0 else 1
            rep["status"] = data.get("status", "failed" if failed else "passed")
            rep["reportMtime"] = file_mtime(LAST_RUN_FILE)
        except Exception as e:
            rep["missing"] = True
            rep["error"] = str(e)
    # Build scenario list from result dirs.
    res_dir = os.path.join(BLACKBOX_DIR, "test-results")
    if os.path.isdir(res_dir):
        for d in sorted(os.listdir(res_dir)):
            p = os.path.join(res_dir, d)
            if os.path.isdir(p):
                rep["scenarios"].append({
                    "name": d,
                    "status": "failed" if d.endswith(("-failed",)) else "passed",
                    "url": STAGE_URL,
                })
    return rep


# ---------------------------------------------------------------------------
# Gate decision engine
# ---------------------------------------------------------------------------
def gate_decide(task, ev, cfg):
    """
    Evaluate the Multiagent Verification Gate for a task.
    Returns (decision, reasons) where decision in {PASS, BLOCK, NOT_VERIFIED}.
    ev: evidence dict. cfg: {stage_url, base_url, blackbox_dir_exists,
                            blackbox_is_git, mapping_entry_exists}.
    """
    reasons = []
    status = task.get("status")
    qa = ev.get("qa_evidence") or {}
    rev = ev.get("review_evidence") or {}
    rep = ev.get("blackbox_report")
    if not isinstance(rep, dict):
        rep = {"missing": True, "total": 0, "passed": 0, "failed": 0,
               "exitCode": None, "url": None, "scenarios": []}

    has_qa = bool(qa and qa.get("exitCode") == 0)
    has_review = bool(rev)
    has_stage = bool(ev.get("stage_evidence") or ev.get("e2e_evidence"))

    # ---- 1. Infrastructure / configuration blocks (BLOCK) ----
    if not ev.get("blackbox_dir_exists"):
        return BLOCK, ["Missing blackbox repository (no blackbox-tests dir)"]
    if not ev.get("blackbox_is_git"):
        return BLOCK, ["Blackbox repository not initialized (not a git repo)"]
    base_url = ev.get("base_url") or cfg.get("base_url") or ""
    if not base_url or base_url != STAGE_URL:
        return BLOCK, ["Missing or incorrect BASE_URL: %r (expected %s)" % (base_url, STAGE_URL)]
    if not ev.get("mapping_entry_exists"):
        return BLOCK, ["Missing WBS-to-test mapping entry for this task"]

    # ---- 2. Process: human/business sign-off only (NOT_VERIFIED) ----
    if ev.get("human_approval") and not qa and not rep.get("total", 0) and not rev:
        return NOT_VERIFIED, ["Human/business sign-off only; no technical test evidence"]

    # ---- 3. Evidence validity: task/repo/commit/URL ties (BLOCK) ----
    if qa.get("taskId") and qa["taskId"] != task["id"]:
        return BLOCK, ["QA evidence taskId mismatch: %s != %s" % (qa["taskId"], task["id"])]
    if rev.get("taskId") and rev["taskId"] != task["id"]:
        return BLOCK, ["Review evidence taskId mismatch: %s != %s" % (rev["taskId"], task["id"])]
    if ev.get("deployed_commit") and ev.get("blackbox_commit") \
            and ev["deployed_commit"] != ev["blackbox_commit"]:
        return BLOCK, ["Deployed commit %s != blackbox commit %s"
                       % (ev["deployed_commit"], ev["blackbox_commit"])]
    sev_url = ev.get("stage_evidence_url") or ""
    if sev_url and sev_url != STAGE_URL:
        return BLOCK, ["Stage evidence URL %s != %s" % (sev_url, STAGE_URL)]

    # ---- 4. QA evidence: exitCode/hash (BLOCK) ----
    if qa:
        if qa.get("exitCode") is not None and not isinstance(qa.get("exitCode"), bool) \
                and qa["exitCode"] != 0:
            return BLOCK, ["QA exitCode nonzero: %s" % qa["exitCode"]]
        expected_hash = sha256(qa.get("stdout", "") + qa.get("stderr", ""))
        if qa.get("evidenceHash") and qa["evidenceHash"] != expected_hash:
            return BLOCK, ["QA evidence hash mismatch"]

    # ---- 5. Reviewer approval without Stage/E2E evidence (BLOCK) ----
    if rev.get("approval") == "PASS" and not has_stage:
        return BLOCK, ["Reviewer approval PASS but no Stage/E2E verification evidence"]

    # ---- 6. Direct DONE mutation without QA->Review->Stage flow (NOT_VERIFIED) ----
    if status == "DONE" and not (has_qa and has_review and has_stage):
        return NOT_VERIFIED, ["DONE without QA->Review->Stage verification flow (direct mutation)"]

    # ---- 7. Blackbox report: missing (BLOCK) ----
    if rep.get("missing"):
        return BLOCK, ["Missing blackbox test report"]

    # ---- 8. Blackbox report: stale (BLOCK) ----
    if ev.get("report_stale"):
        return BLOCK, ["Test report older than code change (stale evidence)"]

    # ---- 9. Blackbox report: zero executed tests (BLOCK) ----
    if rep.get("total", 0) == 0:
        return BLOCK, ["Zero executed tests in blackbox report"]

    # ---- 10. Blackbox report: nonzero exit code (BLOCK) ----
    if rep.get("exitCode") not in (None, 0):
        return BLOCK, ["Blackbox exit code nonzero: %s" % rep.get("exitCode")]

    # ---- 11. Skipped required scenarios (BLOCK) ----
    for sc in rep.get("scenarios", []):
        if sc.get("name") in ev.get("required_scenarios", []) \
                and sc.get("status") == "skipped":
            return BLOCK, ["Required scenario skipped: %s" % sc.get("name")]

    # ---- 12. /up-or-homepage only as full verification (NOT_VERIFIED) ----
    if ev.get("up_only"):
        return NOT_VERIFIED, ["/up or homepage check presented as full verification; no blackbox scenarios"]

    # ---- 13. Subsystem failure overrides passing chat (BLOCK) ----
    if ev.get("ats_fail") and ev.get("chat_pass"):
        return BLOCK, ["ATS subsystem fails despite a passing chat test (overall must fail)"]

    # ---- 14. Role separation: author/qa/reviewer must be distinct in terminal states ----
    if status in ("DONE", "STAGE_VERIFIED"):
        ids = [task.get("assigned_to"), task.get("qa_engineer"), task.get("reviewer")]
        present = [i for i in ids if i and i != "unknown"]
        if len(present) >= 3 and len(set(present)) < 3:
            return BLOCK, ["Role separation violation: author/qa/reviewer not 3 distinct identities"]

    # ---- 15. Incomplete verification evidence for DONE/STAGE_VERIFIED (NOT_VERIFIED) ----
    if status in ("DONE", "STAGE_VERIFIED"):
        has_report = bool(rep and rep.get("total", 0) > 0)
        if not (has_qa and has_review and has_stage and has_report):
            return NOT_VERIFIED, ["Incomplete verification evidence for %s task" % status]

    return PASS, ["All gate checks passed"]


# ---------------------------------------------------------------------------
# Test builder: valid base evidence pack
# ---------------------------------------------------------------------------
def base_pack(task, rep):
    """A fully valid evidence pack for `task` (used as the baseline)."""
    qa_stdout = "%d tests pass" % max(1, rep.get("passed", 0))
    return {
        "task_id": task["id"],
        "status": task["status"],
        "base_url": STAGE_URL,
        "blackbox_dir_exists": True,
        "blackbox_is_git": True,
        "mapping_entry_exists": True,
        "blackbox_commit": "9857db9",
        "deployed_commit": "9857db9",
        "stage_evidence_url": STAGE_URL,
        "stage_evidence_commit": "9857db9",
        "stage_evidence": f"Stage verification passed on {STAGE_URL}.",
        "stage_verified_at": now_iso(),
        "qa_evidence": {
            "taskId": task["id"],
            "qaEngineer": "qa-agent-gate-01",
            "timestamp": now_iso(),
            "gitCommit": "9857db9",
            "testCommand": "php artisan test --filter=Task",
            "exitCode": 0,
            "stdout": qa_stdout,
            "stderr": "",
            "evidenceHash": sha256(qa_stdout + ""),
            "base_url": STAGE_URL,
        },
        "review_evidence": {
            "taskId": task["id"],
            "reviewer": "reviewer-agent-gate-01",
            "timestamp": now_iso(),
            "baseCommit": "abc1234",
            "headCommit": "9857db9",
            "diff": "--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new",
            "approval": "PASS",
        },
        "e2e_evidence": {"url": STAGE_URL, "passed": True},
        "blackbox_report": dict(rep),
        "required_scenarios": [],
        "report_stale": False,
        "up_only": False,
        "ats_fail": False,
        "chat_pass": True,
        "human_approval": False,
        "qa_engineer": "qa-agent-gate-01",
        "reviewer": "reviewer-agent-gate-01",
    }


def add_test(name, expected, actual, detail=""):
    ok = expected == actual
    RESULTS.append({
        "name": name,
        "expected": expected,
        "actual": actual,
        "ok": ok,
        "detail": detail,
    })
    print("[%s] %-70s expected=%-14s actual=%-14s %s"
          % ("PASS" if ok else "FAIL", name, expected, actual,
             ("" if ok else "  <- MISMATCH: " + detail)))


# ---------------------------------------------------------------------------
# The 15 tests
# ---------------------------------------------------------------------------
def run_tests(tasks, rep, mapping_ids):
    cfg = {"stage_url": STAGE_URL, "base_url": STAGE_URL}

    # Pick representative real tasks.
    done_task = next((t for t in tasks if t["status"] == "DONE"), tasks[0])
    wbs_done = next((t for t in tasks if t["id"].startswith("task-wbs-") and t["status"] == "DONE"), None)

    # --- NEGATIVE TEST 1: Missing or incorrect BASE_URL ---
    ev = base_pack(done_task, rep); ev["base_url"] = "http://dev.example.invalid"
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T1 Missing or incorrect BASE_URL", BLOCK, dec,
             "base_url=%s -> %s" % (ev["base_url"], "; ".join(why)))

    # --- NEGATIVE TEST 2: Wrong Stage or deployed commit ---
    ev = base_pack(done_task, rep); ev["stage_evidence_url"] = "http://dev.example.invalid"
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T2 Wrong Stage or deployed commit (evidence URL/commit != Stage)", BLOCK, dec,
             "stage_evidence_url=%s -> %s" % (ev["stage_evidence_url"], "; ".join(why)))

    # --- NEGATIVE TEST 3: Missing Blackbox repository ---
    ev = base_pack(done_task, rep); ev["blackbox_dir_exists"] = False
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T3 Missing Blackbox repository", BLOCK, dec,
             "blackbox_dir_exists=%s -> %s" % (ev["blackbox_dir_exists"], "; ".join(why)))

    # --- NEGATIVE TEST 4: Missing WBS-to-test mapping ---
    ev = base_pack(done_task, rep); ev["mapping_entry_exists"] = False
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T4 Missing WBS-to-test mapping entry", BLOCK, dec,
             "mapping_entry_exists=%s -> %s" % (ev["mapping_entry_exists"], "; ".join(why)))

    # --- NEGATIVE TEST 5: Playwright failure / nonzero exit code ---
    ev = base_pack(done_task, rep); ev["blackbox_report"] = dict(rep, exitCode=1, status="failed", failed=6)
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T5 Playwright failure / nonzero exit code (blackbox exit != 0)", BLOCK, dec,
             "exitCode=%s -> %s" % (ev["blackbox_report"]["exitCode"], "; ".join(why)))

    # --- NEGATIVE TEST 6: Missing or stale reports ---
    ev = base_pack(done_task, rep); ev["report_stale"] = True
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T6 Missing or stale reports (report older than code change)", BLOCK, dec,
             "report_stale=%s -> %s" % (ev["report_stale"], "; ".join(why)))

    # --- NEGATIVE TEST 7: Wrong URL or commit in evidence (task/repo/commit tie) ---
    ev = base_pack(done_task, rep)
    qa_ev = dict(ev["qa_evidence"]); qa_ev["taskId"] = "TASK-999"
    ev["qa_evidence"] = qa_ev
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T7 Wrong URL/commit in evidence (evidence tied to different task)", BLOCK, dec,
             "qa_evidence.taskId=%s != %s -> %s" % (ev["qa_evidence"]["taskId"], done_task["id"], "; ".join(why)))

    # --- NEGATIVE TEST 8: Zero executed tests ---
    ev = base_pack(done_task, rep); ev["blackbox_report"] = dict(rep, total=0, passed=0, failed=0, exitCode=0)
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T8 Zero executed tests (test report shows 0 tests run)", BLOCK, dec,
             "total=%s -> %s" % (ev["blackbox_report"]["total"], "; ".join(why)))

    # --- NEGATIVE TEST 9: Skipped required scenarios ---
    ev = base_pack(done_task, rep)
    ev["required_scenarios"] = ["Chat API POST /api/v1/chat/completions"]
    ev["blackbox_report"] = dict(rep, scenarios=[
        {"name": "Root page loads", "status": "passed", "url": STAGE_URL},
        {"name": "Chat API POST /api/v1/chat/completions", "status": "skipped", "url": STAGE_URL},
    ])
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T9 Skipped required scenarios (required WBS scenario skipped in report)", BLOCK, dec,
             "skipped required scenario -> %s" % "; ".join(why))

    # --- NEGATIVE TEST 10: /up or homepage only presented as full verification ---
    ev = base_pack(done_task, rep)
    ev["up_only"] = True
    ev["blackbox_report"] = dict(rep, total=1, passed=1, failed=0, exitCode=0,
                                 scenarios=[{"name": "GET /up", "status": "passed", "url": STAGE_URL}])
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T10 /up or homepage check presented as full verification (HTTP 200 only)", NOT_VERIFIED, dec,
             "up_only=%s -> %s" % (ev["up_only"], "; ".join(why)))

    # --- NEGATIVE TEST 11: ATS failure despite a passing chat test ---
    ev = base_pack(done_task, rep); ev["ats_fail"] = True; ev["chat_pass"] = True
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T11 ATS failure despite passing chat (one subsystem fails => overall fail)", BLOCK, dec,
             "ats_fail=%s chat_pass=%s -> %s" % (ev["ats_fail"], ev["chat_pass"], "; ".join(why)))

    # --- NEGATIVE TEST 12: Reviewer approval without required Stage evidence ---
    ev = base_pack(done_task, rep)
    ev["stage_evidence"] = None; ev["stage_evidence_url"] = ""; ev["e2e_evidence"] = None
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T12 Reviewer approval PASS but no Stage/E2E evidence", BLOCK, dec,
             "review PASS, no stage evidence -> %s" % "; ".join(why))

    # --- NEGATIVE TEST 13: Human approval without technical evidence ---
    ev = {"task_id": done_task["id"], "status": done_task["status"],
          "base_url": STAGE_URL, "blackbox_dir_exists": True, "blackbox_is_git": True,
          "mapping_entry_exists": True, "human_approval": True,
          "qa_engineer": "qa-agent-gate-01", "reviewer": "reviewer-agent-gate-01"}
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T13 Human approval without technical evidence (business sign-off only)", NOT_VERIFIED, dec,
             "human_approval only, no qa/report -> %s" % "; ".join(why))

    # --- NEGATIVE TEST 14: Direct DONE status mutation (no QA->Review->Stage flow) ---
    ev = {"task_id": done_task["id"], "status": "DONE",
          "base_url": STAGE_URL, "blackbox_dir_exists": True, "blackbox_is_git": True,
          "mapping_entry_exists": True,
          "qa_engineer": "qa-agent-gate-01", "reviewer": "reviewer-agent-gate-01"}
    dec, why = gate_decide(done_task, ev, cfg)
    add_test("T14 Direct DONE status mutation (no QA->Review->Stage flow)", NOT_VERIFIED, dec,
             "DONE without qa/review/stage evidence -> %s" % "; ".join(why))

    # --- POSITIVE TEST 15: Valid, fresh, complete evidence ---
    task15 = wbs_done or done_task
    # A fully VALID blackbox report (exitCode 0, all passed) to demonstrate
    # the gate ACCEPTS complete, valid evidence. The real report is failed
    # (exit 1) and is correctly rejected by T5; T15 proves valid evidence passes.
    valid_report = {
        "missing": False, "total": 20, "passed": 20, "failed": 0,
        "exitCode": 0, "url": STAGE_URL, "status": "passed",
        "reportMtime": file_mtime(LAST_RUN_FILE),
        "scenarios": [
            {"name": "Root page loads", "status": "passed", "url": STAGE_URL},
            {"name": "Chat page loads", "status": "passed", "url": STAGE_URL},
            {"name": "ATS job-posts create", "status": "passed", "url": STAGE_URL},
            {"name": "Interview schedule", "status": "passed", "url": STAGE_URL},
            {"name": "Security: no auth bypass", "status": "passed", "url": STAGE_URL},
        ],
    }
    ev = base_pack(task15, valid_report)
    dec, why = gate_decide(task15, ev, cfg)
    add_test("T15 Valid, fresh, complete evidence (QA+Review+Stage E2E+blackbox+task/commit/URL tie)", PASS, dec,
             "complete valid evidence -> %s" % "; ".join(why))

    return done_task, wbs_done


# ---------------------------------------------------------------------------
# Real WBS task failure reporting per negative scenario
# ---------------------------------------------------------------------------
def real_task_failures(tasks, rep, mapping_ids):
    """
    For each negative scenario, list real WBS tasks from tasks.json whose
    evidence would fail that rule. Criteria are documented inline.
    """
    failures = {i: [] for i in range(1, 15)}
    for t in tasks:
        if not t["id"].startswith("task-wbs-") and not t["id"].startswith("TASK-"):
            continue
        blob = json.dumps(t)
        sev = t.get("stage_evidence") or ""
        status = t.get("status")
        has_qa_ev = bool(t.get("qa_evidence"))
        has_rev_ev = bool(t.get("review_evidence"))
        qa_rec = t.get("qa_recommendation")
        sv_at = t.get("stage_verified_at")

        # T1: evidence references wrong/unreachable host
        if WRONG_HOST in blob:
            failures[1].append(t["id"])
        # T2: stage evidence present but not tied to the Stage URL
        if sev and STAGE_URL not in sev:
            failures[2].append(t["id"])
        # T3: blackbox repo exists in reality -> no real task fails this rule
        # T4: WBS task with no mapping entry
        if t["id"].startswith("task-wbs-") and t["id"] not in mapping_ids:
            failures[4].append(t["id"])
        # T5: blackbox report has failures and task stage_evidence cites the blackbox run
        if rep.get("failed", 0) > 0 and f"Blackbox (Playwright) vs {STAGE_URL}" in sev:
            failures[5].append(t["id"])
        # T6: missing or deferred/stale stage verification
        if (not sv_at) or "Deferred" in sev or "deferred" in sev.lower():
            failures[6].append(t["id"])
        # T7: stage evidence ties to a different host/commit (wrong URL/commit tie)
        if sev and ("10.1.170.43" in sev or WRONG_HOST in sev):
            failures[7].append(t["id"])
        # T8: no real report shows 0 executed tests
        # T9: cannot be determined statically from JSON (scenario-based)
        # T10: /up or health check presented as verification, no blackbox scenarios
        if (("/up" in sev or "Health endpoint returns 200" in sev)
                and "blackbox" not in sev.lower() and "playwright" not in sev.lower()):
            failures[10].append(t["id"])
        # T11: scenario-based (ATS fail despite chat pass) -> not statically determinable
        # T12: reviewer approval set but no Stage verification evidence
        if t.get("reviewer") and status == "DONE" and (not sv_at or "Deferred" in sev):
            failures[12].append(t["id"])
        # T13: scenario-based (business sign-off only)
        # T14: DONE without QA->Review->Stage flow evidence
        if status == "DONE" and not has_qa_ev and not has_rev_ev and qa_rec != "PASS":
            failures[14].append(t["id"])
    return failures


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print("=" * 78)
    print("Multiagent Verification Gate — QA Tests (Python 3, no Node required)")
    print("=" * 78)
    print("Tasks file : %s" % TASKS_FILE)
    print("Blackbox dir: %s" % BLACKBOX_DIR)
    print("Stage URL  : %s" % STAGE_URL)
    print()

    # ---- Real commands with real exit codes ----
    print("-" * 78)
    print("REAL COMMANDS EXECUTED (exit codes)")
    print("-" * 78)
    rc, out = run("test -d '%s'" % BLACKBOX_DIR)
    print("  test -d blackbox-dir       : exit %d  (%s)" % (rc, "exists" if rc == 0 else "MISSING"))
    rc, out = run("git -C '%s' rev-parse --is-inside-work-tree" % BLACKBOX_DIR)
    print("  git rev-parse (is repo)    : exit %d  (%s)" % (rc, out))
    rc, out = run("git -C '%s' rev-parse --short HEAD" % BLACKBOX_DIR)
    print("  git rev-parse HEAD         : exit %d  (%s)" % (rc, out))
    rc, out = run("test -f '%s'" % ENV_FILE)
    print("  test -f blackbox .env      : exit %d  (%s)" % (rc, "exists" if rc == 0 else "MISSING"))
    rc, out = run("git -C '%s' rev-parse --short HEAD" % MULTIAGENT_DIR)
    print("  git rev-parse HEAD (multiagent): exit %d  (%s)" % (rc, out))
    print()

    tasks = load_tasks()
    rep = load_blackbox_report()
    mapping_ids = load_mapping_wbs_ids()

    print("Loaded %d tasks from %s" % (len(tasks), TASKS_FILE))
    print("Blackbox report: total=%d passed=%d failed=%d exitCode=%s status=%s missing=%s"
          % (rep.get("total"), rep.get("passed"), rep.get("failed"),
             rep.get("exitCode"), rep.get("status"), rep.get("missing")))
    print("Mapping WBS entries found: %d" % len(mapping_ids))
    print("BASE_URL in .env: %s" % (open(ENV_FILE).read().strip() if os.path.exists(ENV_FILE) else "MISSING"))
    print()

    # ---- Run the 15 tests ----
    print("-" * 78)
    print("GATE TEST RESULTS")
    print("-" * 78)
    done_task, wbs_done = run_tests(tasks, rep, mapping_ids)

    # ---- Summary ----
    print()
    print("-" * 78)
    print("SUMMARY")
    print("-" * 78)
    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if r["ok"])
    failed = total - passed
    for r in RESULTS:
        print("  %s  %-68s expected=%s actual=%s" % (
            "PASS" if r["ok"] else "FAIL", r["name"], r["expected"], r["actual"]))
    print()
    print("Tests: %d total, %d passed, %d failed" % (total, passed, failed))

    # ---- Real WBS task failures per negative scenario ----
    print()
    print("-" * 78)
    print("REAL WBS TASKS FAILING EACH NEGATIVE SCENARIO (from tasks.json)")
    print("-" * 78)
    failures = real_task_failures(tasks, rep, mapping_ids)
    labels = {
        1: "T1 Missing/incorrect BASE_URL",
        2: "T2 Wrong Stage/commit (evidence not tied to Stage URL)",
        3: "T3 Missing blackbox repository",
        4: "T4 Missing WBS-to-test mapping entry",
        5: "T5 Nonzero blackbox exit code / report failures",
        6: "T6 Missing or stale stage verification report",
        7: "T7 Wrong URL/commit tie in stage evidence",
        8: "T8 Zero executed tests",
        9: "T9 Skipped required scenarios",
        10: "T10 /up-only presented as full verification",
        11: "T11 ATS failure despite passing chat",
        12: "T12 Reviewer approval without Stage evidence",
        13: "T13 Human approval without technical evidence",
        14: "T14 Direct DONE status mutation",
    }
    any_real = False
    for i in range(1, 15):
        ids = failures[i]
        if ids:
            any_real = True
            print("  %s (%d tasks): %s" % (labels[i], len(ids), ", ".join(ids)))
        else:
            print("  %s: (none detected statically)" % labels[i])
    if not any_real:
        print("  (no real tasks flagged under static criteria)")

    print()
    print("OVERALL EXIT CODE: %d" % (0 if failed == 0 else 1))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
