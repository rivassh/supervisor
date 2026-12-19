# SIMA Backend Audit Report

**Auditor:** Kilo (SIMA Backend Engineer)  
**Date:** 2026-12-18  
**Repo:** `/home/hamid/sima/` (Laravel PHP, PHP 8.5.12 via `/home/hamid/.config/herd-lite/bin/php`)  
**Stage URL (plan):** `http://10.1.14.95` (PM4 on `:83`)  
**Multiagent WBS state:** `/home/hamid/multiagent/state/sima/tasks.json`

---

## 1. EXECUTIVE SUMMARY

SIMA's backend is a Laravel 13 application with a modular structure (`app/Modules/{ATS,HR,Assessment,Chat,MobileAuth}`). The ATS, recruitment workflows (interview lifecycle WBS-027..035), and ProcessMaker integration are largely implemented in code/routes, but **ProcessMaker integration is effectively blocked in the current environment** (feature flag off, no token configured, no health-check command, stage unreachable from this host). Several WBS-027..035 tasks are deferred with no origin branches.

**Top blockers/gaps:**
- ProcessMaker disabled by default (`PROCESSMAKER_ENABLED` not set → `false`); `PROCESSMAKER_TOKEN` not configured in `sima/.env` → adapter returns "token not configured".
- No `processmaker:health-check` artisan command; Kernel schedules no PM4 health check.
- Stage `http://10.1.14.95` and `:83` unreachable from this host (connect timeout) — live PM4 verification impossible here.
- `JOBVISION_ACCESS_TOKEN` (JWT secret) committed in `sima/.env`.
- WBS-027/028/029/030/032/033/034/035 all deferred (no origin branches); only WBS-031 completed.

---

## 2. COMMANDS EXECUTED & EXIT CODES

| # | Command | Exit Code | Result |
|---|---------|-----------|--------|
| 1 | `ls -la /home/hamid/sima/` | 0 | Repo root listed |
| 2 | `cat routes/ui/api.php` | 0 | Full v1/v2 API route table read |
| 3 | `cat config/processmaker.php` | 0 | PM4 config read |
| 4 | `cat .env` | 0 | Env read (PM4 vars absent) |
| 5 | `/home/hamid/.config/herd-lite/bin/php -v` | 0 | PHP 8.5.12 |
| 6 | `php artisan list \| grep -i processmaker` | 1 | **No processmaker commands registered** |
| 7 | `curl --max-time 8 http://10.1.14.95/up` | 28 | **Timeout — stage unreachable** |
| 8 | `curl --max-time 8 http://10.1.14.95:83/api/1.0/requests` | 28 | **Timeout — PM4 :83 unreachable** |
| 9 | `grep -i task-wbs-02[7-9]\|task-wbs-03[0-5] tasks.json` | 0 | WBS-027..035 statuses extracted |

---

## 3. ATS (APPLICANT TRACKING SYSTEM)

### Location
- Module: `app/Modules/ATS/`
- Controller: `app/Modules/ATS/Controllers/ATSController.php:33`
- Models: `JobPost.php`, `Application.php`, `Shortlist.php`, `ShortlistItem.php`
- Services: `ScreeningOrchestrator.php`, `ShortlistGenerator.php`, `CrawlerOrchestrator.php`
- Migration: `app/Modules/ATS/database/migrations/2024_01_01_000001_create_ats_tables.php`

### ATS API Endpoints (all under `/api/v1/ats/`, secured by `ApiAuthMiddleware`)

| Endpoint | Method | Controller@Method | Status |
|---|---|---|---|
| `/ats/job-posts` | POST | `ATSController@createJobPost` | Implemented + validation |
| `/ats/job-posts/{id}` | GET | `ATSController@getJobPost` | Implemented (404 if missing) |
| `/ats/job-posts/{id}/applications` | GET | `ATSController@listApplications` | Implemented |
| `/ats/job-posts/{id}/screen/{applicationId}` | POST | `ATSController@screenApplication` | Implemented (LLM-free via orchestrator) |
| `/ats/job-posts/{id}/screen-all` | POST | `ATSController@screenAllCandidates` | Implemented |
| `/ats/job-posts/{id}/shortlist` | POST | `ATSController@generateShortlist` | Implemented (limit 1-20) |
| `/ats/shortlists/{id}` | GET | `ATSController@getShortlist` | Implemented |
| `/ats/job-posts/{id}/import/{source}` | POST | `ATSController@createFromCrawler` | Implemented (jobvision/linkedin/jobinja) |

