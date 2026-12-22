"""Schedule local-file Go publishes through AcquireScheduler.

Policy must already admit each dataset. This module only coordinates
leases / idempo / concurrency around ``go_worker.publish_local_file``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from collections.abc import Mapping, Sequence

from meridian.acquire.go_worker import publish_local_file, use_go_acquire
from meridian.acquire.leases import FileLeaseManager
from meridian.acquire.scheduler import AcquireScheduler


def schedule_local_publishes(
        tickets: Sequence[Mapping[str, Any]],
        *,
        archive_root: str | Path,
        lease_dir: str | Path,
        owner: str = "scheduled-go",
        idempo_path: str | Path | None = None,
        max_inflight: int = 2,
        lease_ttl_s: float = 300.0,
        rate_table: Mapping[str, Any] | None = None,
        require_go: bool = True,
) -> dict[str, Any]:
    """Publish local-file tickets via Go under the bounded scheduler.

    Each ticket needs ``dataset_id`` and ``source_path``. Returns the
    scheduler report. When ``require_go`` and Go opt-in is off, returns
    a skipped report without touching the archive.
    """
    if require_go and not use_go_acquire():
        return {
            "ok": False,
            "status": "go_not_enabled",
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
            "note": (
                "Set MERIDIAN_ACQUIRE_USE_GO and MERIDIAN_ACQUIRE_BIN; "
                "policy authorization remains in Python."
            ),
        }
    root = str(archive_root)

    def worker(ticket: Mapping[str, Any]) -> dict:
        return publish_local_file(
            dataset_id=str(ticket["dataset_id"]),
            source_path=str(ticket["source_path"]),
            archive_root=root,
            fetcher=str(ticket.get("fetcher") or "meridian/acquire/scheduled_go"),
        )

    sched = AcquireScheduler(
        FileLeaseManager(lease_dir, default_ttl_s=lease_ttl_s),
        owner=owner,
        max_inflight=max_inflight,
        idempo_path=idempo_path,
        rate_table=rate_table,
        lease_ttl_s=lease_ttl_s,
    )
    rep = sched.run(tickets, worker)
    rep["archive_root"] = root
    rep["go_enabled"] = use_go_acquire()
    return rep
