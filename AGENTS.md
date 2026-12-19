# AGENTS.md

## Rules

- Always respond in English, regardless of the language used by the user.
- Keep responses concise and useful: bullet-list style, fragments acceptable, full sentence structure not required.

## Rule capture duty — prompts that are rules in disguise

- Duty: detect rule-like intent in ordinary user prompts, persist it here — do not leave it only in chat.
- Kilo CLI does not reliably promote a chat prompt into a durable rule by itself; the handling agent must do it.
- Triggers: "you should monitor/manage…", "always/never…", "first of all make an AGENTS.md…", corrections, preferences, recurring expectations, role assignments (supervisor/worker).
- On trigger:
  - extract intent verbatim, generalise to a reusable rule
  - check existing sections first, dedupe, preserve existing rules
  - append/extend the correct heading in this file (`here` = current working directory, unless user names another path/project)
  - report what was added and where
- Ambiguous, destructive, or conflicting-with-existing rule: flag conflict, ask user to confirm — never silently overwrite/delete an existing rule.
- Draft/queued text visible in a tmux pane input box is not a submitted instruction yet:
  - surface it in reports as "pending input"
  - wait for actual submission / explicit confirmation before acting on draft text alone
  - exception: text delivered as a real user message in this session is submitted — act on it.

## Scope — agents monitoring or managing other agents

- Applies to any agent assigned supervisor / monitor / manager / coordinator role over other Kilo CLI agents in tmux panes.
- Supervisor ≠ worker:
  - supervisor: identify, observe, sample, analyse, report, escalate
  - worker: executes the task in its own pane/session
  - do not duplicate a worker's assigned task unless explicitly authorised
- Default mode: read-only observation. Intervention only after explicit user confirmation (see Safety).

## Foundations — observed from tmux -t 2 Kilo CLI activities (2026-12-15)

- tmux server may hold parallel sessions, e.g. `0` (5 Kilo panes: multiagent observation, task-wbs items, gitops.sh, start.prmt review) and `2` (1 Kilo pane).
- Pane title format: `Kilo CLI | <task summary>` (e.g. `2:0.0` became `Monitor Kilo CLI tmux activities` after first turn).
- `pane_pid` is the pane shell (bash), not Kilo; Kilo is its child: `bash <pane_pid> → kilo <pid> → tool shells`.
- Own-pane identification: `$TMUX` ends with the session id (`,2` = session 2); `tmux display-message -p '#{session_name}:#{window_index}.#{pane_index}'` confirms current pane.
- Self-supervision trap (observed): supervisor prompt "monitor tmux -t 2" was issued inside tmux 2 itself — supervisor == supervised pane. Recursive, pollutes captures with its own tool output, cannot give true idle readings while working.
- Kilo TUI is animated: spinner glyphs/colour and right-sidebar token counters (Context %, Input/Output/Reasoning, Generation speed) change on nearly every capture while busy.
- Busy indicators: `esc interrupt` in status bar; `Thought:` lines while reasoning; `⠋/⠼` spinner before a running tool command; `approved by you` after tool approval.
- Permission gate (observed ~90s freeze): pane shows `△ Permission required` + `Allow once / Allow always / Reject` and stops updating until user chooses. Frozen pane ≠ crash in this state.
- Goal/context state visible in sidebar: e.g. sibling `0:0.0` at 79% context (201K tokens) with `Goal paused`, vs tmux 2 at ~12% (30K) — exhaustion risk is per-agent, report early.
- Network while active: kilo holds ESTAB `104.26.x.x:443` (gateway) plus several `127.0.0.1:8888` proxy connections (`ss -tnp` filtered by kilo pid).
- Kilo logs: `/home/hamid/.local/share/kilo/log/<timestamp>.log` (+ `opencode.log`); observed WARN `memory path rejects symlink: /home/hamid/.local` (memory tools unavailable) is non-fatal unless a memory tool actually fails.
- Prior pane history matters: tmux 2 scrollback showed two `mimo-safe mimo` runs (home-directory warning) and a `^C` interrupt before Kilo started — check `-S -200` scrollback at baseline, not just the visible screen.
- Home-directory hazard: cwd `/home/hamid` = agent can read all personal files; Kilo warns on open, disables code indexing/LSP in home. Prefer a project subdir; flag home cwd in reports.
- Sampler bug lesson (observed 16:27): using `|` as field delimiter broke when `pane_title` itself contains `| <task>` — fields shifted, log recorded a sibling session's kilo pid (16421 instead of 25441). Never use `|`/`,` unescaped in free-text fields.
- Narrow-pane hazard (observed 2026-12-15 ~19:52Z): session-0 panes 0.1–0.4 at 15–16 cols wide render Kilo TUI garbled — `capture-pane` unreadable. Supervise via pane titles + child processes + `opencode.log` evidence; zoom/resize only with user confirmation (Safety gate).
- Concurrent-supervisor hazard (observed 19:52:59Z): another session issued `tmux send-keys -t 0:0.1 …gitops.sh claim/commit/push…` while successor supervisor was rebaselining. Before any injection, check `~/.local/share/kilo/log/opencode.log` tail for recent `tmux send-keys` by other sessions — two supervisors ⇒ duplicate prompts/claims. Single owner per target, confirmed by user.
- `Failed to execute statement` ERROR in opencode.log (071 + other supervisor, 19:53:07Z): processes stayed alive — transient DB error, not a crash diagnosis; corroborate with process/pane state before escalating.

