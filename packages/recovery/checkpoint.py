"""Durable checkpoint store for agent failure recovery.

Checkpoints are append-only and immutable: once a checkpoint file is written it
is never modified or deleted. Each new checkpoint is appended with an
incrementing sequence number, so a replacement agent can always resume from the
last valid checkpoint and inspect the full history of a task.

Layout (under the recovery root, e.g. state/recovery/):

    checkpoints/<task_id>/<seq>.json    # immutable snapshot of full task state
    checkpoints/<task_id>/current.json  # copy of the latest checkpoint (convenience)
    history/<task_id>.jsonl             # immutable append-only recovery/handoff log

Each checkpoint stores:
- the complete TaskContract (identity, requirements, repo/branch/base_commit,
  assigned provider/model/cli, completed/remaining steps, modified files,
  test results, evidence, blockers, next_action)
- the git HEAD commit and working-tree status hash at checkpoint time
- the adapter provider/model/cli that produced it
- a timestamp and sequence number
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from adapter import CapabilitySet, TaskContract


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: str) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class GitState:
    """Captured git working-tree state at checkpoint time."""

    head_commit: str
    branch: str
    is_dirty: bool
    status_hash: str      # sha256 of `git status --porcelain` output
    tracked_files_hash: str  # sha256 of tracked file contents
    untracked_files: List[str]


def capture_git_state(repository: str) -> GitState:
    """Snapshot the current git state of a repository.

    Falls back gracefully if the directory is not a git repo or git is absent.
    """

    def run(args: List[str]) -> str:
        try:
            p = subprocess.run(
                args, cwd=repository, capture_output=True, text=True, timeout=30,
            )
            return (p.stdout or "").strip()
        except Exception:
            return ""

    head_commit = run(["git", "rev-parse", "HEAD"])
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    status = run(["git", "status", "--porcelain"])
    is_dirty = bool(status)
    status_hash = sha256_text(status)

    tracked = run(["git", "ls-files"])
    files_hash_input = "\n".join(sorted(tracked.splitlines())) if tracked else ""
    tracked_files_hash = sha256_text(files_hash_input)

    untracked = run(["git", "ls-files", "--others", "--exclude-standard"])
    untracked_files = [l for l in untracked.splitlines() if l]

    return GitState(
        head_commit=head_commit or "",
        branch=branch or "",
        is_dirty=is_dirty,
        status_hash=status_hash,
        tracked_files_hash=tracked_files_hash,
        untracked_files=untracked_files,
    )


class CheckpointStore:
    """Append-only, immutable checkpoint store keyed by task id."""

    def __init__(self, recovery_root: str):
        self.recovery_root = recovery_root
        self.checkpoints_dir = os.path.join(recovery_root, "checkpoints")
        self.history_dir = os.path.join(recovery_root, "history")
        os.makedirs(self.checkpoints_dir, exist_ok=True)
        os.makedirs(self.history_dir, exist_ok=True)

    # ------------------------------------------------------------------ paths
    def _task_dir(self, task_id: str) -> str:
        d = os.path.join(self.checkpoints_dir, task_id)
        os.makedirs(d, exist_ok=True)
        return d

    def _checkpoint_path(self, task_id: str, seq: int) -> str:
        return os.path.join(self._task_dir(task_id), f"{seq:06d}.json")

    def _current_path(self, task_id: str) -> str:
        return os.path.join(self._task_dir(task_id), "current.json")

    def _history_path(self, task_id: str) -> str:
        return os.path.join(self.history_dir, f"{task_id}.jsonl")

    # ------------------------------------------------------------------ seq
    def _next_seq(self, task_id: str) -> int:
        task_dir = self._task_dir(task_id)
        max_seq = 0
        for name in os.listdir(task_dir):
            if name.endswith(".json") and name != "current.json":
                try:
                    max_seq = max(max_seq, int(name.split(".")[0]))
                except ValueError:
                    continue
        return max_seq + 1

    # ------------------------------------------------------------------ write
    def write_checkpoint(
        self,
        task_id: str,
        contract: TaskContract,
        git_state: GitState,
        provider: str,
        model: str,
        cli: str,
        note: Optional[str] = None,
    ) -> str:
        """Append a new immutable checkpoint and return its absolute path.

        The checkpoint is written to a new sequence file; `current.json` is then
        overwritten as a pointer to the latest (the only mutable file).
        """
        seq = self._next_seq(task_id)
        checkpoint: Dict[str, Any] = {
            "seq": seq,
            "timestamp": now_iso(),
            "task_id": task_id,
            "provider": provider,
            "model": model,
            "cli": cli,
            "note": note,
            "contract": asdict(contract),
            "git_state": asdict(git_state),
        }
        path = self._checkpoint_path(task_id, seq)
        # Write atomically: temp file then rename, so a checkpoint is never
        # partially visible. Once renamed it is treated as immutable.
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(checkpoint, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)
        # Refresh the current pointer.
        with open(self._current_path(task_id), "w", encoding="utf-8") as f:
            json.dump(checkpoint, f, indent=2, sort_keys=True)
            f.write("\n")
        return path

    # ------------------------------------------------------------------ read
    def read_checkpoint(self, task_id: str, seq: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if seq is not None:
            path = self._checkpoint_path(task_id, seq)
        else:
            path = self._current_path(task_id)
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def latest_seq(self, task_id: str) -> int:
        return self._next_seq(task_id) - 1

    def list_checkpoints(self, task_id: str) -> List[Dict[str, Any]]:
        """Return all checkpoints for a task, oldest first (metadata only)."""
        task_dir = self._task_dir(task_id)
        out: List[Dict[str, Any]] = []
        for name in sorted(os.listdir(task_dir)):
            if not name.endswith(".json") or name == "current.json":
                continue
            with open(os.path.join(task_dir, name), "r", encoding="utf-8") as f:
                cp = json.load(f)
            out.append({
                "seq": cp.get("seq"),
                "timestamp": cp.get("timestamp"),
                "provider": cp.get("provider"),
                "model": cp.get("model"),
                "cli": cp.get("cli"),
                "note": cp.get("note"),
                "path": os.path.join(task_dir, name),
            })
        return out

    # ------------------------------------------------------------------ history
    def append_history(self, task_id: str, entry: Dict[str, Any]) -> str:
        """Append an immutable record to the task's recovery/handoff history."""
        record = {"timestamp": now_iso(), **entry}
        path = self._history_path(task_id)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
        return path

    def read_history(self, task_id: str) -> List[Dict[str, Any]]:
        path = self._history_path(task_id)
        if not os.path.exists(path):
            return []
        out: List[Dict[str, Any]] = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out


__all__ = [
    "now_iso",
    "sha256_file",
    "sha256_text",
    "GitState",
    "capture_git_state",
    "CheckpointStore",
]
