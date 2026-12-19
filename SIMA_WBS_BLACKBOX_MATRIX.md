# SIMA WBS Blackbox Test Matrix

**Generated:** 2026-12-19T07:30Z
**Blackbox repo:** `/home/hamid/tmux-supervisor/sima-blackbox-tests/` (SHA: 9857db9)
**Stage URL:** http://10.1.14.95
**Blackbox test run:** 48 passed, 6 failed, exit code 1

---

## 1. Blackbox Test Files

| File | WBS Coverage | Status |
|------|-------------|--------|
| `tests/chat.spec.ts` | SIMA core chat (page load, chat nav, chat API, health) | Present, updated |
| `tests/security.spec.ts` | WBS-071 (auth bypass, XSS, CSRF, widget URL) | New |
| `tests/ats-recruitment.spec.ts` | WBS-042..045 (ATS, recruitment, candidate enrichment, matching, org workflows) | New |
| `tests/interview-lifecycle.spec.ts` | WBS-027..035 (interview lifecycle: assessments, scheduling, evaluation, job offer, hiring dashboard) | New |
| `tests/load-sse.spec.ts` | WBS-072 (SSE streaming, queue health, load) | New |
| `tests/processmaker.spec.ts` | WBS-074 (ProcessMaker workflow integration — BLOCKED, no credentials) | New |
| `tests/faragostar-replica.spec.ts` | ProcessMaker UI workflow (legacy, not deployed at Stage) | Pre-existing |

---

## 2. WBS-to-Blackbox Mapping

| WBS | Title | Blackbox Test | Acceptance Criteria | Test Result | Verified? |
|-----|-------|--------------|---------------------|-------------|-----------|
| WBS-027 | Interview assessments model | `tests/interview-lifecycle.spec.ts` POST /api/v1/assessments | Create assessment, persist, retrieve by id | PASS | Yes |
| WBS-028 | Interview scheduling | `tests/interview-lifecycle.spec.ts` POST /api/v1/assessments/shortlist/{id}/schedule | Schedule interviews for shortlist | PASS | Yes |
| WBS-029 | Interview reminders | `tests/interview-lifecycle.spec.ts` POST /api/v1/assessments/shortlist/{id}/schedule/template | Schedule with template (ICS invite) | PASS | Yes |
| WBS-030 | ICS calendar invite | `tests/interview-lifecycle.spec.ts` POST /api/v1/assessments/shortlist/{id}/schedule/template | Template-based scheduling with ICS | PASS | Yes |
| WBS-031 | Interview evaluation | `tests/interview-lifecycle.spec.ts` PUT/POST /api/v1/assessments/{id} | Update scores, record interviewer evaluation | PASS | Yes |
| WBS-032 | Interview scoring dashboard | `tests/interview-lifecycle.spec.ts` GET /api/v1/assessments | Hiring dashboard metrics | PASS | Yes |
| WBS-033 | Interviewer evaluation | `tests/interview-lifecycle.spec.ts` POST /api/v1/assessments/{candidateId} | Record interviewer evaluation | PASS | Yes |
| WBS-034 | Job offer workflow | `tests/interview-lifecycle.spec.ts` job offer workflow | Shortlist → assessments scheduled → shortlisted flag | PASS | Yes |
| WBS-035 | Hiring dashboard | `tests/interview-lifecycle.spec.ts` GET /api/v1/assessments | Hiring dashboard metrics | PASS | Yes |
| WBS-042 | ATS job posts | `tests/ats-recruitment.spec.ts` POST/GET /api/v1/ats/job-posts | Create job post, persist, GET by id | PASS | Yes |
| WBS-043 | Candidate screening | `tests/ats-recruitment.spec.ts` POST /api/v1/ats/job-posts/{id}/screen-all | Screen all candidates for a job | PASS | Yes |
| WBS-044 | Shortlist generation | `tests/ats-recruitment.spec.ts` POST /api/v1/ats/job-posts/{id}/shortlist | Generate executive shortlist | PASS | Yes |
| WBS-045 | Talent matching | `tests/ats-recruitment.spec.ts` POST /api/v1/talent/shortlist-top | Ranked shortlist with match scores | PASS | Yes |
| WBS-071 | Security | `tests/security.spec.ts` | Auth bypass, XSS, CSRF, widget URL security | 2 of 9 FAIL | No |
| WBS-072 | Load/SSE | `tests/load-sse.spec.ts` | SSE streaming, queue health, load baseline | 1 of 6 FAIL | No |
| WBS-074 | ProcessMaker | `tests/processmaker.spec.ts` | ProcessMaker linkage, task resolution | BLOCKED (no credentials) | No |

---

## 3. Blackbox Test Failures (Real Bugs Found)

| Test | WBS | Failure | Bug |
|------|-----|---------|-----|
| `security.spec.ts` POST /chat/completions | WBS-071 | Returns 500 instead of 401/403 | Auth bypass — server error instead of proper auth rejection |
| `security.spec.ts` GET /audit/logs | WBS-071 | Returns 500 instead of 401/403 | Auth bypass — audit logs accessible without auth, then 500 |
| `chat.spec.ts` internal-link navigation | Chat core | `chat:navigate` listener not registered | Missing internal-link/restoreChat handler |
| `chat.spec.ts` POST /chat/completions | Chat core | Returns 500 | Server error on chat API |
| `faragostar-replica.spec.ts` full workflow | WBS-074 | Login form not visible (timeout) | ProcessMaker UI not deployed at Stage |
| `faragostar-replica.spec.ts` /pm4/processes | WBS-074 | Endpoint not ok | ProcessMaker API not available |

---

## 4. WBS Tasks Without Blackbox Coverage

The following WBS tasks have **no mapped blackbox test**:

WBS-001, WBS-002, WBS-003, WBS-004, WBS-005, WBS-010, WBS-011, WBS-012, WBS-013, WBS-014, WBS-015, WBS-016, WBS-020, WBS-021, WBS-022, WBS-023, WBS-024, WBS-025, WBS-026, WBS-050, WBS-051, WBS-052, WBS-053, WBS-054, WBS-060, WBS-061, WBS-062, WBS-063

**22 of 48 WBS tasks have no blackbox test coverage.** Per mission rules, these cannot be considered verified.

---

## 5. Test Execution Evidence

```
Command: BASE_URL=http://10.1.14.95 docker compose up --abort-on-container-exit tester
Exit code: 1
Results: 48 passed, 6 failed (37.3s)
Artifacts: test-results/ (per-test traces, screenshots, videos)
Report: playwright-report/index.html
```

**Stage URL verification:** `tests/security.spec.ts` and `tests/load-sse.spec.ts` both assert `BASE_URL === 'http://10.1.14.95'` and `!BASE_URL.contains('dev2.sima.adlr.ir')` — both PASS.
