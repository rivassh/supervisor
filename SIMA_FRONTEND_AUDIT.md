# SIMA Frontend / Chat / Workflow Audit

Date: 2026-12-19
Scope: `/home/hamid/sima` (Laravel 13 + Blade/Vue), Stage `http://10.1.14.95`
Blackbox baseline: 48 passed / 6 failed (per task brief)
Runtime note: no Node.js runtime; inspected with PHP 8.5.12, shell tools, and live HTTP (`curl --noproxy '*'`; the sandbox proxy `127.0.0.1:8888` otherwise blackholes requests).

---

## 1. Executive summary

Blocking / high-severity findings:

1. **Broken access control on audit logs (WBS-071).** `GET /api/v1/audit/logs` and `/api/v1/audit/stats` are registered with **no auth middleware** (`routes/ui/api.php:183-188`). Live: both return **HTTP 200** with JSON for unauthenticated requests (and with an invalid session cookie). `AuditController` performs no authorization.
2. **Chat API returns 500 instead of 401/403.** All `/api/v1/chat/*` endpoints and all `/api/v2/chat/*` endpoints return **HTTP 500** ("Server Error") for unauthenticated and invalid-Bearer requests. Non-chat auth routes (`/api/v1/profile`, `/api/v1/my-forms`) correctly return 401. Code-level cause: the **v2 chat routes have no auth middleware at all** (`routes/ui/api.php:334-349`); v1 chat routes are inside `auth:sanctum` but the Stage still returns 500 (stale deploy / route-cache or middleware issue).
3. **Missing `chat:navigate` listener / conversation restore.** `resources/views/chat.blade.php` has no internal-link handler, no `restoreChat`, no `chat:navigate`, and ignores the `$chatId`/`$topics` passed by `routes/web.php:26-28`. `/chat/{id}` does not load a conversation. Live Stage `/chat` HTML contains none of those markers.
4. **Frontend build artifacts absent.** `public/build` does not exist (gitignored). `layouts/app.blade.php:73-81` guards `@vite` on manifest existence, so Blade SPA pages render a shell with **no JS/CSS hydration** until `npm run build`. Local `vendor/` is incomplete (`vendor/composer/autoload_real.php` missing), so `php artisan`/route:list is unusable until `composer install`.
5. **ProcessMaker not deployed.** PM-consuming views call `/api/v1/hr/processes`, `/api/v1/process-list`, `/api/v1/my-requests/{id}`; Stage `/processmaker/` returns **404**. PM-dependent workflows are blocked.

Medium/low:
- CSRF inconsistency: `hr/my-form.blade.php` sends `X-CSRF-TOKEN` (`:202-209`), but `hr/user-edit.blade.php:26` sends an authenticated PUT with no CSRF header. API group does not enable `VerifyCsrfToken` by default, so this is an inconsistent/hard-to-audit posture, not a proven bypass.
- XSS: chat renders through `DOMPurify.sanitize` (`chat.blade.php:704`) — good. `admin/guardrails.blade.php:309,312` uses `{!! !!}` but only on boolean-derived strings (low). CDN `marked`/`DOMPurify` have no SRI (supply-chain hardening).
- `/hr/dashboard` is on the `EnsureOtpAuthenticated` exempt list (`app/Http/Middleware/EnsureOtpAuthenticated.php`), so the SPA shell is reachable pre-OTP (data endpoints still require auth). TODO ACL noted in code.

---

## 2. Frontend audit

