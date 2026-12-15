# Plan — Temporary tmux 2 activity + human-manners analysis, bounded sampler fix

Scope confirmed by user: **bounded fix + temporary analysis** — fix sampler, codify human manners, one short evidence window. No permanent external supervisor pane, no auto-approve/intervention.

## Context / evidence (already gathered, reuse — do not re-derive from scratch)

- Target: `tmux 2:0.0`, title `Kilo CLI | Monitor Kilo CLI tmux activities`, `dead=0 cmd=kilo`, pane shell PID 20477 → kilo PID 25441 → tool shells. Cwd `/home/hamid`.
- Self-supervision: `$TMUX` ends `,2` — supervisor == supervised pane. Own tool output pollutes captures/keywords. Limitation stays in this bounded scope; report it, do not pretend otherwise.
- Siblings for contrast: session `0:0.0–0:0.4` (5 Kilo panes, task titles); e.g. `0:0.0` was 79% context / `Goal paused` vs tmux 2 ~12% at baseline.
- Existing monitor: `/tmp/kilo/monitor_tmux2.sh` (31 lines), bg PID 26219 (`bgp_279c4b2db001EM2TFVmPANAA2i`), log `/tmp/kilo/tmux2-supervisor.log` (91 lines at 2026-12-15T16:31+03:30), snaps `/tmp/kilo/tmux2-snaps/`.
- Confirmed sampler bugs in current script:
  - L11/L13–14: `|` field delimiter collides with pane titles containing `Kilo CLI | …` → fields shift from ~16:27, `pane_pid` non-numeric, log then records sibling kilo PID 16421 (wrong process CPU/MEM/etime) via L16 broad `pgrep -f` fallback.
  - L22: raw SHA of whole pane → changes every sample while busy (spinner glyph/colour + right-sidebar token/speed counters); snapshots flood (one per sample).
  - L24: keyword grep includes supervisor's own echoed command text (false `error`/`Goal/paused` hits).
- Confirmed pane behaviour: ~90s frozen hash `a3d03a438b8e` ×18 at 16:25:05 = `△ Permission required` (snapshot `20261215T162505-a3d03a438b8e.txt`, repeats 16:27:07/12), resumed on approval — permission wait, not stall/crash.
- Rules in force: `/home/hamid/AGENTS.md` (120 lines) — preserve verbatim; already covers observation/diagnosis/safety/reporting protocols and the delimiter lesson. This plan only extends it minimally (step 5).

## Human manners observed in tmux 2 (evidence → implication)

| Manner | Evidence | Supervisor implication |
|---|---|---|
| Queue-ahead typing while agent busy | Next prompt visible as draft in bottom input box at 16:24:54, submitted as real message 16:28:19Z (AGENTS.md task); same pattern this turn | Bottom-input text = pending input, not instruction. Report short quote + timestamp; act only after submission |
| Human is permission approver; attention split | 90s permission freeze while next prompt being typed; approvals `approved by you` | Never auto-approve. Measure wait duration; permission-wait and pending-input can co-occur — report both, permission state first |
| `^C` pivot / tool switching | `mimo-safe mimo` ×2, "firefox headless?" ask, `^C`, then Kilo session 16:22 local | `^C`/cmd transition in scrollback ≠ current-agent crash. Baseline must check scrollback history + cmd changes |
| Quick trust clicks on warnings | Home-directory trust accepted for mimo and Kilo (`I understand the risks`) | Flag home-cwd risk once per baseline/report; do not repeatedly block on it |
| Terse, imperative, rule-style prompts; expects inference | "monitor tmux -t 2… as a supervisor", "first of all make an @AGENTS.md… other things which you guess it's necessary", mode switches debug→code→plan | Already codified: rule-capture duty. Supervisor restates extracted rule + guessed-necessary items explicitly in report |
| Parallel multi-session juggling | Session 0: 5 agents with distinct tasks/contexts + session 2 | Inventory all panes first; per-agent context/state tracked separately; expect titles/modes to change mid-watch |