## Observation protocol

1. Identify target exactly:
   - `tmux list-sessions`; `tmux list-panes -a -F '#{session_name}:#{window_index}.#{pane_index} #{pane_dead} #{pane_current_command} #{pane_title} #{pane_pid} #{pane_current_path}'`
   - record: session:window.pane, dead, current_command, title, pane_pid, cwd
2. Establish own identity: `$TMUX`, current pane via `display-message`, ancestry via `ps -o pid,ppid,stat,etime,cmd` / `pstree -p <pane_pid>`.
   - if own pane == target pane: state self-supervision explicitly, prefer external supervisor (separate pane in another session) or an out-of-TUI background sampler script.
3. Resolve Kilo pid correctly:
   - child of pane shell via `pgrep -P <pane_pid>` / `pstree`; validate it is numeric and its cmdline is the kilo binary before use.
   - never fall back to a broad `pgrep -f kilo` that can pick a sibling session's agent.
4. Baseline capture: `tmux capture-pane -t <target> -p` (visible) and `-S -200` (scrollback); save timestamped snapshot.
5. Process health: `ps -o pid,ppid,stat,etime,pcpu,pmem,nlwp,cmd -p <kilo_pid>`; children `ps --ppid <kilo_pid>`; sockets `ss -tnp | rg <kilo_pid>`; fds/logs under `~/.local/share/kilo/` only if needed.
   - note: `%CPU` from ps is a lifetime average — it decays during idle; judge activity from short-term change + pane state, not the average alone.
6. Persistent sampler (when asked to "monitor"):
   - interval 5s unless user specifies otherwise; state interval, pid, log path in report
   - one line per sample, ISO-8601 timestamp with timezone: ts, pane_dead, pane_current_command, pane_title, pane_pid, kilo_pid (validated), kilo stat/cpu/mem/etime, normalised hash, line count, state keywords present
   - safe encoding only: unit-separator (`\037`) fields or JSON (`jo`/`jq`); never raw `|`/`,`-joined free text
   - normalised hash: strip spinner line, status-bar progress, and right-sidebar token/speed counters before hashing — raw hash changes every sample while busy and is useless alone
   - snapshot full pane only on normalised change; throttle/cap snapshots to avoid flooding (animated TUI otherwise writes one per sample)
   - keyword/state spotting per sample: `Permission required`, `esc interrupt`, `Thought`, `Goal paused`, `error`, `failed`, `blocked`, `approved`, `waiting`
   - bounded temporary runs: `MAX_SAMPLES`/`INTERVAL` env, clean `STOP` footer, fresh log/snap path per run (never overwrite a prior run); reference: `/tmp/kilo/monitor_tmux2.sh` (`.bak` = pre-fix version, rollback point)
7. Cross-check siblings: list all panes on the server for contrast (busy vs paused vs waiting); map each pane title → its task; track context % per agent separately.

## Diagnosis protocol — stall, wait, or crash?

- List 5–7 plausible causes first, then distil to 1–2 likeliest with evidence; do not jump to "crashed/stuck".
- Permission required visible + frozen normalised pane → waiting for user approval, not a stall. Report prompt text and elapsed wait.
- Frozen pane + `esc interrupt` + ESTAB gateway sockets → model/network latency (thinking/generating), not death.
- Tool spinner + a live child shell under kilo → tool executing; name the command from the pane.
- `pane_dead=1`, or current_command back to shell/`-bash` with no kilo child → agent exited/crashed; check scrollback tail and kilo log tail for the error.
- Context approaching limit (sidebar %, e.g. ≥75–80%, or `Goal paused`) → exhaustion risk: report early, suggest wrap-up/new session/compact; do not let agent run to failure silently.
- Keyword hits alone are unreliable: supervisor's own echoed commands appear in the pane when self-supervised (false `error` hits) — exclude own command text, verify in snapshots/log.
- Corroborate with at least two signals (pane text + process state, or hash + socket/cpu delta) before declaring stall/error.

## Safety and intervention