### 2.1 Inventory
- Blade views: 26 files under `resources/views/` (chat, chat-history, dashboard, landing, profile, 13 HR views, admin login/guardrails/topics, layouts, partials, components).
- JS/Vue: 25 `.vue` + 14 `.js` under `resources/js/` (widgets, dashboard views, Kanban, composables incl. `useSseStream`, `useUiStream`, `useUiRenderer`; store; router; plugins).
- Compiled/legacy assets: `public/js/mockApi.js`, `public/js/vendor/*`, `public/chat.html` (legacy standalone chat), `public/mock/*` fixtures. **No `public/build/` output.**
- Build config: `vite.config.js` inputs `resources/css/app.css`, `resources/js/main.js`, `resources/js/hr-tour.js`; Vue/JSX/Tailwind plugins; `tailwind.config.js` content covers `resources/js/**` and `resources/**/*.blade.php`; `package.json` build = design-tokens + `vite build`. No `npm` run available in this environment.

### 2.2 Findings
- **F-1 (blocker, build):** `public/build` absent. SPA routes (`/hr/dashboard`, `/hr/kanban`, etc.) load layouts that conditionally `@vite`; without the manifest they ship unstyled/unhydrated. Must run `npm run build` (or equivalent CI build) before deploy. Verified: `ls public/build` → "No such file or directory"; Stage `/hr/dashboard` returns a 200 shell but asset hydration cannot be confirmed.
- **F-2 (gap, chat UI):** `resources/views/chat.blade.php` is a standalone Blade+vanilla-JS page, not the Vue SPA. It has OTP login (`/api/mobile-auth/send-otp`, `/api/mobile-auth/verify-otp`), stores `sima_chat_token` in localStorage, POSTs to `/api/v1/chat/completions`, and calls `/api/v1/chat/collect` + `/chat/collect/status` for JobVision progress. It does **not** use SSE, does **not** switch conversations, and has no internal-link/widget navigation.
- **F-3 (gap, legacy duplicate):** `public/chat.html` is a second standalone chat implementation; risk of divergent behavior between `/chat` (Blade) and `/chat.html`.
- **F-4 (gap, history integration):** `chat-history.blade.php` lists conversations and fetches `/api/v1/chat/conversations` / `/api/v1/chat/conversations/{id}`, but nothing links to it and the chat page ignores its route `{chat}` param.
- **F-5 (low):** CDN marked/DOMPurify without integrity hashes; no CSP header observed on `/chat` (securityHeaders middleware exists but not verified on this route).

### 2.3 Chat UI verification (live)
- `GET /chat` → 200, correct Persian title; includes OTP phone/verify markup and CDN libs.
- Contains **no** `chat:navigate`, `restoreChat`, or `data-internal-link` markers.
- `GET /hr/dashboard` → 200 SPA shell (OTP-exempt).
- `GET /hr/candidates` as non-admin → 302 to `/chat` (route guards to admin only; `routes/web.php` around line 84).

---

## 3. Chat system status

### 3.1 Implementation present
- `app/Modules/Chat/Http/Controllers/ChatController.php` (1127 lines): `completions` (OpenAI-compatible, optional SSE via `StreamGuardMiddleware`, guardrails, cost/circuit breaker, language detection, moderation, FAQ fallback), `query` (RAG), `collectJobVisionData` + status, `stats`, `collections`, `setTopic` (session), `createConversation` (guest-open, throttled), `conversations`/`conversationMessages` (auth).
- Services/adapters: `ChatQueryService`, `IntentParser`, `LLMClassifier`, `TopicRegistry`, `SecurityModerator`, `CostBudgetGuard`, `CircuitBreaker`, `StreamTimeout`, `StructuredOutputValidator`, `ToolSanitizer`, tools (`CandidatesTool`, `ScreenCandidateTool`, `JobAnalysisTool`, etc.), adapters (`MimoAdapterChatProvider`, `OllamaChatProvider`, `FallbackChatProvider`).
- Real-time infra exists but is **not wired to the Blade chat UI**: `SseStreamingController`, `resources/js/composables/useSseStream.js`, `useUiStream.js`. The Blade page uses non-streaming POST + collect-status polling.

