"""Temporary manual agent discovery backed by tmux targets.

Configuration (intended to be sourced from environment, kept temporary and
isolated behind this adapter):

    AGENT_DISCOVERY_MODE=manual
    AGENT_TMUX_TARGETS=1:0.1,1:0.2,1:0.3,1:0.4,1:0.5

Each target is a *candidate agent location*, not a confirmed identity. The
adapter inspects each pane's process, command line, working directory, and git
repository, and reports whether the pane is active, idle, waiting for approval,
or unavailable. It never interrupts or writes to any pane.

This adapter sits behind the provider-adapter contract so that automatic
discovery and IDE support can be implemented later without changing
orchestration logic.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from adapter import Capability, CapabilitySet, ProviderAdapter


def env_flag(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_list(name: str) -> List[str]:
    raw = env_flag(name)
    if not raw:
        return []
    return [t.strip() for t in raw.split(",") if t.strip()]


@dataclass
class PaneProcess:
    pane_pid: int          # tmux pane shell pid
    kilo_pid: Optional[int]  # kilo child pid (the agent)
    kilo_cmdline: str
    kilo_cwd: Optional[str]
    shell_cmd: str
    shell_cwd: str


@dataclass
class GitInfo:
    branch: Optional[str]
    is_dirty: bool
    modified: List[str] = field(default_factory=list)
    untracked: List[str] = field(default_factory=list)


@dataclass
class AgentDescriptor:
    """A confirmed-or-candidate agent discovered at a tmux target."""

    target: str            # e.g. "1:0.1"
    session: str
    window: str
    pane: str
    pane_dead: bool
    current_command: str   # tmux pane_current_command
    title: str             # pane title
    process: PaneProcess
    git: GitInfo
    provider: Optional[str]   # "kilo" when verifiable, else None
    model: Optional[str]      # version string when verifiable
    cli: Optional[str]        # "kilo"
    state: str                # active | idle | waiting_approval | unavailable
    available: bool           # True iff safe to assign a task
    reason: str               # human-readable state explanation
    capture_tail: str         # last few lines of pane capture (evidence)


def _run(args: List[str], timeout: int = 10) -> str:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return (p.stdout or "").strip()
    except Exception:
        return ""


def _tmux_panes(targets: List[str]) -> List[Dict[str, str]]:
    if not targets:
        return []
    fmt = (
        "#{session_name}:#{window_index}.#{pane_index}"
        "\t#{pane_dead}"
        "\t#{pane_current_command}"
        "\t#{pane_title}"
        "\t#{pane_pid}"
        "\t#{pane_current_path}"
    )
    out = _run(["tmux", "list-panes", "-a", "-F", fmt])
    panes: List[Dict[str, str]] = []
    target_set = set(targets)
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        ident = parts[0]
        if ident not in target_set:
            continue
        m = re.match(r"^(?P<session>\d+):(?P<window>\d+)\.(?P<pane>\d+)$", ident)
        panes.append({
            "ident": ident,
            "session": m.group("session") if m else "",
            "window": m.group("window") if m else "",
            "pane": m.group("pane") if m else "",
            "pane_dead": parts[1],
            "current_command": parts[2],
            "title": parts[3],
            "pane_pid": parts[4],
            "current_path": parts[5],
        })
    return panes


def _pane_capture(target: str, lines: int = 30) -> str:
    out = _run(["tmux", "capture-pane", "-t", target, "-p"])
    if not out:
        return ""
    return "\n".join(out.splitlines()[-lines:])


def _resolve_kilo_child(pane_pid: str) -> Optional[int]:
    """Return the kilo child pid of a pane shell, validated by cmdline."""
    try:
        out = _run(["pgrep", "-P", pane_pid])
    except Exception:
        return None
    for pid in out.split():
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmdline = f.read().decode("utf-8", "replace").replace("\x00", " ").strip()
        except OSError:
            continue
        if "kilo" in cmdline:
            return int(pid)
    return None


def _read_proc(cmdline_path: str) -> str:
    try:
        with open(cmdline_path, "rb") as f:
            return f.read().decode("utf-8", "replace").replace("\x00", " ").strip()
    except OSError:
        return ""


def _proc_cwd(pid: int) -> Optional[str]:
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None


def _inspect_process(pane: Dict[str, str]) -> PaneProcess:
    pane_pid = int(pane["pane_pid"])
    shell_cmd = _read_proc(f"/proc/{pane_pid}/cmdline")
    shell_cwd = _proc_cwd(pane_pid) or pane.get("current_path", "")
    kilo_pid = _resolve_kilo_child(pane["pane_pid"])
    kilo_cmdline = ""
    kilo_cwd = None
    if kilo_pid:
        kilo_cmdline = _read_proc(f"/proc/{kilo_pid}/cmdline")
        kilo_cwd = _proc_cwd(kilo_pid)
    return PaneProcess(
        pane_pid=pane_pid,
        kilo_pid=kilo_pid,
        kilo_cmdline=kilo_cmdline,
        kilo_cwd=kilo_cwd,
        shell_cmd=shell_cmd,
        shell_cwd=shell_cwd,
    )


def _inspect_git(cwd: Optional[str]) -> GitInfo:
    if not cwd or not os.path.isdir(os.path.join(cwd, ".git")):
        return GitInfo(branch=None, is_dirty=False)
    branch = _run(["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"])
    porcelain = _run(["git", "-C", cwd, "status", "--porcelain"])
    modified: List[str] = []
    untracked: List[str] = []
    for line in porcelain.splitlines():
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        xy, path = parts[0], parts[1]
        if xy == "??":
            untracked.append(path)
        else:
            modified.append(path)
    return GitInfo(
        branch=branch or None,
        is_dirty=bool(porcelain),
        modified=modified,
        untracked=untracked,
    )


def _detect_provider(cmdline: str, title: str, capture: str) -> Optional[str]:
    if "kilo" in cmdline.lower() or "kilo" in title.lower():
        return "kilo"
    return None


def _detect_model(cmdline: str, capture: str) -> Optional[str]:
    m = re.search(r"7\.\d+\.\d+", cmdline + " " + capture)
    return m.group(0) if m else None


def _classify_state(
    pane: Dict[str, str],
    process: PaneProcess,
    capture: str,
) -> tuple[str, bool, str]:
    """Return (state, available, reason). Never mutates the pane."""

    if pane["pane_dead"] == "1":
        return "unavailable", False, "pane is dead"

    if process.kilo_pid is None:
        return "unavailable", False, "no kilo agent process found"

    low = capture.lower()
    # Waiting for approval (permission gate).
    if "permission required" in low or "allow once" in low or "reject" in low:
        return "waiting_approval", False, "pane is at a permission gate"
    # Esc interrupt shown means the TUI is busy/interruptible.
    if "esc interrupt" in low:
        return "active", False, "agent is busy (esc interrupt shown)"
    # Spinner / Thought lines indicate active generation.
    if re.search(r"⠋|⠉|⠹|⠸|⠼|⠴|⠦|⠧|⠇|⠏", capture) or "thought:" in low:
        return "active", False, "agent is actively generating/tool-running"
    # At the input prompt => idle and available.
    if "ask anything..." in low:
        return "idle", True, "agent at prompt, available for work"
    return "idle", True, "pane responsive, no active work detected"


class ManualTmuxDiscoveryAdapter(ProviderAdapter):
    """Discovers candidate agents from static tmux targets (manual mode).

    Implements the ProviderAdapter contract minimally so it can be plugged into
    the orchestration layer. `execute` is intentionally unsupported: this
    adapter discovers and reports agents only; it never executes tasks or writes
    to panes.
    """

    def __init__(self, targets: Optional[List[str]] = None):
        self.mode = env_flag("AGENT_DISCOVERY_MODE", "manual")
        self.targets = targets or env_list("AGENT_TMUX_TARGETS")
        self._descriptors: Dict[str, AgentDescriptor] = {}

    @property
    def provider_name(self) -> str:
        return "tmux-manual-discovery"

    @property
    def model_name(self) -> str:
        return "manual"

    @property
    def cli_name(self) -> str:
        return "tmux"

    def capabilities(self) -> CapabilitySet:
        # Discovery adapter performs no execution; reports read-only capability.
        return CapabilitySet(
            capabilities=set(),
            max_context_tokens=0,
            supports_streaming=False,
            command_syntax="bash",
        )

    def health_check(self) -> bool:
        return bool(self.targets)

    def discover(self) -> List[AgentDescriptor]:
        """Inspect all configured tmux targets and return agent descriptors.

        Read-only: captures pane content and reads /proc, but never sends keys,
        never approves/rejects prompts, never kills or resizes panes.
        """
        self._descriptors = {}
        panes = _tmux_panes(self.targets)
        for pane in panes:
            target = pane["ident"]
            capture = _pane_capture(target)
            process = _inspect_process(pane)
            git = _inspect_git(process.kilo_cwd or process.shell_cwd)
            provider = _detect_provider(process.kilo_cmdline, pane["title"], capture)
            model = _detect_model(process.kilo_cmdline, capture)
            state, available, reason = _classify_state(pane, process, capture)
            self._descriptors[target] = AgentDescriptor(
                target=target,
                session=pane["session"],
                window=pane["window"],
                pane=pane["pane"],
                pane_dead=pane["pane_dead"] == "1",
                current_command=pane["current_command"],
                title=pane["title"],
                process=process,
                git=git,
                provider=provider,
                model=model,
                cli="kilo" if provider == "kilo" else None,
                state=state,
                available=available,
                reason=reason,
                capture_tail=capture,
            )
        return list(self._descriptors.values())

    def descriptor_for(self, target: str) -> Optional[AgentDescriptor]:
        if not self._descriptors:
            self.discover()
        return self._descriptors.get(target)

    def available_agents(self) -> List[AgentDescriptor]:
        return [d for d in self._descriptors.values() if d.available]

    # ProviderAdapter.execute is not supported by a discovery-only adapter.
    def execute(self, contract):  # type: ignore[override]
        raise NotImplementedError(
            "ManualTmuxDiscoveryAdapter discovers agents only; it cannot execute tasks."
        )

    def serialize_evidence(self, artifact):  # type: ignore[override]
        return dict(artifact)

    def report(self) -> str:
        """Human-readable discovery report."""
        lines = [
            f"AGENT_DISCOVERY_MODE={self.mode}",
            f"AGENT_TMUX_TARGETS={','.join(self.targets)}",
            f"discovered {len(self._descriptors)} candidate agent(s)",
            "",
        ]
        for d in self._descriptors.values():
            lines.append(f"--- {d.target} ({d.session}:{d.window}.{d.pane}) ---")
            lines.append(f"  state        : {d.state}")
            lines.append(f"  available    : {d.available}")
            lines.append(f"  reason       : {d.reason}")
            lines.append(f"  provider     : {d.provider} (cli={d.cli}, model={d.model})")
            lines.append(f"  process      : pid={d.process.kilo_pid} cmd='{d.process.kilo_cmdline}'")
            lines.append(f"  cwd          : {d.process.kilo_cwd or d.process.shell_cwd}")
            lines.append(f"  git branch   : {d.git.branch}")
            lines.append(f"  git dirty    : {d.git.is_dirty}")
            if d.git.modified:
                lines.append(f"  git modified : {', '.join(d.git.modified)}")
            if d.git.untracked:
                lines.append(f"  git untracked: {', '.join(d.git.untracked)}")
            lines.append(f"  pane cmd     : {d.current_command}")
            lines.append(f"  pane title   : {d.title}")
            lines.append("")
        return "\n".join(lines)


__all__ = [
    "env_flag",
    "env_list",
    "PaneProcess",
    "GitInfo",
    "AgentDescriptor",
    "_tmux_panes",
    "_pane_capture",
    "_resolve_kilo_child",
    "_inspect_process",
    "_inspect_git",
    "_classify_state",
    "ManualTmuxDiscoveryAdapter",
]