### ATS Findings
- Job posting, candidate application tracking, screening, and shortlist generation all implemented.
- **No public candidate "apply" endpoint** — applications enter via crawler import (`/ats/job-posts/{id}/import/{source}`) or internally; no standalone application submission route found.
- Screening is deterministic/LLM-free (`ScreeningOrchestrator`), uses `requirements_matrix` from job post or extracts from description.
- All endpoints return standardized `{success, ...}` JSON with 422/404 handling.
- Secured by `ApiAuthMiddleware` (web+sanctum guards) → 401 for unauthenticated.

---

## 4. APIs (ROUTES, AUTH, RATE LIMITING, VALIDATION, ERROR HANDLING)

### Route Files
- `routes/ui/api.php` — main API (v1 + v2), 349 lines. Also `routes/web.php`, `routes/console.php`, `app/Modules/HR/routes/api.php` (+ `web.php`).

### API Versioning
- `ApiVersionMiddleware` applied to all API routes; `X-API-Version` header on responses. v1 and v2 groups defined.

### Authentication / Authorization
- `config/auth.php`: `web` (session) and `sanctum` (token) guards, `users` eloquent provider.
- `ApiAuthMiddleware` (`app/Http/Middleware/ApiAuthMiddleware.php`): accepts `web` OR `sanctum` authenticated user, else 401 JSON. **Has a dev kanban auth bypass** (`hr.kanban_auth_bypass`) for `api/v1/hr/jobs`, `api/v1/hr/candidates`, `api/v1/hr/form-assignments` — gated behind config flag (default false).
- Some routes additionally use `auth:sanctum` directly and `role:admin,hiring_manager,hr` / `role:admin` middleware (`RBACMiddleware`, `RoleMiddleware`).

### Rate Limiting
- `RateLimitMiddleware` (`app/Http/Middleware/RateLimitMiddleware.php`): per-minute (60) + per-hour limits, keyed by user ID or IP, returns 429 `rate_limit_exceeded`.
- Route-level throttle named limiters: `throttle:chat_conversations`, `throttle:chat_completions`, `throttle:chat_query`.
- Password throttle: 60 min (`config/auth.php`).

### Input Validation
- `ATSController` uses Laravel `Validator` inline (title required, etc.), returns 422 with `messages`.
- `FormAssignmentService` validates `processmaker_process_id` required when type is processmaker.
- No widespread FormRequest usage; validation is inline/controller-based.

### Error Handling
- `app/Exceptions/Handler.php`: minimal — default Laravel handler, empty `$dontReport`, no custom reporting/rendering callbacks. ProcessMaker failures are swallowed/normalized by the adapter (never bubble as exceptions) — SIMA local writes remain authoritative.

### Public (unauthenticated) endpoints
- `GET /api/v1/health`, `GET /api/v1/queue/health`, `POST /api/v1/mobile-auth/send-otp`, `POST /api/v1/mobile-auth/verify-otp`, `POST /api/v1/chat/conversations` (throttled), `GET /api/v1/app/version`.

---

## 5. RECRUITMENT WORKFLOWS (CANDIDATE LIFECYCLE & WBS-027..035)

### Lifecycle implemented in code
Job post → Application (crawler import) → Screening → Shortlist → Interview → Interviewer Evaluation → Job Offer → Accept/Reject → (Requisition fulfillment/hire).

### Interview scheduling (task-wbs-028, task-wbs-029) — `InterviewController`
Endpoints under `/api/v1/hr/interviews/`: index, slots/{interviewerId}, store, show, update, destroy, forCandidate/{candidateId}, ics, reminders/{offsetMinutes}. Models: `Interview`, `InterviewerAvailability`, `InterviewReminder`, `InterviewParticipant`.

