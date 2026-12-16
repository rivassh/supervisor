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

## Continuation v3 — 2026-12-15 ~19:52Z (resumed ses_d85f1042dffe6jVoe6oG2GiLZ2 in successor session 1)
- Rotation done: tmux `2:0.0` is now idle ssh/bash (`/home/hamid`), no Kilo — old supervisor retired. Successor is tmux session `1` (`1:0.0` bash `ai`, `1:0.1` Kilo = this agent, `path=/home/hamid/tmux-supervisor`). Own pane != target: external supervision, no self-pollution.
- Phase 1/2 parallel split is DONE, not pending: `multiagent/state/sima/tasks.json` shows task-wbs-026–035, 040–045 all `DONE` (sima @4a1b81c bundles 030–035). Previous session's `parallel_phase` metadata: **not found** in any `multiagent*/state/sima/tasks.json` (likely lost to autostash/HEAD reset noted in team_log) — work itself landed, metadata did not. `lessons/multiagent-dedup/AGENTS.md` exists, untracked in git.
- Remaining wbs: 070/071/072/073 `TODO` in tasks.json, 074 `IN_PROGRESS` (assignee ses_d12648755…, blocked on client ProcessMaker credentials — do not assign).
- BUT 070–073 are already assigned + active in session 0 (recreated 20:45): `0:0.1`=070 E2E (kilo 333840, live tool child `git fetch`+ssh, 51s old at last check), `0:0.2`=071 security (333797, editing `multiagent2/projects/sima/docs/security-tests-task-wbs-071.md` @19:52Z), `0:0.3`=072 SSE/load (333994), `0:0.4`=073 deploy/docs (333900). `0:0.0` observer (333679) `Goal paused`, 42%.
- **Concurrent supervisor warning**: opencode.log @19:52:59Z shows another session (ses_d91182b9…) issuing `tmux send-keys -t 0:0.1` (gitops claim YOUR_ID=ses_d8b0d832… → commit → push origin develop → status NEEDS_QA). This successor agent sent **nothing**. Injecting prompts from here would duplicate that supervisor — do not, until user confirms single-supervisor ownership.
- Claim protocol not followed for 070–073: tasks.json unassigned, `leases.json` empty in multiagent (all 4 worktrees identical TODO) — work is happening in `multiagent*/projects/sima` worktrees without central claim. Duplicate risk remains until claims recorded.
- Narrow-pane hazard (new): session 0 panes 0.1–0.4 are 15–16 cols wide — `capture-pane` output unreadable/garbled; supervision must use titles + process/log evidence, or user-confirmed zoom/resize (resize is confirmation-gated).
- Anomaly: `Failed to execute statement` ERRORs @19:53:07Z in 071 session (ses_d853c8e6…) and the other supervisor (ses_d91182b9…) — both processes still alive after; treat as transient DB error, recheck if repeats.
- Dependencies: 071/072 depend on 070, 073 on 071+072 — all four running in parallel is a deliberate mock/parallel-dev split **only if** prompts say so; unreadable panes prevent verifying. User to confirm intent.
- Next gate (user): (1) confirm who owns session-0 coordination — this agent stands down to observer until then; (2) confirm widening/zooming 0:0.1–0:0.4 for readable supervision; (3) confirm 070→071/072→073 dependency intent.

## Continuation v4 — 2026-12-16 06:23Z (user: "continue")
- Session-0 supervisor (ses_d91182b9…, pane 0:0.0, 55% ctx) owned coordination throughout — this agent only observed, injected nothing. No duplicate prompts sent.
- **task-wbs series complete**: 070 DONE, 071 DONE, 072 DONE, 073 DONE (review claimed 06:23:28Z → IN_REVIEW → DONE 06:23:42Z, lease released, verified stable). Commits: 070 `c51fdb0` (multiagent4), 071 `735e202` (multiagent2), 073 `becf5c5` (multiagent).
- Role-separation caveat: 072/073 reviewer == qa_engineer (ses_d91182b9…) — deviation already noted in team_log precedents; flag if strict independent review is required retroactively.
- Open anomaly: 072 worktree `multiagent3/projects/sima` dirty/uncommitted (`M CHANGELOG.md, M app/Console/Kernel.php, ?? Dockerfile, ?? tests/Load/`) despite status DONE; no explicit 072 commit found there. Owner to commit/verify — supervisor did not touch worker worktrees.
- Remaining wbs: 074 `IN_PROGRESS` (ses_d12648755…), blocked on client-provided ProcessMaker credentials — cannot progress without client input. All session-0 kilos idle-after-work (no tool children, ~1% CPU lifetime), elapsed ~13h, no permission freezes seen. Repeated `models.dev` fetch timeouts overnight in all runs — background only, gateway unaffected.
- Non-wbs backlog unchanged (outside this chain): TASK-051 NEEDS_QA, several NEEDS_REVIEW (108/110/133/138/208/209), TASK-139 REVISE, TASK-210 NEEDS_QA, TASK-112–129/214 TODO.

