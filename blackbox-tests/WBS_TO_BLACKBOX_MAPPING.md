# Blackbox Test Mapping — Example Template

This file maps task IDs to blackbox test files. Replace the task IDs and
endpoints below with your project's actual values.

## Configuration

- `BASE_URL`: Set via environment variable (see `.env.example`)
- Default compose target: `http://localhost:3000`
- Never use unreachable dev hosts (e.g. `dev.example.invalid`)

## Test files

| File | Purpose |
|------|---------|
| `tests/helpers/base.ts` | `BASE_URL = process.env.BASE_URL || 'http://localhost:3000'`; `API_V1` |
| `tests/chat.spec.ts` | Page load, chat UI, internal-link nav, `POST /api/v1/chat/completions`, `GET /api/v1/health` |
| `tests/security.spec.ts` | Auth bypass (protected → 401/403), CSRF, XSS non-reflection, malformed JSON → 422 |
| `tests/ats-recruitment.spec.ts` | Job-posts CRUD, applications, screening, shortlist, import, search candidates |
| `tests/interview-lifecycle.spec.ts` | Assessments create/show/update, scheduling, hiring dashboard metrics |
| `tests/load-sse.spec.ts` | SSE streaming endpoints, streaming metrics, dashboard widgets |
| `tests/processmaker.spec.ts` | ProcessMaker integration (blocked without credentials) |
| `tests/llm-service.spec.ts` | LLM service health, config auth enforcement |
| `tests/ci-cd.spec.ts` | Stage `/up` health, baseline health endpoint |
| `tests/data-contracts.spec.ts` | Crawler import endpoint auth enforcement |
| `tests/structured-response.spec.ts` | Chat completions/query/collections/topic auth enforcement |
| `tests/token-tracking.spec.ts` | Token usage/budget guard auth enforcement |
| `tests/core-infrastructure.spec.ts` | Stage root, queue health, RBAC roles, search |
| `tests/interview-pipeline.spec.ts` | Interviews index/slots/store/ICS/reminders auth enforcement |
| `tests/chat-topic-mismatch.spec.ts` | Chat topic endpoints auth enforcement |
| `tests/kanban-stage.spec.ts` | HR dashboard, candidates kanban, stage-history, candidate card |

## Example mapping (replace with your project's task IDs)

| Task ID | Theme | Test scenario | File |
|---------|-------|---------------|------|
| `<TASK-001>` | LLM service health | `GET /api/v1/health` returns healthy | `tests/llm-service.spec.ts` |
| `<TASK-002>` | LLM config auth | Config endpoints require authentication | `tests/llm-service.spec.ts` |
| `<TASK-003>` | Stage health | `/up` returns 200 | `tests/ci-cd.spec.ts` |
| `<TASK-004>` | Crawler import | Import endpoint enforces auth | `tests/data-contracts.spec.ts` |
| `<TASK-010>` | Structured response | Chat completions returns structured output | `tests/structured-response.spec.ts` |
| `<TASK-071>` | Security | Protected endpoints → 401/403 | `tests/security.spec.ts` |

## Evidence rules

A run is sufficient evidence only if it records, per scenario: scenario name,
target URL, and status. `.last-run.json` with only `{"status":"passed"}`
is INSUFFICIENT — no scenario names, no URL.

## Known limitations

- No Node runtime → `npx playwright test` cannot run here; use `compose.yaml`
  with the Playwright tester container (`mcr.microsoft.com/playwright:v1.65.1-noble`)
- Most API endpoints require authentication; without credentials, tests verify
  access control (401/403) — i.e., no auth bypass