### 3.2 Status
- **Working (code):** chat completions/query/collect/stats/collections/topic/conversations endpoints and streaming/guardrail pipeline exist; conversation create is intentionally guest-open; history reads are behind `auth:sanctum`.
- **Broken / unverified at runtime:**
  - `/api/v1/chat/completions`, `/chat/query`, `/chat/stats`, `/chat/collections`, `/chat/topic`, `/chat/conversations` → **500 unauthenticated** (should be 401/403).
  - `/api/v2/chat/completions`, `/chat/query`, `/chat/collections` → **500 unauthenticated**; v2 routes lack auth middleware in code.
  - **chat:navigate / conversation restore missing** (see F-2 / §1.3).
  - Topic selection/persistence not exercised by the Blade UI (route passes `$topics`; view ignores them; no `setTopic` call in `chat.blade.php`).
  - Intent detection (WBS-051, TASK-108/110) has code (`IntentParser`/`LLMClassifier`) but **no blackbox acceptance evidence**.

### 3.3 chat:navigate bug (confirmed)
- `routes/web.php:26-28` passes `chatId` and `topics` to `chat` view.
- `resources/views/chat.blade.php` never references `$chatId`, `$topics`, internal links, or registers a `chat:navigate`/`restoreChat` listener (grep across resources/public chat HTML returns nothing).
- Live Stage `/chat` HTML: no such markers; only CDN marked/purify.
- Consequence: clicking an internal link / deep-linking `/chat/{id}` does not restore the conversation; the blackbox "Internal-link navigation swaps conversation via chat:navigate" test fails its listener check.

---

## 4. User-facing workflows and verification status

| Workflow | Evidence | Status |
|---|---|---|
| Login / OTP auth (`/chat` OTP, admin login) | `chat.blade.php` OTP flow; `admin/login.blade.php`; `EnsureOtpAuthenticated` | Implemented; partial runtime (page renders). No E2E OTP success in blackbox. |
| Candidate application / profile | `hr/candidate-profile.blade.php`, `hr/candidates.blade.php`, candidate API routes/controller | Implemented views/API; **no blackbox E2E**; not verified end-to-end. |
| Job search & matching | `/api/v1/search/*`, candidates/screen tools, `SearchController` | API present; **no dedicated search UI verified**; unverified. |
| Interview scheduling UI | `hr/interview-calendar.blade.php`, `InterviewController` (slots/store/ICS/reminders), commits for WBS-028/029 | Implemented (recent commits); **not blackbox-verified**. |
| HR dashboard | `dashboard.blade` (Vue), `/hr/dashboard` | 200 shell; **build missing → not fully functional**; data load unverified. |
| HR kanban / candidate cards | `hr/kanban.blade.php`, `CandidateProfileController`, candidate card API | Implemented; `/hr/candidates` redirects non-admin to `/chat` (by design); not runtime-verified. |
| My forms / ProcessMaker requests | `hr/my-form.blade.php`, `hr/process-list.blade.php`, `hr/personnel-file.blade.php`, `hr/inbox.blade.php`, `/api/v1/hr/processes`, `/api/v1/process-list` | Views call APIs, but **ProcessMaker not deployed** (`/processmaker/` 404) → **blocked**. |
| Admin guardrails / chat topics | `admin/guardrails.blade.php`, `admin/chat/topics.blade.php`, routes | Implemented; CSRF present; not runtime-verified. |

---

## 5. Security findings (WBS-071)

### 5.1 Broken access control / auth bypass (confirmed live)
| Endpoint | No-auth result | Expected | Evidence |
|---|---|---|---|
| `GET /api/v1/audit/logs` | **200** JSON | 401/403 | `routes/ui/api.php:183-188` (no middleware); `AuditController` no authz |
| `GET /api/v1/audit/stats` | **200** JSON | 401/403 | same group |
| `POST /api/v1/chat/completions` | **500** | 401/403 | v1 in `auth:sanctum` but Stage 500; v2 route has no auth (`routes/ui/api.php:338-340`) |
| `POST /api/v1/chat/query` | **500** | 401/403 | same |
| `GET /api/v1/chat/stats` / `/collections` / `/topic` / `/conversations` | **500** | 401/403 | same |
| `POST /api/v2/chat/completions` / `/query` / `/collections` | **500** | 401/403 | v2 block has no `auth:sanctum` |
| `GET /api/v1/profile`, `/api/v1/my-forms` | **401** | 401 | control: auth works on non-chat routes |