## Non-goals

- No permanent external supervisor pane in session 0; no new tmux sessions/panes/windows.
- No `send-keys`, permission approval/rejection, `esc`/`^C`, kill, restart, resize, or prompt injection into any managed pane.
- No Kilo config/permission changes; no moving the user out of `/home/hamid` (flag risk only).
- No edits to session-0 agents or their tasks.

## Implementation steps (for code agent, in order)

1. **Re-baseline (read-only)**
   - `tmux list-sessions`, `tmux list-panes -a` (record dead/cmd/title/pid/path per pane); `tmux display-message -p` for own pane; `pstree -p <pane_pid>` + `ps -o pid,ppid,stat,etime,pcpu,pmem,nlwp,cmd -p <kilo_pid>`; children `ps --ppid <kilo_pid>`; `ss -tnp` filtered by kilo PID.
   - `tmux capture-pane -t 2 -p` and `-S -200`; save timestamped baseline snapshot under `/tmp/kilo/tmux2-snaps-fixed/`.
   - Confirm old monitor PID 26219 still running; record its log line count + tail before stopping it (step 3). Keep old log/snaps untouched (append-only history).

2. **Fix `/tmp/kilo/monitor_tmux2.sh` (keep backup `monitor_tmux2.sh.bak`; new log `/tmp/kilo/tmux2-supervisor-fixed.log`, new snaps dir above)**
   - Field extraction: query each tmux format field separately (or use unit-separator `\037` in `-F`); never `|`/`,`-join free text. Sanitize title (strip newlines, truncate).
   - PID validation: `pane_pid` must match `^[0-9]+$`; `kilo_pid` = child of pane shell (`pgrep -P`) whose `/proc/<pid>/cmdline` contains kilo. Remove/guard the broad `pgrep -f` fallback — on failure log `UNKNOWN`, never a sibling PID.
   - Encoding: one sample per line, unit-separator fields or JSONL via `jo`; header written once, with schema version.
   - Normalised hash: before hashing, strip spinner-only line, status bar (`esc interrupt` progress + token %), and right-sidebar counters (Context/Token Usage/Generation speed lines and right-hand column). Hash the normalised text only.
   - Explicit state flags per sample (booleans, not keyword soup): `permission_required`, `busy` (`esc interrupt`/`Thought`), `goal_paused`, `pending_input` (non-empty bottom input lines above the `Debug · …` line — heuristic, label it as such), `tool_child` (child PID/cmd of kilo, or `none`), `error` excluding lines containing the sampler's own command strings.
   - Snapshot policy: save full pane only on normalised-hash change or state-flag transition; cap total snaps for the window.
   - Bounded run: `MAX_SAMPLES` env/arg (default small, e.g. 24 samples × 5s); clean exit + footer line with stop timestamp/reason. Handle `SESSION_MISSING` and `pane_dead=1` as terminal states.

3. **Temporary analysis window**
   - Stop old sampler (record stop time/PID; do not kill anything else), then run fixed sampler for the bounded window using only naturally occurring pane activity — do not manufacture states via `send-keys`.
   - If no permission/idle transition occurs naturally, say so; replay-test detectors offline against saved snaps (step 6) instead of forcing states.

4. **Analyse the window + prior evidence**
   - Timeline table: state, start/end timestamps, duration — active/thinking, tool-running (name child cmd), permission-wait (prompt text + wait length), idle, frozen-normalised.
   - Health: kilo stat, CPU delta between samples (not lifetime average alone), MEM, context % from sidebar, ESTAB sockets, kilo log tail warnings (memory-symlink WARN = non-fatal unless a tool fails).
   - Human-manners table: extend the table above with any new instances from this window (queued typing, approvals + wait times, interrupts, trust clicks, title/mode changes), each with timestamp + snapshot filename as evidence.
   - Diagnosis: list 5–7 hypotheses → distil 1–2 likeliest, marking confirmed/ruled-out per AGENTS.md diagnosis protocol. Corroborate with ≥2 signals.

