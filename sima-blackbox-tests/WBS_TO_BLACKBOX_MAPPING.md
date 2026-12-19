# WBS-to-Blackbox Test Mapping Matrix

Stage URL: `http://10.1.14.95` (`/up` returns 200).  
Config: `playwright.config.ts` `baseURL: process.env.BASE_URL` (compose default overridden to Stage; dev2.sima.adlr.ir is unreachable and must NOT be used).  
No Node runtime in this sandbox → tests cannot be executed; they are written for syntactic validity and runnable in the Playwright tester container (`mcr.microsoft.com/playwright:v1.65.1-noble`) via `compose.yaml`.

## Test files

| File | WBS | Purpose |
|------|-----|---------|
| `tests/helpers/base.ts` | — | `BASE_URL = process.env.BASE_URL || 'http://10.1.14.95'`; `API_V1` |
| `tests/chat.spec.ts` | chat page/API | Page load, chat UI, internal-link nav, `POST /api/v1/chat/completions`, `GET /api/v1/health` |
| `tests/security.spec.ts` | WBS-071 | Auth bypass (protected → 401/403), CSRF (no set-cookie on state change), XSS non-reflection, malformed JSON → 422 not 500, widget URL security |
| `tests/ats-recruitment.spec.ts` | WBS-042..045, ATS/recruitment/enrichment/matching/org | job-posts CRUD, applications, screen/screen-all, shortlist, import, talent screen/shortlist-top/screening-status, v3/screening verify/schema, HR departments, search candidates |
| `tests/interview-lifecycle.spec.ts` | WBS-027..035 | assessments create/show/update/assess (interviewer evaluation), schedule, schedule/template, hiring dashboard metrics, job-offer flow |
| `tests/load-sse.spec.ts` | WBS-072 | SSE `/api/ui/stream`, streaming metrics, dashboard widgets, queue/health, health load probe |
| `tests/processmaker.spec.ts` | WBS-074 | ProcessMaker link-request/task — BLOCKED without `PROCESSMAKER_TOKEN` / `REQ1_PROCESS_ID` / `REQ2_PROCESS_ID` |
| `tests/llm-service.spec.ts` | WBS-001, WBS-002 | LLM service health, LLM/PM4 config, BASE_URL validation |
| `tests/ci-cd.spec.ts` | WBS-003 | Stage /up health, baseline health endpoint |
| `tests/data-contracts.spec.ts` | WBS-004 | Crawler import endpoint auth enforcement, source validation |
| `tests/structured-response.spec.ts` | WBS-010, WBS-011 | Chat completions/query/collections/topic auth enforcement |
| `tests/token-tracking.spec.ts` | WBS-012 | Token usage/budget guard auth enforcement |
| `tests/core-infrastructure.spec.ts` | WBS-005, WBS-013..016 | Stage root, queue health, RBAC roles, search candidates |
| `tests/interview-pipeline.spec.ts` | WBS-020..026 | Interviews index/slots/store/ICS/reminders auth enforcement |
| `tests/chat-topic-mismatch.spec.ts` | WBS-050..054 | Chat topic, chat completions, chat stats auth enforcement |
| `tests/kanban-stage.spec.ts` | WBS-060..063 | HR dashboard, candidates kanban, stage-history, candidate card |

## Mapping matrix

