# Handover — tmux 2 supervisor work → successor session

Date: 2026-12-15 (prepared ~17:31 +03:30 by the tmux 2 agent, at user's "do these works instead of me")

## Why rotate

- tmux `2:0.0` context: 12% (30K) at session start → 46% (118.8K) at 16:43 → **56% (144K) at 17:30**. Same-session reuse inflates context; rotate before 75–80% (AGENTS.md threshold).
- Kilo PID is **not stable**: 25441 (16:24–16:43) → 66000 (restarted ~17:28, etime 02:42 at 17:30). Always re-derive child-of-pane-shell PID per sample; never cache.
- Sibling `0:0.0`: was 79%/`Goal paused` (16:24), now 45% (114K)/`Goal paused` (17:30) — recheck before assigning work; no urgent rotation for it right now.

## Successor startup (user or successor agent)

1. `tmux attach -t supervisor` (session prepared in `/home/hamid/tmux-supervisor`, see below)
2. Start Kilo there — trust scope is this subdir only, not all of `/home/hamid`. This dir's `AGENTS.md` is a copy of the master rules (keep them in sync; master is `/home/hamid/AGENTS.md`).
3. First prompt suggestion: "Continue tmux 2 supervisor work. Read `HANDOVER.md` and `AGENTS.md` here first; re-baseline read-only; report before any intervention."
4. Only after successor confirms this handover: retire old session with `tmux kill-session -t 2` **from the successor session** (killing 2 from inside 2 kills the agent mid-work).

## Artifact map (all preserved, append-only)

- Plan (analysis + user actions): `/home/hamid/.local/share/kilo/plans/1797339217761-tmux2-temporary-analysis-plan.md`
- Master rules: `/home/hamid/AGENTS.md` (132 lines)
- Fixed sampler: `/tmp/kilo/monitor_tmux2.sh` (backup: `monitor_tmux2.sh.bak` = buggy pre-fix)
  - Bounded run: `MAX_SAMPLES=24 INTERVAL=5 bash /tmp/kilo/monitor_tmux2.sh` → clean STOP footer, snapshot-on-transition only
  - Old sampler (do NOT restart): `/tmp/kilo/tmux2-supervisor.log` (196 lines), `/tmp/kilo/tmux2-snaps/` (101 snaps, flood)
  - Fixed run: `/tmp/kilo/tmux2-supervisor-fixed.log` (26 lines: 24 samples + header + STOP), `/tmp/kilo/tmux2-snaps-fixed/` (baseline + scrollback + 1 window snap)
- Key evidence snaps: permission freeze `/tmp/kilo/tmux2-snaps/20261215T162505-a3d03a438b8e.txt`; pending-input era `20261215T162454-7752c5783b81.txt`

## Permission allowlist review (config: `~/.config/kilo/kilo.jsonc`, 419 lines)

Already `allow` (no action needed): `tmux capture-pane *` (:354), `tmux display-message *` (:361), `tmux list-sessions/list-panes *` (:46–47), `pstree *` (:360), `ss *` (:136), `rg *` (:157), `sha256sum *` (:365), `date *` (:223), `mkdir *` (:258), `cp *` (:312), `ps/tail/head/wc/cat/sleep *`.

Missing: `tmux new-session *`, `tmux kill-session *` (prompt by default).

Proposed exact addition (NOT applied — needs per-pattern user confirmation):
- Add `"tmux new-session *": "allow"` (additive session creation; AGENTS.md Safety still gates when to create)
- Deliberately do NOT allow `tmux kill-session` (keep prompt friction on destructive action)
- Keep compound-command denials (`*|*`, `*;*`, `*$(*`, backticks): supervisor should use simple commands or script files instead of chained one-liners — this was the root of plan-mode tool denials.

## Gated actions pending explicit confirmation (exact proposals)

1. Retire tmux 2: user runs `tmux kill-session -t 2` from successor session after handover confirmed. (Agent inside 2 cannot do this for itself.)
2. Apply allowlist addition above: 1-line edit to `~/.config/kilo/kilo.jsonc` permission.bash map.
3. Any bounded monitor run, permanent external supervisor, or `send-keys` wrap-up prompt to sibling panes: fresh confirmation with exact text/command each time.

Nothing in the managed panes was approved, injected, or killed while preparing this handover.

## Continuation status — 2026-12-15 17:34 +03:30 (agent-executed, prepare-only confirmed by user)

- Fresh inventory: tmux 2 context **165,470 tokens / 65%** (46% at 16:43 → 56% at 17:30 → 65% at 17:34) — rotate at the next break, before 75%. Sibling `0:0.0`: 119,995 tokens / 47%, `Goal paused` — still paused, no new tasks there until user rotates/resumes it.
- Successor session `supervisor` created 17:31:42, verified `cmd=bash path=/home/hamid/tmux-supervisor` with `AGENTS.md` + this file present. Kilo not yet started there (user step).
- Git repo: this directory on branch `main`, initial commit `ec4b27b` (11 files), clean tree, no remote configured. Clone-test to a fresh directory passed (files + script syntax OK). Master `/home/hamid/AGENTS.md` and this repo's copy were identical at commit time — keep in sync.
- Repo sampler migration test (17:34:58–17:35:09): `scripts/monitor_tmux2.sh` with `TARGET=2` and local `LOG`/`SNAPDIR` env overrides — 6 samples, correct kilo PID 66000, clean STOP, runtime log/snaps correctly gitignored (repo stayed clean). Norm hash changed per sample because the pane was actively executing tools (contrast: static model-wait window at 16:41–16:43); `goal=1` flag is own-output pollution caveat, `tool_child` was the sampler's own shell.
- Allowlist: `"tmux new-session *": "allow"` now present at `~/.config/kilo/kilo.jsonc:366` via the user's Allow-always approval during successor creation; no agent config edit was made. `tmux kill-session` still prompts.
- Remaining user steps (exact): `tmux attach -t supervisor` → start Kilo there → confirm this handover → from successor shell `tmux kill-session -t 2`.

## Continuation v2 — 2026-12-15 17:39–17:41 +03:30 (user: "continue" the user-action plan)

- Tmux 2 context kept rising: **176.1K / 69%** at 17:39 (~15K tokens to the 75% rotation threshold) — rotation is now urgent, successor must be used next.
- Sibling `0:0.0`: 49% / `Goal paused` at 17:39 — still paused, leave alone.
- **Successor Kilo started by agent** in `supervisor:0.0` (`send-keys 'kilo'` in our own prepared pane only; no managed pane touched, no prompt injected, nothing approved): TUI loaded cleanly with **no trust prompt**, prompt `Ask anything...`, footer `~/tmux-supervisor:main` (git repo detected), Kilo 7.8.27, kilo PID 73670 under pane shell 67556. It is idle awaiting the user's first prompt.
- Remaining user steps (reduced): `tmux attach -t supervisor` → in successor Kilo type the suggested first prompt from "Successor startup" above → confirm handover → exit successor Kilo to its shell and run `tmux kill-session -t 2`.