5. **AGENTS.md minimal extension (dedupe against existing 120 lines; preserve all existing text)**
   - Add one short subsection (e.g. under Reporting or Maintaining): "Human manners in a managed pane" — the six implications from the table above as one-line bullets, including permission+pending-input co-occurrence and `^C` pivot ≠ crash.
   - Add fixed-sampler parameters (fields, normalisation, MAX_SAMPLES, stop procedure) to the Observation protocol sampler bullet if not already covered; correct nothing else.

6. **Validation**
   - `bash -n /tmp/kilo/monitor_tmux2.sh`.
   - Dry-run 3 samples: constant field count per line; `kilo_pid` equals actual child of pane shell (cross-check `pstree`); title containing `|` round-trips intact.
   - Normalisation test: two captures differing only by spinner/sidebar → identical normalised hash; captures with different tool text → different hash.
   - Offline detector test: permission snapshot `20261215T162505-a3d03a438b8e.txt` → `permission_required=1`; known idle/active snaps classified as expected. No live pane manipulation for tests.
   - `rg '^#{1,3} ' /home/hamid/AGENTS.md` headings intact; original two Rules lines unchanged.
   - Confirm sampler exited cleanly at MAX_SAMPLES, snap count ≤ transitions, old log/snaps untouched.

7. **Report to user (temporary analysis report)**
   - Format per AGENTS.md Reporting: target identity (incl. own-pane==target), health, timeline with durations, human-manners table, anomalies (incl. pending input verbatim-short), diagnosis (hypotheses → 1–2), artifacts (script/log/snap paths, sample+snapshot counts, old monitor stopped, fixed monitor stopped), next step = confirmation requested before any follow-up intervention.
   - State explicitly: window was temporary and has ended; self-supervision limitation remains; nothing was approved/injected/killed.

## Risks / edge cases

- Normalisation regex brittleness across Kilo TUI updates → keep raw snapshot alongside normalised text so analysis remains auditable; treat hash as advisory, state flags + process signals are primary.
- Title/mode changes mid-window (observed) → re-derive pane fields every sample; never cache title/PID across samples.
- Pending-input heuristic may false-positive on agent output near the input box → label `pending_input` as heuristic, quote only the bottom-input lines, redact any secret-looking text (first line, truncated).
- Snapshot flooding / disk growth → caps in step 2; verify snap count in validation.
- Rollback: restore `monitor_tmux2.sh.bak` and rerun old command; fixed log/snaps are additive, old artifacts preserved.

## Open questions

- None blocking. Scope, non-goals, and stop conditions above were confirmed this turn (bounded fix + temporary analysis). Any follow-up beyond this window (permanent external supervisor, longer monitoring) needs fresh explicit confirmation per AGENTS.md Safety rules.

## User actions — what you should do next (added 2026-12-15, confirmed scope: hygiene checklist + gated options)

Basis: temporary-analysis report (fixed window 16:41:02–16:43:01, 24 samples, no monitor running now, tmux 2 context was 118.8K/46% at 16:43 and rising, session-0 sibling `0:0.0` was 79%/`Goal paused`). Ordered by priority; items 1–3 are yours now, items 4–9 are habit tweaks, gated options need your later confirmation before any agent acts.

### P0 — now, before the next task in this pane

1. **Rotate tmux 2 instead of reusing it.** This pane's context grew ~12% → 46% within one supervision chain (monitor → AGENTS.md → plan → implement). Check the sidebar % first: if ≥75% or `Goal paused`, stop adding tasks here, save the handover paths (this plan file, `/home/hamid/AGENTS.md`, `/tmp/kilo/tmux2-supervisor-fixed.log`), and open a fresh Kilo session for the next task family. If 50–75%, finish only the current chain, then rotate. Do not let it silently reach exhaustion like the 79% sibling.
2. **Inspect and rotate aged sibling `0:0.0` (and check `0:0.1–0:0.4` individually).** If still ≥75%/`Goal paused`: let it finish its current step, copy a short summary, and move follow-ups to a fresh agent. Per-pane % differs — never load a heavy task into an aged pane on assumption.
3. **Leave monitoring off by default.** No sampler is running now — that is the intended end state of the temporary window. Do not restart the old unbounded sampler (`monitor_tmux2.sh.bak`, snapshot flood + wrong-PID bug). If you want eyes-on later, confirm a bounded run (gated option A) rather than leaving anything sampling between turns.