Note: the chat 500 masks whether the controller is reached; v2 code clearly omits `auth:sanctum`, so v2 is genuinely unauthenticated and would process valid requests if the controller did not error. v1 needs redeploy/route-cache fix to honor `auth:sanctum` and return 401.

### 5.2 Other
- **CSRF:** `my-form` sends `X-CSRF-TOKEN`; `user-edit` PUT does not. API group lacks `VerifyCsrfToken` by default → inconsistent. Recommend explicit CSRF/session policy and tests.
- **XSS:** chat output sanitized via DOMPurify (`chat.blade.php:704`); only boolean `{!! !!}` in guardrails (low). Add CSP and SRI for CDN libs.
- **Input handling:** chat content capped (4000/msg, 50 msgs, 8192 max_tokens) and sanitized; tool schema/validation present. Positive.
- **Exempt routes:** `EnsureOtpAuthenticated` exempts `/hr/dashboard`, `/api/v1/chat/conversations`, `/api/v1/hr/users`, `/api/v1/my-requests`, etc. from OTP (data endpoints still separately guarded). Review the list for over-exposure; `/hr/dashboard` has a TODO ACL.

---

## 6. Gap analysis: blackbox tests vs what exists

Existing suite (`/home/hamid/multiagent/sima-blackbox-tests/tests`, 20 tests across 3 specs):
- `chat.spec.ts` (5): root loads; `/chat` loads (phone or chat input); internal-link navigation via `chat:navigate` (or listener-string check); `POST /api/v1/chat/completions` exists (accepts 200/401/422 — **500 would fail**); health endpoint.
- `faragostar-features.spec.ts` (7): 28 ProcessMaker page routes 200; 29 POST JSON endpoints; 30 GET JSON endpoints; image endpoints; SignalR/dynaform JS; GoCase redirect; login redirect.
- `faragostar-replica.spec.ts` (8): login form; login→drafts mock; sidebar sent; inbox; search filter; ribbon new-case; direct route→SPA hash; mock JSON endpoints.

**Covered:** page reachability for ProcessMaker E11010, some JSON endpoint validity, chat page render, chat API existence, health.

**Missing / weak vs what exists:**
- **No negative authz tests:** nothing asserts 401/403 (not 500/200) for `/api/v1/audit/logs`, `/api/v1/audit/stats`, `/api/v1/chat/*`, `/api/v2/chat/*`. The 200-on-audit-logs and 500-on-chat issues would not be caught as authz failures (the chat-existence test fails on 500, but no explicit 401 assertion).
- **No v2 chat endpoint tests** despite unauthenticated v2 routes.
- **No XSS/CSRF/CSP/SRI tests**; no header assertions.
- **No workflow E2E:** candidate application submit, job search/matching UI, interview scheduling/ICS, HR dashboard data, OTP login success, file uploads (`my-forms` documents).
- **No chat behavior tests:** conversation restore (`/chat/{id}`), topic persistence (`/chat/topic`), SSE/streaming, tool calls, intent detection (WBS-051/TASK-108/110), multilingual (Persian/English) correctness.
- **chat:navigate test weaknesses:** default `BASE_URL` is `dev2.sima.adlr.ir` (not Stage `10.1.14.95`) unless env set; when no links exist it only checks that the string appears in any inline script (false-positive risk) rather than asserting navigation behavior.
- **ProcessMaker-heavy suite:** most tests target PM E11010 endpoints, while SIMA's PM integration endpoints (`/api/v1/hr/processes`, `/api/v1/process-list`) and the fact that PM is not deployed are not covered.