## Continuation v5 — 2026-12-16 07:02–07:30Z (user: "do whatever you judge right" + "continue")
- **074 DONE** (was IN_PROGRESS in v4): commit `172ccbb` in `multiagent/projects/sima` (develop) — `docs/processmaker-config.md` + `tests/Unit/ProcessMakerV4AdapterTest.php` (18 tests passing). Client credentials still required to *enable* integration (`PROCESSMAKER_ENABLED=true` + end-to-end verify); reopen only then. Attempts=3, reviewer ses_d91182b9…
- **Triple-supervisor situation — do not inject into session 0**: (a) `0:0.0` ses_d91182b9… live coordinator (turns @07:01Z and 07:30:02Z, capturing panes); (b) `1:0.0` Kilo 988925 in ask mode, idle after advising user (29% ctx) — its advice is partly stale (029–035 already DONE); (c) this agent `1:0.1`, observer. Any send-keys from (c) now would duplicate (a). User "continue" prompts appear to be reaching multiple supervisors simultaneously.
- **072 handoff (exact, for owner pane 0:0.3 / supervisor (a) to execute — NOT done by (c) to avoid index race in a live-coordinated worktree)**: deliverable exists only uncommitted in `/home/hamid/multiagent3/projects/sima` on **wrong branch `task/task-wbs-013`** (HEAD 2bdbc30): `tests/Load/{MockLlmClient,SseLoadTest,QueueLoadTest}.php`, `Dockerfile` (92 lines), `app/Console/Kernel.php` (+1/-1), `CHANGELOG.md` (+2). No 072 commit in any worktree log. Fix: cherry-pick/commit these 5 paths onto `develop` (or `task/task-wbs-072`), run Load tests, push, record SHA in team_log. Suggested owner prompt: "Commit your uncommitted 072 load-test deliverable (tests/Load/, Dockerfile, Kernel.php, CHANGELOG.md) from multiagent3 onto develop — do not commit on task-wbs-013. Validated `gitops.sh claim task-wbs-072` first, report SHA."
- **Next task ready, not assigned by (c)**: TASK-139 `REVISE` — "Tests: ReasoningGuard unit + feature CoT fallback + max_tokens", author ses_ded2ed29…, depends TASK-138. QA verdict in last_error: unit 16/16 PASS, max_tokens PASS, CoT-fallback feature FAIL — fix `completeWithTools()` missing CoT-without-tool_calls recovery (mirror `complete()` lines 676-698). Scope `sima-dev` branch `bugfix/post-release-2.0.0` per summary. Suggested prompt for a single-owner supervisor: "Claim TASK-139 via gitops.sh, implement CoT recovery in completeWithTools() mirroring complete(), rerun ReasoningGuard + feature tests, report."
- This repo committed at v5 (AGENTS lessons + HANDOVER v3–v5 + `lessons/multiagent-dedup/AGENTS.md`).

## Continuation v6 — 2026-12-16 09:28Z (user: stage ProcessMaker down, flow bug)
- **Diagnosis (confirmed in code)**: (A) PM never provisioned on stage — no PM service in any compose file, no `PROCESSMAKER` in stage scripts, config default pointed at dead dev host `10.1.14.95:83` vs `.env` `processmaker-app:80`, and docs referenced a nonexistent `processmaker:health-check` command. (B) Gate bypass — adapter tests `Http::fake`, config test asserts `enabled=false`, and Phase 3.5 repeatedly recorded `stage_verified_at=null` (deferred to TASK-214) while tasks still went `DONE`; adapter failures are swallowed (`pm4_sync_status=failed`) so app looked healthy with PM down.
- **Fix applied + pushed** (`multiagent/projects/sima` develop, `c96cf0f` → origin): new `processmaker:health-check [--strict]` command (real probe, secret-free config report, non-zero exit on unreachable/auth/config gaps), removed hard-coded dead-host `base_url` default, aligned `.env.example`/`docs/processmaker-config.md`, wired Test 6 into `scripts/stage-test.sh` (strict for PM tasks `task-wbs-002/074`/any `*processmaker*`, warn-only otherwise), updated `ProcessMakerConfigTest`. Tests: health+config 8/8, adapter 18/18. User is manually deploying PM4 on stage 10.1.170.43 in parallel — stage env must set `PROCESSMAKER_BASE_URL=http://10.1.170.43:<PM_PORT>` + token/process IDs, verify with `processmaker:health-check --strict`, then `PROCESSMAKER_ENABLED=true`.
- **Fix 3 draft — TASK-214 amendment (NOT applied to tasks.json; paste via gitops claim by TASK-214 owner)**: "Amendment 2026-12-16 (PM stage incident): (1) Stage topology must include a ProcessMaker service definition (compose or documented external PM4 at 10.1.170.43) so stage deploy provisions/verifies it. (2) Gate rule: a task with external-service surface (ProcessMaker, JobVision, LLM) may not transition to DONE with `stage_verified_at=null` unless `stage_waiver` records reason + owner + expiry; PM tasks additionally require `processmaker:health-check --strict` evidence captured in stage_evidence. (3) Retro-check: task-wbs-002/061/074 stage evidence backfilled once PM4 is deployed on stage."
- 072 handoff and TASK-139 status unchanged from v5 (still with live session-0 supervisor).