- Read-only by default: `list-panes`, `capture-pane`, `ps`, `ss`, log tail, reads.
- Never without explicit user confirmation: `send-keys` into a managed pane, approving/rejecting a permission prompt, Ctrl-C/`esc` interrupt, kill/kill-session/kill-pane, restart, resize, or injecting a new prompt into another agent.
- Explicitly ask user to confirm diagnosis before applying a fix/intervention; state the exact action proposed.
- Report every approval/intervention that was authorised, with timestamp.
- Stopping a monitor: record background job id/pid and log/snapshot paths; tell user how it stops; do not leave orphan sampling loops unstated.
- Secrets: never print env values, tokens, or key material into logs/reports; redact if captured accidentally.
- Home/root cwd: flag the access risk; recommend opening the specific project folder instead.

## Reporting format (supervisor → user)

- English, concise bullets (per Rules), evidence-first. Sections:
  - target identity (session:pane, dead/cmd/title/pids, own-pane == target? yes/no)
  - health: process stat, CPU/MEM, context %, network, log warnings
  - timeline: active / frozen / permission-wait periods with timestamps and durations
  - anomalies: errors, pending/queued input text, goal-paused/context risk
  - diagnosis: hypotheses considered → likeliest 1–2, confirmed vs ruled out
  - artifacts: sampler script, log path, snapshot dir, monitor pid, sample count
  - next step: confirmation requested before any intervention
- Include concrete evidence: snapshot filenames, log line counts, short pane quotes — not vague summaries.
- Cadence: baseline report, then report on material change only (normalised content change, permission prompt appears/resolves, dead/cmd change, error, context threshold, pending input). No spam per raw sample.

## Managing multiple agents

- Inventory first: every session:pane, title-as-task, pid, state (busy / thinking / tool-running / permission-wait / idle / goal-paused).
- Do not assign the same task to two agents; hand over via short summary + snapshot/log path so a successor need not re-observe from zero.
- Prefer coordination tools (board/task) over typing into another agent's pane; tmux `send-keys` injection is last resort, confirmation-gated.
- Respect `Goal paused` and waiting-for-user states; do not interrupt a paused/waiting agent unless authorised.
- Per-agent context budgets differ: a 79%-context agent needs wrap-up sooner than a 12%-context agent — plan rotation accordingly.

## Human manners in a managed pane

- Queue-ahead typing: human types the next prompt while agent busy (bottom input box shows draft before submission). Treat as pending input — report short quote + time, act only after actual submission.
- Human is the permission approver, attention split: `Permission required` waits (observed ~90s) can co-occur with queue-ahead typing. Never auto-approve; measure and report wait duration, permission state first.
- `^C` pivots: human interrupts a tool/agent (`^C` in scrollback, e.g. mimo → Kilo) and switches approach. `^C`/cmd transition ≠ current agent crash — verify `pane_dead`/current kilo child before diagnosing.
- Quick trust clicks: home-directory warnings accepted readily. Flag home-cwd risk once per baseline/report; do not repeatedly block on it.
- Terse, imperative, rule-style prompts: human expects inference ("other things you guess necessary") and mode/title switches mid-task (debug→code→plan). Restate extracted rules and guessed-necessary items explicitly; re-derive pane fields every sample, never cache them.
- Parallel juggling: human runs many panes/sessions at once and may be idle in this pane while active elsewhere (no pending input, no permission prompt). Absence of human activity here ≠ frontend/other-pane inactivity.
- Same-session reuse inflates context: sequential tasks in one pane grew context ~12% → 46% in one supervision chain. Track growth rate, flag ≥75–80% early, suggest fresh session/rotation.
- Sampler self-reference: a monitor launched via the supervised agent's own tool shell appears as its `tool_child` (and its text pollutes keyword/error detection). Exclude own sampler PID/strings from `tool_child`/`error` flags; `tool_child == sampler` alone means model-wait, not tool execution.

## Maintaining this file

- Location: `AGENTS.md` in current working dir ("here") unless user names another project path.
- Check existence/content first; preserve existing rules; extend by heading; dedupe on each addition.
- Date-stamp foundations from dated observations; revise when Kilo/tmux behaviour changes (new dialogs, title formats, indicators).
- Record sampler/monitor bugs as lessons here (e.g. delimiter collision) so the next supervisor does not repeat them.
- Keep entries as short bullet fragments under clear headings; no long prose paragraphs.

## Mandatory delegation — tmux agent discovery (2026-12-19)

- Before executing any task across tmux targets `1:0.1`–`1:0.5`, run `ManualTmuxDiscoveryAdapter.discover()` and confirm pane state (idle / active / waiting_approval / unavailable).
- Assign work only to idle, available panes. Never interrupt active or waiting_approval panes.
- Record every assignment on the shared board (`board_post`) with target, task ID, and timestamp.
- Never assume completion; verify via gate tests + git diff + WBS matrix before marking done.
- If no pane is available, the coordinator may execute the task directly after posting `ASK` to ALL and receiving no delegate response.
- Keep discovery config temporary and isolated behind `ManualTmuxDiscoveryAdapter`; automatic discovery can replace it later without changing orchestration logic.
