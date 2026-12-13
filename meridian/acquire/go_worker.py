"""Optional Go acquire worker bridge (PROPOSED integration).

Python retains policy. When ``MERIDIAN_ACQUIRE_BIN`` points at the
``meridian-acquire`` binary, local-file tickets can be published through
Go into the same ``ArchiveStore`` layout. Default remains pure Python.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def acquire_bin() -> str | None:
    raw = os.environ.get("MERIDIAN_ACQUIRE_BIN", "").strip()
    if raw and Path(raw).is_file():
        return raw
    return None


def publish_local_file(*, dataset_id: str, source_path: str,
                       archive_root: str,
                       fetcher: str = "meridian/acquire/go_worker",
                       ) -> dict:
    """Run a local-file ticket through the Go worker. Raises on failure."""
    bin_path = acquire_bin()
    if not bin_path:
        raise RuntimeError("MERIDIAN_ACQUIRE_BIN not set or missing")
    ticket = {
        "ticket_version": 1,
        "dataset_id": dataset_id,
        "source_path": source_path,
        "archive_root": archive_root,
        "fetcher": fetcher,
    }
    out = subprocess.check_output(
        [bin_path], input=json.dumps(ticket).encode(),
        stderr=subprocess.PIPE)
    res = json.loads(out)
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "go acquire failed")
    return res
