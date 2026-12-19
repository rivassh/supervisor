# Handover — Supervisor Handover Template

Use this template when handing off supervisor work between agents or sessions.
Replace all `<PLACEHOLDER>` values with your project's actual values.

## Why Rotate

- Context growth: same-session reuse inflates context; rotate before 75–80%
- Agent PID is not stable: re-derive child-of-pane-shell PID per sample
- Sibling pane context may differ; check before assigning work

## Successor Startup

1. Attach to the supervisor tmux session
2. Start the agent CLI there — trust scope is this subdir only
3. First prompt: "Continue supervisor work. Read `HANDOVER.md` and `AGENTS.md` first; re-baseline read-only; report before any intervention."
4. Only after successor confirms: retire old session (from successor, not from inside the old session)

## Artifact Map

- Plan: `<PROJECT_ROOT>/<plan-file>.md`
- Master rules: `<PROJECT_ROOT>/AGENTS.md`
- Fixed sampler: `<PATH>/monitor_tmux2.sh` (bounded, external, unit-separator encoding)
- Evidence snaps: `<PATH>/snapshots/`

## Permission Allowlist Review

Review `~/.config/<cli>/cli.jsonc` for required patterns:
- `tmux capture-pane *` — read-only pane inspection
- `tmux display-message *` — read-only pane identity
- `tmux list-sessions/list-panes *` — read-only pane listing
- `pstree *` — process ancestry
- `ss *` — socket inspection

Missing (prompt by default): `tmux new-session *`, `tmux kill-session *`

## Gated Actions Pending Confirmation

All destructive or state-changing actions require explicit user confirmation:
- Retire old tmux session
- Apply allowlist additions
- Bounded monitor runs
- `send-keys` into managed panes

Nothing in managed panes was approved, injected, or killed while preparing this handover.

## Continuation Status

Record here:
- Current context % per agent/session
- Which panes are active/idle/waiting_approval/unavailable
- Git repo state (branch, commit, clean/dirty)
- Remaining user steps with exact commands

## Rule

Nothing in managed panes was approved, injected, or killed while preparing this handover. All interventions require explicit user confirmation.
