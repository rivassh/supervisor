# Multiagent Tasks — Non-DONE Summary

Source: `/home/hamid/multiagent/state/tasks.json` and `/home/hamid/multiagent/TODO.md`
Generated: 2026-12-16

---

## TODO.md (Unstructured Items)

| Item | Priority |
|------|----------|
| Auto API key entry for mimo code (no manual re-entry with new mimo code) | — |
| Deploy GPS solution for all devices | low |
| Deploy courier service as SaaS free | low |
| Define reusable, privacy-safe HAR ingestion workflow for authorized profile data when no API is available (TASK-095) | — |

---

## tasks.json — Tasks Not Marked DONE

Total: 58 tasks not DONE

### NEEDS_REVIEW (27 tasks)

| ID | Title | Assigned To | Attempts | Last Error |
|----|-------|-------------|----------|------------|
| TASK-093 | Secure JobVision employer token configuration and expiry recovery | agent-noabatgircom-2254092 | 2 | — |
| TASK-095 | Build an isolated LinkedIn profile adapter with one-time HAR reconnaissance | agent-noabatgircom-2254092 | 1 | — |
| TASK-094 | Fix chat NetworkError and job-description responses | agent-noabatgircom-2254092 | 2 | REVIEW REJECTED — Stale NEEDS_REVIEW task. Re-scope against current codebase before re-submission. |
| TASK-049 | Fix and verify chat Markdown rendering dependencies | antix1 | 2 | REVIEW REJECTED — Test file missing from working tree; no vendor/ directory in container; production stage/E2E not run. |
| TASK-HR-001 | Add HR task namespace isolation to the GitOps runner | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-001 | Remove OS symlinks (sima, candash, omr) and restructure project layout | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-002 | Create .env.example with PROJECT_ROOT and subproject path definitions | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-003 | Create docker-compose.yml at project root standardizing runtime deps across projects | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-004 | Build minimal dashboard service reading state/*/tasks.json files for Kanban display | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-005 | Partition state directory into state/sima/state/candash/state/shared/ subdirectories | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-006 | Update lease management to support partitioned state namespaces without collision | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-007 | Update state/runner_workflow.js to resolve partitioned state paths | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-008 | Extend task lifecycle statuses: TODO -> IN_PROGRESS -> NEEDS_QA -> QA_PASSED\|QA_FAILED -> NEEDS_REVIEW -> IN_REVIEW -> DONE | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-009 | Enforce independent Author != QA != Reviewer identity separation in task assignment logic | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-010 | Create .roles/ directory with product-owner.md, scrum-master.md, architect-cto.md playbooks | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-011 | Create frontend-dev.md and backend-dev.md role playbooks in .roles/ | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-012 | Create qa-engineer.md and code-reviewer.md role playbooks in .roles/ | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-013 | Create load_role.sh entry script so newcomers can pick a role and know scope immediately | agent-noabatgircom-2254092 | 0 | — |
| TASK-REFACTOR-014 | Update AGENTS.md with new contract, partitioned state schema, and extended lifecycle | agent-noabatgircom-2254092 | 1 | — |
| TASK-REFACTOR-015 | Update docs/SPEC.md to reflect new roles, partitioned state, and extended lifecycle | agent-noabatgircom-2254092 | 0 | — |
| TASK-OMR-001 | Add isolated OMR namespace and scope to the GitOps runner | agent-noabatgircom-2254092 | 1 | — |
| TASK-096 | v3.0 contract/DTO/schema + golden fixtures (schema invariance, nulls, pure JSON) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-097 | Source authority hierarchy/normalization (tiers 1-4, weights 1.0/0.8/0.4/0.1, noise->0.1) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-098 | Fact isolation into atomic claims (deterministic/validated boundary) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-099 | Cross-validation + tier-4 filtering (verified if >=1 tier-1 or >=2 independent tier-2) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-100 | Conflict resolution (higher-weight wins; tie -> audit; identity conflicts flagged) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-101 | Scoring & status logic (0-100; APPROVED/REJECTED/NEEDS_MANUAL_AUDIT, boundary tests) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-102 | Curated knowledge snippet, fact-only + banned-hedging filter | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-103 | End-to-end orchestrator + hard constraints (no extrapolation, schema/null/pure JSON) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-104 | Integration adapter to existing SIMA screening/talent flow (backward-compatible) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-105 | API/controller or tool exposure of strict JSON contract (optional by product scope) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-106 | Security/privacy/abuse hardening (limits, redaction, injection-safe handling) | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |
| TASK-107 | SPEC/docs/runbook + rollout & STAGE evidence checklist | agent-ai-1036762 | 1 | Protocol violation: Single agent performed Author+QA+Review roles. Requires independent QA engineer and Reviewer. |

### TODO (8 tasks)

| ID | Title | Depends On |
|----|-------|------------|
| TASK-086 | Reconstruct missing historical work logs from Git evidence | — |
| TASK-088 | Create isolated MongoDB analytics Compose stack and analyst access | — |
| TASK-089 | Implement privacy-safe, idempotent incremental SQL-to-MongoDB ETL | — |
| TASK-090 | Add analytics data checks, analyst guide, and sample MongoDB queries | — |
| TASK-HR-002 | Define the HR dashboard and extensible filter contract | TASK-HR-001 |
| TASK-HR-003 | Implement the HR dashboard with extensible filters | TASK-HR-002 |
| TASK-OMR-002 | Document OMR architecture and service contracts | TASK-OMR-001 |
| TASK-OMR-003 | Add regression tests for template-aware answer extraction | TASK-OMR-002 |
| TASK-OMR-004 | Implement template-aware row and mark detection | TASK-OMR-003 |
| TASK-OMR-005 | Add OCR service API lifecycle tests | TASK-OMR-002 |
| TASK-OMR-006 | Make OCR service paths deployment-configurable | TASK-OMR-005 |

### IN_PROGRESS (1 task)

| ID | Title | Assigned To |
|----|-------|-------------|
| TASK-087 | Define privacy-safe chat analytics event contract and capture tool traces | agent-noabatgircom-2254092 |

### REVISE (2 tasks)

| ID | Title | Issue |
|----|-------|-------|
| TASK-049 | Fix and verify chat Markdown rendering dependencies | Test file missing; no vendor/ in container; production E2E not run |
| TASK-094 | Fix chat NetworkError and job-description responses | Stale NEEDS_REVIEW task. Significant code changes since submission. Re-scope against current codebase before re-submission. |

---

## Key Blocker

**TASK-096 through TASK-107** (12 tasks) all share the same `last_error`:

> Protocol violation: Single agent (agent-ai-1036762) performed Author+QA+Review roles. Requires independent QA engineer and Reviewer with cryptographic evidence. Lease system bypassed.

These tasks cannot be marked DONE until an independent QA engineer and Reviewer validate them with cryptographic evidence.

---

## Recently Completed (for reference)

The following task branches were merged into SIMA `develop` and deployed to workstation 10.1.170.43:
- task/TASK-079
- task/TASK-111
- task/task-wbs-002
- task/task-wbs-004
- task/task-wbs-051
- task/task-wbs-052
- task/task-wbs-060
- task/task-wbs-061

Deploy status: `develop @ 7d97902` is live on workstation. Health checks: `/` → 200, `/chat` → 200, `/hr/dashboard` → 200.