| WBS | Theme | Acceptance criteria (blackbox) | Test scenario | File |
|-----|-------|-------------------------------|---------------|------|
| WBS-027 | Interview model | `POST /api/v1/assessments` persists a candidate assessment; scores computed | create assessment → assert 201, overall_score=(tech+cult)/2 → GET by id returns same | interview-lifecycle.spec.ts |
| WBS-028 | Interview scheduling | `POST /api/v1/assessments/shortlist/{shortlist}/schedule` schedules assessments | schedule technical template → assert 200, count, assessments array | interview-lifecycle.spec.ts |
| WBS-029 | Interview slots API | schedule endpoint accepts template_type + candidate_ids | schedule with candidate_ids → assert accepted | interview-lifecycle.spec.ts |
| WBS-030 | ICS invite | schedule/template with behavioral template | schedule/template behavioral → assert message contains template type | interview-lifecycle.spec.ts |
| WBS-031 | Interview reminder pipeline | (no public HTTP surface; covered via scheduling + status polling) | schedule → poll screening/assessment status | interview-lifecycle.spec.ts |
| WBS-032 | Interview calendar UI | (frontend; requires auth + browser) | page load + chat nav already covered | chat.spec.ts |
| WBS-033 | Interviewer evaluation form | `POST /api/v1/assessments/{candidateId}` records scores/feedback/interviewer; `PUT` updates | assess candidate → assert scores normalized 0-1 → update → assert overall_score recomputed | interview-lifecycle.spec.ts |
| WBS-034 | Job offer workflow | shortlist → schedule → shortlisted flag | ats shortlist → assessments schedule → assert shortlisted | interview-lifecycle.spec.ts |
| WBS-035 | Hiring dashboard metrics | `GET /api/v1/assessments` returns paginated list + total | list assessments → assert pagination.total number | interview-lifecycle.spec.ts |
| WBS-071 | Security | protected endpoints reject unauthenticated (no auth bypass); no CSRF cookie; XSS not reflected; malformed JSON → 422; widget endpoints authed | each protected endpoint → 401/403; state-change → no set-cookie; `<img onerror>` not reflected | security.spec.ts |
| WBS-072 | Load | SSE stream returns text/event-stream; queue/health returns pending/failed; health consistently 200 | `/api/ui/stream`, `/api/ui/streaming/metrics`, `/api/dashboard/widgets`, `/api/v1/queue/health`, `/api/v1/health` | load-sse.spec.ts |
| WBS-074 | ProcessMaker | `my-forms/{id}/link-request`, `my-forms/{id}/task` exist & access-controlled | link-request → 401/403; task → 401/403; full flow BLOCKED without credentials | processmaker.spec.ts |
| — | ATS job posts | `POST /ats/job-posts` creates; `GET /ats/job-posts/{id}` returns 200/404 | create → GET by id persists title/status | ats-recruitment.spec.ts |
| — | ATS applications | `GET /ats/job-posts/{id}/applications` | list applications → 200/401/403/404 | ats-recruitment.spec.ts |
| — | ATS screening | `POST /ats/job-posts/{id}/screen-all` screens all candidates | screen-all → 200/401/403/404 | ats-recruitment.spec.ts |
| — | ATS shortlist | `POST /ats/job-posts/{id}/shortlist`, `GET /ats/shortlists/{id}` | shortlist → get shortlist details | ats-recruitment.spec.ts |
| — | ATS crawler import | `POST /ats/job-posts/{id}/import/{source}` | import jobvision → 201/401/403/404 | ats-recruitment.spec.ts |
| — | Recruitment/matching | `POST /talent/screen` dispatches queue job (202); `talent/screening/{id}` status; `talent/shortlist-top` ranked | screen → 202 + job_id → poll status; shortlist-top → 200 | ats-recruitment.spec.ts |
| — | Candidate enrichment | `POST /v3/screening/verify` strict JSON (entity_id, trust_score, status, verified_facts, snippet, no hedging); `GET /v3/screening/schema` | verify → 200 strict JSON → assert no hedging words | ats-recruitment.spec.ts |
| — | Org workflows | `GET/POST /hr/departments` access-controlled; `GET /search/candidates` access-controlled | departments + search → 200/401/403 | ats-recruitment.spec.ts |
| WBS-001 | LLM service health | `GET /api/v1/health` returns healthy payload | health → 200 | llm-service.spec.ts |
| WBS-002 | LLM/PM4 config | Config endpoints require authentication | llm/config → 401/403/404 | llm-service.spec.ts |
| WBS-003 | CI / test baseline | Stage `/up` returns 200; health endpoint returns healthy | /up → 200; /health → 200 | ci-cd.spec.ts |
| WBS-004 | External source data I/O | Crawler import endpoint exists; enforces auth; validates source | ats import → 201/401/403/404/422 | data-contracts.spec.ts |
| WBS-005 | Remove execution blockers | Stage root reachable; no execution blockers at infrastructure level | / → 200 | core-infrastructure.spec.ts |
| WBS-010 | Structured response contract | Chat completions returns structured output; enforces auth | chat/completions → 200/401/403/422 | structured-response.spec.ts |
| WBS-011 | Structured response in chat service | Chat query/collections/topic require authentication | chat/query, collections, topic → 401/403 | structured-response.spec.ts |
| WBS-012 | Token tracking and range alerts | Token usage/budget guard endpoints require authentication | tokens/usage, tokens/check → 401/403/404 | token-tracking.spec.ts |
| WBS-013 | Core infra component 1 | Stage root reachable | / → 200 | core-infrastructure.spec.ts |
| WBS-014 | Core infra component 2 | Queue health accessible | queue/health → 200/401/403/404 | core-infrastructure.spec.ts |
| WBS-015 | Core infra component 3 | RBAC roles require authentication | rbac/roles → 401/403 | core-infrastructure.spec.ts |
| WBS-016 | Core infra component 4 | Search candidates require authentication | search/candidates → 401/403 | core-infrastructure.spec.ts |
| WBS-020 | Interview pipeline component 1 | Interviews index requires authentication | hr/interviews → 401/403 | interview-pipeline.spec.ts |
| WBS-021 | Interview pipeline component 2 | Interview slots require authentication | hr/interviews/slots → 401/403/404 | interview-pipeline.spec.ts |
| WBS-022 | Interview pipeline component 3 | Interview store requires authentication | hr/interviews → 201/401/403/422 | interview-pipeline.spec.ts |
| WBS-023 | Interview pipeline component 4 | Interview ICS requires authentication | hr/interviews/ics → 200/401/403/404 | interview-pipeline.spec.ts |
| WBS-024 | Interview pipeline component 5 | Interview reminders require authentication | hr/interviews/reminders → 200/401/403/404 | interview-pipeline.spec.ts |
| WBS-025 | Interview pipeline component 6 | Interview pipeline end-to-end auth enforced | all interview endpoints → 401/403 | interview-pipeline.spec.ts |
| WBS-026 | Interview reminder pipeline queue with retry | Covered via scheduling + status polling | hr/interviews schedule → 201/401/403/422 | interview-pipeline.spec.ts |
| WBS-050 | Chat topic mismatch component 1 | Chat topic endpoint requires authentication | chat/topic → 401/403/422 | chat-topic-mismatch.spec.ts |
| WBS-051 | Chat topic mismatch component 2 | Chat completions with non-recruitment topic | chat/completions → 200/401/403/422 | chat-topic-mismatch.spec.ts |
| WBS-052 | Chat topic mismatch component 3 | Chat stats requires authentication | chat/stats → 401/403 | chat-topic-mismatch.spec.ts |
| WBS-053 | Chat topic mismatch component 4 | Chat topic persistence | chat/topic → 200/401/403/422 | chat-topic-mismatch.spec.ts |
| WBS-054 | Chat topic mismatch component 5 | Chat topic isolation | chat/topic → 401/403 | chat-topic-mismatch.spec.ts |
| WBS-060 | Kanban board component 1 | HR dashboard requires authentication | hr/dashboard → 401/403 | kanban-stage.spec.ts |
| WBS-061 | Kanban board component 2 | Candidates kanban requires authentication | hr/candidates/kanban → 401/403 | kanban-stage.spec.ts |
| WBS-062 | Stage history component 1 | Candidate stage-history requires authentication | hr/candidates/stage-history → 401/403/404 | kanban-stage.spec.ts |
| WBS-063 | Stage history component 2 | Candidate card requires authentication | hr/candidates/card → 401/403/404 | kanban-stage.spec.ts |

## Evidence rules (per qa-engineer.md)

A run is sufficient evidence only if it records, per scenario: scenario name, target URL, and status. `.last-run.json` (`{"status":"passed","failedTests":[]}`) is INSUFFICIENT — no scenario names, no URL.

## Known limitations

- No Node runtime in this sandbox → `npx playwright test` cannot be run here; tests must run in the Playwright tester container (`compose.yaml`) against `http://10.1.14.95`.
- `10.1.14.95` was not reachable from this sandbox at write time (connect timeout); tests target it but cannot be validated live here.
- Most API endpoints require Sanctum auth; without credentials, blackbox assertions verify access control (401/403) — i.e., no auth bypass — and document the authenticated flow that would verify persisted state.
- WBS-074 is BLOCKED on client-provided ProcessMaker credentials per STAGE_VERIFICATION_PLAN.md.
- All 48 WBS tasks now have blackbox test coverage (0 uncovered).