---

## 7. Commands executed and exit codes (key)

| Command | Purpose | Result / exit |
|---|---|---|
| `curl --noproxy '*' /api/v1/audit/logs` (no auth) | authz check | HTTP 200 JSON (exit 0) — **bypass** |
| `curl --noproxy '*' /api/v1/audit/stats` (no auth) | authz check | HTTP 200 JSON (exit 0) — **bypass** |
| `curl --noproxy '*' -X POST /api/v1/chat/completions` (no auth) | authz check | HTTP 500 `{"message":"Server Error"}` (exit 0) — **not 401** |
| same with `Authorization: Bearer invalidtoken123` | token check | HTTP 500 (exit 0) |
| `curl /api/v1/chat/stats`, `/chat/query`, `/chat/conversations` (no auth/bogus) | authz check | HTTP 500 (exit 0) |
| `curl -X POST /api/v2/chat/completions`, `/chat/query`; `GET /api/v2/chat/collections` (no auth) | v2 authz | HTTP 500 (exit 0) — v2 lacks auth |
| `curl /api/v1/profile`, `/api/v1/my-forms` (no auth/bogus) | control | HTTP 401 (exit 0) — auth works off-chat |
| `curl /chat`, `/`, `/hr/dashboard`, `/hr/candidates` (Stage) | frontend | 200 / 200 / 200 shell / 302→`/chat` (exit 0) |
| `grep` for `chat:navigate|restoreChat|data-internal-link` in resources/public chat | listener check | no matches (exit 0, empty) |
| `composer dump-autoload` | restore autoload | exit 0, but post-autoload-dump `package:discover` returned 255 |
| `php artisan route:list --path=chat` / `--path=audit` | route/middleware | fatal: `Class "Illuminate\Foundation\Application" not found` (vendor/composer/autoload_real.php missing) — **could not verify cached routes** |
| `ls public/build` | build output | "No such file or directory" (exit 2) |
| `curl /processmaker/` (Stage) | PM deployment | HTTP 404 (exit 0) |

Environment note: the sandbox HTTP proxy (`ALL_PROXY=http://127.0.0.1:8888`) blackholed requests until `--noproxy '*'` was used; all live results above use `--noproxy '*'`.

---

## 8. Recommendations / blockers

**Blockers (fix before relying on Stage):**
1. Add `auth:sanctum` (or `ApiAuthMiddleware`) to `/api/v2/chat/*` and to `/api/v1/audit/logs`, `/api/v1/audit/stats`; ensure all chat/audit routes return **401/403**, not 500 (fix stale deploy/route cache; verify with `route:list` after `composer install`).
2. Register the `chat:navigate`/internal-link handler and pass/use `$chatId`/`$topics` in `chat.blade.php`; wire conversation restore and history entry points.
3. Run the frontend production build (`npm run build` / CI) so `public/build/manifest.json` exists; repair `vendor/` (`composer install`) for local `artisan`/tests.
4. Deploy/configure ProcessMaker or remove PM-dependent views/links; `/processmaker/` 404 blocks request workflows.

**Security hardening:**
5. Add explicit negative authz tests (401/403) for audit and chat (v1+v2); assert no 200/500 for anonymous calls.
6. Standardize CSRF (include `X-CSRF-TOKEN` in `user-edit`, or confirm API CSRF policy); add CSP + SRI for CDN marked/DOMPurify; review `EnsureOtpAuthenticated` exempt list and `/hr/dashboard` ACL.
7. Add E2E/integration tests for candidate application, job search/matching, interview scheduling/ICS, HR dashboard data, OTP login, topic persistence, SSE/streaming, and intent detection (WBS-051/108/110).

**Test hygiene:**
8. Point the `chat:navigate` test at the Stage via `BASE_URL` and assert behavior (URL/conversation changes) rather than a script-string match; add a v2 chat test and audit-log 401 test.