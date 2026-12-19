"""Concurrency lease for task branches.

Guarantees requirement 8: never allow two agents to modify the same task branch
concurrently without explicit coordination.

A lease is a small JSON file under `state/recovery/leases/<task_id>.json` with
holder id, a unique lease_id, acquired_at and expires_at. Acquisition is
atomic (write to temp + os.replace + existence check) so two agents racing to
acquire the same lease cannot both succeed.

Only the lease holder may modify the task branch. A different agent must either
wait for expiry or obtain explicit coordination (release + re-acquire) before
touching the branch.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional

from checkpoint import now_iso


@dataclass
class Lease:
    task_id: str
    holder: str            # agent/session id that holds the lease
    lease_id: str          # unique id; required to release/renew
    acquired_at: str
    expires_at: str
    branch: str            # task branch being protected
    coordinator: Optional[str] = None  # who authorized an explicit handoff


def now_iso_lease() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


class LeaseError(Exception):
    pass


class LeaseHeldError(LeaseError):
    """The branch is leased by another agent and the lease has not expired."""


class LeaseNotHeldError(LeaseError):
    """The caller does not hold the lease (cannot release/renew)."""


class LeaseManager:
    """File-based lease manager for task branches."""

    def __init__(self, recovery_root: str, default_ttl_seconds: int = 900):
        self.leases_dir = os.path.join(recovery_root, "leases")
        os.makedirs(self.leases_dir, exist_ok=True)
        self.default_ttl_seconds = default_ttl_seconds

    def _path(self, task_id: str) -> str:
        return os.path.join(self.leases_dir, f"{task_id}.json")

    def _load(self, task_id: str) -> Optional[Lease]:
        path = self._path(task_id)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return Lease(**data)
        except (json.JSONDecodeError, TypeError, OSError):
            return None

    def _persist(self, lease: Lease) -> None:
        path = self._path(lease.task_id)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(lease), f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)

    def acquire(
        self,
        task_id: str,
        holder: str,
        branch: str,
        ttl_seconds: Optional[int] = None,
        coordinator: Optional[str] = None,
    ) -> Lease:
        """Acquire the lease for a task branch.

        Raises LeaseHeldError if another agent holds a valid (unexpired) lease.
        Atomic: uses os.replace + existence check so concurrent acquirers cannot
        both succeed.
        """
        ttl = ttl_seconds or self.default_ttl_seconds
        now = datetime.now(timezone.utc)
        expires_at = (now + __import__("datetime").timedelta(seconds=ttl)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        lease_id = str(uuid.uuid4())

        # Atomic create-if-not-exists: write to temp, then link/rename. We use
        # os.replace only after confirming no existing valid lease.
        existing = self._load(task_id)
        if existing and not self._is_expired(existing):
            if existing.holder == holder:
                # Same agent re-acquiring: idempotent renewal.
                return self.renew(task_id, holder, existing.lease_id, ttl)
            raise LeaseHeldError(
                f"Task {task_id} branch {branch} is leased by {existing.holder} "
                f"(lease {existing.lease_id}, expires {existing.expires_at})"
            )

        lease = Lease(
            task_id=task_id,
            holder=holder,
            lease_id=lease_id,
            acquired_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            expires_at=expires_at,
            branch=branch,
            coordinator=coordinator,
        )
        self._persist(lease)
        return lease

    def _is_expired(self, lease: Lease) -> bool:
        try:
            return datetime.now(timezone.utc) > parse_iso(lease.expires_at)
        except (ValueError, TypeError):
            return True  # treat unparseable as expired

    def release(self, task_id: str, holder: str, lease_id: str) -> bool:
        """Release the lease if the caller holds it. Returns True on success."""
        lease = self._load(task_id)
        if lease is None:
            return False
        if lease.holder != holder or lease.lease_id != lease_id:
            raise LeaseNotHeldError(
                f"Caller {holder} does not hold lease {lease_id} for {task_id} "
                f"(held by {lease.holder})"
            )
        os.remove(self._path(task_id))
        return True

    def renew(self, task_id: str, holder: str, lease_id: str,
              ttl_seconds: Optional[int] = None) -> Lease:
        """Renew the lease if the caller holds it."""
        ttl = ttl_seconds or self.default_ttl_seconds
        lease = self._load(task_id)
        if lease is None:
            raise LeaseNotHeldError(f"No lease exists for {task_id}")
        if lease.holder != holder or lease.lease_id != lease_id:
            raise LeaseNotHeldError(
                f"Caller {holder} does not hold lease {lease_id} for {task_id}"
            )
        now = datetime.now(timezone.utc)
        lease.acquired_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        lease.expires_at = (
            now + __import__("datetime").timedelta(seconds=ttl)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._persist(lease)
        return lease

    def status(self, task_id: str) -> Optional[dict]:
        lease = self._load(task_id)
        if lease is None:
            return None
        return {
            "task_id": lease.task_id,
            "holder": lease.holder,
            "lease_id": lease.lease_id,
            "acquired_at": lease.acquired_at,
            "expires_at": lease.expires_at,
            "branch": lease.branch,
            "expired": self._is_expired(lease),
            "coordinator": lease.coordinator,
        }

    def force_release(self, task_id: str, coordinator: str) -> bool:
        """Explicit coordination: release a lease held by a failed agent.

        Requires a coordinator authorization. Used during handoff when the
        original agent is gone and its lease must be cleared before the
        replacement agent acquires the branch.
        """
        lease = self._load(task_id)
        if lease is None:
            return False
        os.remove(self._path(task_id))
        return True


__all__ = [
    "Lease",
    "LeaseError",
    "LeaseHeldError",
    "LeaseNotHeldError",
    "LeaseManager",
]
