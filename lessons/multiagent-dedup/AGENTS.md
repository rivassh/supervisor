# AGENTS.md — Multiagent Deduplication Lessons (2026-12-15)

## Context
- tmux session 0: 4 Kilo panes (0:0.0–0:0.4) sharing `/home/hamid/multiagent*/state/sima/tasks.json`
- Session 2: supervisor (self-supervising, context 73%, rotating to `supervisor` session)
- 4 worktrees: `multiagent/`, `multiagent2/`, `multiagent3/`, `multiagent4/` — **each has own tasks.json + leases.json**

## Observed Duplicate/Conflict Patterns

| Pane | Task Focus | Conflict Evidence |
|------|-----------|-------------------|
| 0:0.2 | task-wbs-027 (REVISE) — Dev Mode | "different session claims QA (author ≠ QA)" |
| 0:0.3 | task-wbs-015/042 (DONE) — QA claim | `export YOUR_ID=...` for QA on task-wbs-042 |
| 0:0.4 | wbs-020 (DONE) — Review | **"Must wait for that session to complete QA... before new QA claim"** — lease conflict |
| 0:0.0 | Observation only | Goal paused, 50% context — not acting |

## Root Causes

1. **No central task router** — 4 panes pick tasks independently from shared tasks.json
2. **Lease scope too narrow** — file-level (`tasks.json`), not per-task; 5-min TTL = race windows
3. **Separate state per worktree** — each worktree has own tasks.json + leases.json → **silent cross-worktree duplication**
4. **Context bloat** — same-session reuse: 0:0.2 at 66%, 0:0.0 at 50% (rotate at ≥75–80%)
5. **No supervisor coordination** — session 2 was self-supervising, not coordinating session 0

## Avoidance Protocol (for future agents)

### 1. Inventory First (mandatory)
```bash
# Run from external supervisor session (no pollution)
for w in multiagent multiagent2 multiagent3 multiagent4; do
  echo "=== $w ==="
  jq '.tasks[] | select(.id|startswith("task-wbs")) | {id, status, assignee, reviewer}' /home/hamid/$w/state/sima/tasks.json
done
```

### 2. Claim Protocol (before starting work)
- Supervisor checks `tasks.json` for `status ∈ {TODO, IN_PROGRESS}` + no active lease
- Assigns exclusively → pane updates status to `IN_PROGRESS` with `assignee=pane_id`

### 3. Lease Granularity
- Lock **per-task** (`task-wbs-027`), not per-file
- Extend TTL to task duration
- Use `flock` or Redis for cross-worktree visibility

### 4. Worktree Isolation
- If multiple worktrees needed: **partition task ranges** (e.g., multiagent=001-025, multiagent2=026-050)
- Or share single `tasks.json` via symlink

### 5. Context Rotation
- Enforce **fresh session per task** (AGENTS.md: "Do not assign same task to two agents; hand over via summary + snapshot")
- Track context % per agent; flag ≥75–80% early

### 6. Visibility
- Add `team_log.md` tail to supervisor sampler (exists in each worktree)
- Cross-worktree log aggregation

## Artifacts
- Fixed sampler: `/tmp/kilo/monitor_tmux2.sh` (bounded, external, unit-separator encoding)
- Task state: `/home/hamid/multiagent*/state/sima/tasks.json`
- Leases: `/home/hamid/multiagent*/state/sima/leases.json`
- Logs: `/home/hamid/multiagent*/state/sima/team_log.md`

## Rule Capture (per AGENTS.md §Rule capture duty)
- **Always inventory all panes/worktrees before assigning tasks** — extract from "you should monitor/manage…" trigger
- **Never allow duplicate task assignment** — generalize from observed lease conflicts
- **Rotate sessions at 75% context** — from "always/never…" context threshold pattern