### Interviewer evaluation form (task-wbs-033) — `InterviewEvaluationController`
`/api/v1/hr/interviews/{interviewId}/evaluations` (store/show), `has-evaluated`.

### Job offer workflow (task-wbs-034) — `JobOfferController`
`/api/v1/hr/job-offers`: index, store, show, update, accept, reject, forCandidate/{candidateId}. Model: `JobOffer`.

### Candidate card / kanban / stage history — `CandidateController`
`/api/v1/hr/candidates/{id}/card`, `kanban`, `stage-history`, `dashboard`, `search`/`filters`.

### Requisition / hire — `RequisitionController`
`/api/v1/hr/requisitions`: index/show/store/update/destroy, submit/approve/reject/fulfill, pendingApprovals, headcount forecast, budget.

### WBS-027..035 task statuses (from `multiagent/state/sima/tasks.json`)
| Task | Status | Evidence |
|---|---|---|
| task-wbs-027 | Deferred | No origin branch `task/task-wbs-027` |
| task-wbs-028 | Deferred | No origin branch |
| task-wbs-029 | Deferred | No origin branch |
| task-wbs-030 | Deferred | No origin branch |
| task-wbs-031 | Completed | Interview reminder pipeline; deployed to stage `998e9a7`; tests pass |
| task-wbs-032 | Deferred | No origin branch |
| task-wbs-033 | Deferred | No origin branch |
| task-wbs-034 | Deferred | No origin branch |
| task-wbs-035 | Deferred | No origin branch |

**Note:** Despite deferred WBS tasks, the interview/offer/evaluation endpoints above **do exist in routes** — code ahead of WBS task tracking. WBS-031 (reminders) is scheduled in `Kernel.php` (`hr:send-interview-reminders` every 5 min) but I did not see that command registered in `app/Console/Commands/` (only `hr:send-assignment-emails`). Worth verifying command registration.

---

## 6. PROCESSMAKER INTEGRATION

### Status: IMPLEMENTED but BLOCKED (not live)

### Components
- Config: `config/processmaker.php`
  - `base_url` default `http://10.1.14.95:83` (from `PROCESSMAKER_BASE_URL`)
  - `token` from `PROCESSMAKER_TOKEN` **(not set in sima/.env)**
  - `enabled` from `PROCESSMAKER_ENABLED` **(not set → defaults to `false`)**
  - `process_ids`: req1 (HRIS request), req2 (personnel file); `start_event_node_id` from env
  - `user_map`: `PROCESSMAKER_USER_MAP` JSON (default `[]`)
  - `web_entry_url`: `{base_url}/requests/{requestId}`
- Adapter: `app/Services/Integration/ProcessMakerV4Adapter.php:29` implements `WorkflowAdapterInterface`
  - Methods: `startProcess`, `getProcessStatus`, `getActiveTasks`, `getTask`, `updateVariables`, `completeTask`, `getRequestFiles`, `syncState`
  - All return normalized `['success', ...]` arrays; failures logged and returned (never throw); **skips entirely if token empty** (`app/Services/Integration/ProcessMakerV4Adapter.php:262`)
- Registration: bound in `app/Providers/AppServiceProvider.php:37` and `app/Modules/HR/Providers/HRServiceProvider.php:81`
- PM4-first endpoints: `POST /api/v1/hr/processes/{processId}/start`, `GET /api/v1/hr/processes` (`FormAssignmentController`); `linkRequest`/`task` on `MyFormsController`
- Bundled PM4 source: `sima/processmaker/` (full PM4 codebase); `sima/processmaker/.env` sets `PROCESSMAKER_REQ1_PROCESS_ID=1`, `REQ2=2`, `start_req1`/`start_req2`

### Tests covering PM4
- `tests/units/WorkflowAdapterTest.php` — adapter implements interface + method existence
- `tests/Feature/HR/ProcessFlowTest.php` — inbox/process-list with mocked `WorkflowAdapterInterface`
- `tests/Feature/HR/MyRequestsTest.php`

