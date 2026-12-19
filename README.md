# tmux-supervisor — Kilo CLI Supervisor Handover & Agent Recovery

Portable repo for multiagent supervision, agent failure recovery, and
cross-provider handoff. Works with any Kilo CLI deployment.

## Contents

- `AGENTS.md` — supervisor/monitoring rules + rule-capture duty
- `HANDOVER.md` — successor startup, artifact map, allowlist review, gated actions
- `packages/recovery/` — Agent Failure Recovery & Cross-Provider Handoff:
  - `adapter.py` — Provider adapter contract + capability model
  - `checkpoint.py` — Durable, append-only, immutable task checkpoints
  - `failure.py` — Failure detection (crash/timeout/quota/provider-error/interrupt)
  - `lease.py` — Concurrency lease for task branches
  - `recovery.py` — Recovery manager (inspect tree, compare HEAD, resume)
  - `handoff.py` — Handoff/reassignment workflow
  - `tmux_discovery.py` — Manual tmux agent discovery adapter
  - `recovery_cli.py` — CLI entrypoint
- `gate_qa_tests.py` — 15-test Multiagent Verification Gate QA suite
- `tests/test_recovery.py` — 11 automated recovery tests (all 8 scenarios)
- `blackbox-tests/` — Example Playwright blackbox tests (generic template)
- `docs/adr/004-agent-recovery-cross-provider-handoff.md` — ADR-004 architecture
- `.env.example` — Environment configuration template

## Quick Start

```bash
# 1. Clone
git clone https://github.com/rivassh/supervisor.git
cd supervisor

# 2. Configure environment (copy and edit)
cp .env.example .env
# Edit .env to set TASKS_FILE, BLACKBOX_DIR, STAGE_URL for your project

# 3. Source environment
set -a && . .env && set +a

# 4. Run gate tests
python3 gate_qa_tests.py

# 5. Run recovery tests
python3 tests/test_recovery.py

# 6. Run tmux agent discovery (if you have tmux panes with agents)
export AGENT_DISCOVERY_MODE=manual
export AGENT_TMUX_TARGETS="1:0.1,1:0.2,1:0.3"
python3 -c "
from packages.recovery.tmux_discovery import ManualTmuxDiscoveryAdapter
print(ManualTmuxDiscoveryAdapter().report())
"
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `TASKS_FILE` | `<repo>/state/tasks.json` | Path to your task state JSON |
| `BLACKBOX_DIR` | `<repo>/blackbox-tests` | Path to blackbox test directory |
| `MULTIAGENT_DIR` | `<repo>` | Path to your multiagent project root |
| `STAGE_URL` | `http://localhost:3000` | Stage/deployment URL for gate tests |
| `BASE_URL` | `http://localhost:3000` | Base URL for blackbox tests |
| `AGENT_DISCOVERY_MODE` | — | Set to `manual` to enable tmux discovery |
| `AGENT_TMUX_TARGETS` | — | Comma-separated tmux pane targets |

## Safety

Read-only by default for supervisor agents. No `send-keys`, permission
approval, kill/restart, or prompt injection into managed panes without
explicit user confirmation (see `AGENTS.md`).
