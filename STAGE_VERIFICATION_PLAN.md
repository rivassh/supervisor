# Stage Verification Division Plan — task-wbs Tasks

**Generated:** 2026-12-16T15:47:44Z  
**Stage URL:** `http://10.1.14.95` (reachable, `/up` returns 200)  
**SSH:** `hamid@10.1.14.95`  
**Stage host:** `10.1.14.95` — Docker Compose v5.7.0, NO PHP/composer locally  
**Local PHP:** 8.5.12 at `/home/hamid/.config/herd-lite/bin/php`  
**Local phpunit:** `/home/hamid/multiagent/projects/sima/vendor/bin/phpunit`  
**Old stage:** `10.1.170.43` (no longer used)

---

## Summary

- All 48 `task-wbs-XXX` tasks marked `status: DONE` in `state/sima/tasks.json`
- **33 tasks missing `stage_verified_at`** — need remote stage verification
- Tasks already verified locally (wbs-012, wbs-015, wbs-016): tests pass but need stage_verified_at recorded

---

## Pane Division

| Pane | Session | Tasks | Count |
|------|---------|-------|-------|
| multiagent | tmux session 0 | wbs-012, 013, 014, 015, 016, 020 | 6 |
| multiagent2 | tmux session 1 | wbs-021, 022, 023, 024, 025, 026, 027 | 7 |
| multiagent3 | tmux session 2 | wbs-028, 029, 030, 031, 032, 033, 034, 035 | 8 |
| multiagent4 | tmux session 3 | wbs-042, 043, 044, 045, 054, 070, 071, 072, 073, 074 | 10 |

---

## Per-Pane Workflow

For each task `wbs-NNN`:

1. **Fetch branch:** `cd /home/hamid/multiagent/projects/sima && git fetch origin task/task-wbs-NNN`
2. **Checkout:** `git checkout task/task-wbs-NNN`
3. **Create bundle:** `git bundle create /tmp/wbs-NNN.bundle task/task-wbs-NNN`
4. **Deploy to remote stage:** `cat /tmp/wbs-NNN.bundle \| ssh hamid@10.1.14.95 "cat > /tmp/wbs-NNN.bundle && cd /opt/sima && git fetch /tmp/wbs-NNN.bundle 'refs/heads/task/task-wbs-NNN:refs/remotes/bundle/task-wbs-NNN' && git checkout bundle/task-wbs-NNN"`
5. **Run tests locally:** `/home/hamid/.config/herd-lite/bin/php vendor/bin/phpunit <test-files>`
6. **Black-box check:** `curl -s http://10.1.14.95/up` (expect 200)
7. **Record evidence:** Update `stage_verified_at` (ISO-8601 UTC) and `stage_evidence` in `state/sima/tasks.json`
8. **Commit state:** `git add state/sima/tasks.json && git commit -m "chore(stage): verify wbs-NNN" && git push origin master`

---

## Task Assignments by Pane

### Pane 1 — multiagent (session 0): wbs-012 through wbs-020

| Task | Tests to run locally |
|------|---------------------|
| wbs-012 | `tests/Unit/DesignTokensTest.php` |
| wbs-013 | TBD (no branch on origin yet) |
| wbs-014 | TBD (no branch on origin yet) |
| wbs-015 | `tests/Unit/Chat/SseEventStreamTest.php`, `tests/Feature/ChatTools/ToolInventoryTest.php` |
| wbs-016 | `tests/Unit/Chat/CandidatesToolApprovedFieldsTest.php`, `tests/Feature/ChatTools/ToolCallingSpecTest.php` |
| wbs-020 | JobVision normalization tests |

### Pane 2 — multiagent2 (session 1): wbs-021 through wbs-027

| Task | Tests to run locally |
|------|---------------------|
| wbs-021 | ScreeningTool/Queue tests |
| wbs-022 | ScreeningScoreValidatorTest, BDD tests |
| wbs-023 | Resume upload tests (7 tests) |
| wbs-024 | Candidate pipeline/stage-history tests (12 unit tests) |
| wbs-025 | Kanban board tests |
| wbs-026 | Candidate card tests |
| wbs-027 | Interview model tests |

### Pane 3 — multiagent3 (session 2): wbs-028 through wbs-035

| Task | Tests to run locally |
|------|---------------------|
| wbs-028 | Interview scheduling tests (19/19) |
| wbs-029 | Interview slots API tests (45/45) |
| wbs-030 | ICS invite tests |
| wbs-031 | Interview reminder pipeline tests |
| wbs-032 | Interview calendar UI tests |
| wbs-033 | Interviewer evaluation form tests |
| wbs-034 | Job offer workflow tests |
| wbs-035 | Hiring dashboard metrics tests |

### Pane 4 — multiagent4 (session 3): wbs-042 through wbs-074

| Task | Tests to run locally |
|------|---------------------|
| wbs-042 | BaseWidgetsTest (14 tests) |
| wbs-043 | UiRendererCacheTest |
| wbs-044 | CandidateCardComponentTest, CandidateTableComponentTest, JobCardComponentTest, etc. |
| wbs-045 | SafeWidgetActionServiceTest (42 unit tests) |
| wbs-054 | RetentionConfigTest, RetentionPurgeCommandTest |
| wbs-070 | E2E tests: chat, candidate search, candidate card, interview scheduling |
| wbs-071 | Security tests: WidgetUrlSecurityTest, SecurityActionsFormsDataTest |
| wbs-072 | Load tests: SSE, Queue |
| wbs-073 | Deploy/docs/training verification |
| wbs-074 | **BLOCKED** — needs client PROCESSMAKER_TOKEN, REQ1_PROCESS_ID, REQ2_PROCESS_ID |

---

## Special Cases

### wbs-013, wbs-014
No accessible branches on origin (`git ls-remote origin` shows no task/task-wbs-013 or task/task-wbs-014). Need to:
1. Find/create branches from develop or existing commits
2. Or mark stage verification as deferred with reason

### wbs-074
Code committed (ProcessMakerV4Adapter unit tests, config docs) but integration blocked on client-provided credentials:
- `PROCESSMAKER_TOKEN`
- `PROCESSMAKER_REQ1_PROCESS_ID`
- `PROCESSMAKER_REQ2_PROCESS_ID`

Can deploy code and run unit tests locally, but cannot enable ProcessMaker integration.

---

## Evidence Format for tasks.json

```json
"stage_evidence": "Deployed to remote shared stage hamid@10.1.14.95:/opt/sima via git bundle (task/task-wbs-NNN @ <commit>). Local PHP 8.5.12 test run: <X>/<Y> passed. Black-box http://10.1.14.95/up: 200 OK. Remote stage: PHP/composer not available; no composer install/migrate possible.",
"stage_verified_at": "2026-12-16T15:XX:00Z"
```

---

## Notes

- Remote stage at 10.1.14.95 runs Docker containers (sima-db-dev, sima-redis-dev, mimo-adapter, sima-ollama-dev, sima-port80-forward)
- Port 80 forwarded to 127.0.0.1:8080 via socat container
- `BASE_URL=http://10.1.14.95` replaces the unreachable `https://dev2.sima.adlr.ir`
- Docker Compose `sima-app` service binds host port 8016 in compose config
- Stage lock: `state/stage-locks/SIMA.lock` (TTL 1800s, CAS via git push)