### Gaps / Blockers
1. **`PROCESSMAKER_ENABLED` not set** → `config('processmaker.enabled')` is `false`; controllers return `"ProcessMaker integration is disabled."` (e.g. `FargostarCaseController`, `FormAssignmentController:327`).
2. **`PROCESSMAKER_TOKEN` not set** → adapter returns `"ProcessMaker token is not configured."` for every call.
3. **No `processmaker:health-check` artisan command** (`artisan list` grep exit 1). Not scheduled in `Kernel.php`.
4. **Stage unreachable** from this host (`http://10.1.14.95` and `:83` both connect-timeout) — cannot verify live PM4 connectivity, credentials, or process IDs (1, 2).
5. `processmaker:health-check` command referenced in deliverables does not exist in codebase.

---

## 7. SPECIFIC CODE FILES WITH ISSUES

| File | Issue |
|---|---|
| `app/Services/Integration/ProcessMakerV4Adapter.php:262` | Returns early "token not configured" when token empty — no fallback, silent skip. |
| `config/processmaker.php` | `enabled`/`token` rely on env vars that are unset in `sima/.env`. |
| `sima/.env` | Contains committed `JOBVISION_ACCESS_TOKEN` JWT secret; missing `PROCESSMAKER_*` vars. |
| `app/Exceptions/Handler.php` | Minimal handler; no custom error reporting/normalization for API exceptions. |
| `app/Http/Middleware/ApiAuthMiddleware.php:51-71` | Kanban auth bypass (jobs/candidates/form-assignments) — security-sensitive bypass, ensure `hr.kanban_auth_bypass` stays false in prod. |
| `app/Console/Kernel.php` | References `hr:send-interview-reminders` (WBS-031) but that command is not in `app/Console/Commands/` — possible unregistered scheduler command. |

---

## 8. TEST STRUCTURE
- `tests/Feature/HR/` — CandidateKanban, CandidateStageHistory, FormAssignment, MyRequests, ProcessFlow, PersonnelFile, SendAssignmentEmails
- `tests/Feature/BDD/` — BDD scenarios (HealthCheck, Assessment, Screening, Crawler, etc.)
- `tests/Unit/` — Auth hardening, rate limiting, session guard, API key validation, assessment scheduling
- `tests/units/WorkflowAdapterTest.php` — ProcessMaker adapter contract test
- No dedicated `processmaker:health-check` test; no live PM4 integration tests (stage unreachable).

---

## 9. RECOMMENDATIONS

1. Configure `PROCESSMAKER_ENABLED=true` and `PROCESSMAKER_TOKEN` in `sima/.env` (or staging env) to unblock PM4 integration.
2. Add a `processmaker:health-check` artisan command hitting `GET /api/1.0/requests` (or `/up`) and schedule it in `Kernel.php`; verify `hr:send-interview-reminders` command is registered.
3. Confirm stage `http://10.1.14.95` reachability from deployment host; verify PM4 process IDs 1/2 and start event nodes exist.
4. Remove/commit-protected `JOBVISION_ACCESS_TOKEN` from `.env`; use encrypted secret store.
5. Create origin branches for deferred WBS-027/028/029/030/032/033/034/035 so stage verification can proceed.
6. Add public candidate "apply" endpoint if direct candidate self-application is required (currently only crawler import).

---

## 10. ENDPOINT INVENTORY SUMMARY

**ATS (`/api/v1/ats/`)**: 8 endpoints — all implemented, all auth-secured.
**HR Recruitment (`/api/v1/hr/`)**: interviews, job-offers, evaluations, candidates, requisitions, departments, form-assignments, form-submissions, processes (PM4) — implemented.
**Chat/AI (`/api/v1/chat/`)**: completions, query, collections, conversations — implemented.
**RBAC (`/api/v1/rbac/`)**: roles, permissions, users — implemented.
**Mobile Auth (`/api/v1/mobile-auth/`)**: send-otp, verify-otp — public, throttled.
**Health**: `/api/v1/health`, `/api/v1/queue/health` — public.
**ProcessMaker**: `processes`, `processes/{id}/start`, `my-forms/{id}/link-request`, `my-forms/{id}/task` — implemented but disabled (flag off, no token).