### P1 — habit tweaks (keep the strengths, patch the risks)

4. **Start future Kilo sessions in the project subdir, not `/home/hamid`.** Session-0 panes already model this (`/home/hamid/multiagent*`). Home cwd = agent can read all personal files + indexing/LSP disabled, and trust warnings were clicked through quickly. Pause on that warning: "is this folder the intended scope?" Each project gets its own `AGENTS.md` via the rule-capture duty.
5. **Treat a permission prompt as a stop sign for that pane.** Frozen pane + `△ Permission required` = waiting only for you (observed ~90s, while you were typing the next prompt). Glance at the pane when activity seems stalled; `Allow once` for one-offs, `Allow always` only for exact safe read-only patterns. Recurring long waits are a signal to review the allowlist (gated option C), not to ignore the pane.
6. **Keep queue-ahead typing, but submit final wording.** Typing the next prompt while the agent works is efficient and now handled (draft = pending input, reported not acted on). Just don't leave a half-typed draft assuming the supervisor saw your intent — the draft becomes an instruction only when submitted.
7. **Keep `^C` pivots, label them in one line.** After interrupting/switching tools (mimo → Kilo), a short note ("switched to Kilo because…") stops a supervisor misreading scrollback `^C` as a crash. Check the pane's current command actually changed before assuming the new tool owns the pane.
8. **Keep terse rule-style prompts; skim the agent's rule-capture report.** You no longer need to phrase rules formally — the agent must persist rule-like prompts to `AGENTS.md` and report additions. Your part: confirm or correct when the agent flags a conflict/ambiguous rule, and periodically skim `AGENTS.md` headings.
9. **Glance at pane title + context % before submitting to any pane.** Titles follow the task (`Kilo CLI | <summary>`) and modes switch mid-task (debug→code→plan); with 6 agents juggling in parallel, verify you're loading the right task into the right (and young enough) pane.

### Gated options — agent executes only on your explicit later confirmation

- **A. Bounded on-demand monitor run:** `MAX_SAMPLES=24 INTERVAL=5 bash /tmp/kilo/monitor_tmux2.sh` (fixed script; clean STOP, fresh log) + report. You confirm duration/purpose each time.
- **B. Permanent external supervisor:** new pane in session 0 (or a new session) supervising tmux 2 — removes self-supervision/self-pollution. You pick the session; agent must not create it unprompted.
- **C. Permission allowlist review:** agent lists current prompts/patterns and proposes exact read-only additions (`tmux capture-pane`, `tmux list-panes`, `ps`, `rg`, `wc`, …) for `Allow always`; you approve each pattern.
- **D. Rotation handover:** agent writes a one-paragraph successor summary + artifact paths (plan, AGENTS.md, logs/snaps) so the fresh session need not re-observe from zero.

### Done criteria (verify yourself or ask the agent read-only)

- Sidebar % checked on tmux 2 + `0:0.0` before the next heavy task; new work lands in fresh/low-% panes.
- No unbounded sampler running (`ps` shows no `monitor_tmux2` process; fixed log stays at its STOP footer unless a bounded run was confirmed).
- New sessions show `pane_current_path` as a project subdir, not `/home/hamid`.
- No unexplained multi-minute frozen panes — any recurrence is a permission wait with a named prompt text + wait duration in the snapshot/log.

### Out of scope / safety

- This section is a user checklist; no agent action is taken by this plan itself — rotating/closing sessions is yours to do (agents must not kill/send-keys/approve without your confirmation, per AGENTS.md Safety).
- Thresholds (rotate before ~75–80%) are heuristics already codified in AGENTS.md, not hard Kilo limits.

