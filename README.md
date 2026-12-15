# tmux-supervisor — Kilo CLI supervisor handover repo

Portable snapshot of the tmux 2 supervisor work (2026-12-15), kept as a git
repository so it can migrate to another server. Read `HANDOVER.md` first,
then `AGENTS.md` (supervisor/monitoring rules + rule-capture duty).

## Contents

- `AGENTS.md` — copy of master `/home/hamid/AGENTS.md` rules (132 lines; keep in sync)
- `HANDOVER.md` — successor startup, artifact map, allowlist review, gated actions
- `scripts/monitor_tmux2.sh` — fixed bounded sampler (per-field tmux queries,
  validated kilo PID, normalised hash, `MAX_SAMPLES` clean STOP)
- `scripts/monitor_tmux2.sh.bak` — buggy pre-fix version (rollback reference only; do not run)
- `plans/1797339217761-tmux2-temporary-analysis-plan.md` — analysis + user-action plan
- `evidence/` — fixed-window log (24 samples) + baseline/window snapshots

Not migrated (recreate on new server): tmux sessions themselves, Kilo
session DB/logs under `~/.local/share/kilo/`, old flood snapshots
(`/tmp/kilo/tmux2-snaps/`, 101 files), and anything outside this repo.

## Migrate to another server

```bash
git clone <this-repo-url-or-path> tmux-supervisor
cd tmux-supervisor
tmux new-session -d -s supervisor -c "$PWD"
tmux attach -t supervisor
# start Kilo here — trust only this directory, then prompt:
# "Continue tmux 2 supervisor work. Read HANDOVER.md and AGENTS.md here first;
#  re-baseline read-only; report before any intervention."
```

Requires on the new server: `git`, `tmux`, Kilo CLI, and permission to run
the read-only commands in `~/.config/kilo/kilo.jsonc` (see HANDOVER.md
allowlist review; supervisor patterns such as `tmux capture-pane *` are
already allowed there on the original server).

## Bounded monitor run (only on explicit confirmation)

```bash
TARGET=2 LOG="$PWD/tmux2-supervisor-fixed.log" SNAPDIR="$PWD/snaps-fixed" \
  MAX_SAMPLES=24 INTERVAL=5 bash scripts/monitor_tmux2.sh
```

`TARGET` is the tmux session to supervise (name or number; re-derive kilo
PID per sample — PIDs change across restarts). Default log/snap paths in
the script point at `/tmp/kilo/...` on the original server; override with
the env vars above on a new server.

## Safety

Read-only by default for supervisor agents. No `send-keys`, permission
approval, kill/restart, or prompt injection into managed panes without
explicit user confirmation of the exact action (see `AGENTS.md`).
