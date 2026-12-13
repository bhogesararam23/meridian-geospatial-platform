"""Verify a replication plan against local CAS presence (no remote copy).

Given ``plan_replication`` output and a local ArchiveStore root, confirm
which transfer digests already exist locally. Does not fetch or publish
bytes to remote sites.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

from meridian.archive.store import ArchiveStore


def verify_local_presence(
        plan: Mapping,
        *,
        archive_root: str | Path,
        site_id: str | None = None,
) -> dict:
    """Check digests needed by ``site_id`` (or all transfers) against CAS."""
    store = ArchiveStore(archive_root)
    transfers = list(plan.get("transfers") or [])
    if site_id is not None:
        transfers = [
            t for t in transfers
            if isinstance(t, Mapping) and t.get("to_site") == site_id
        ]
    present, missing, invalid = [], [], []
    for t in transfers:
        if not isinstance(t, Mapping):
            invalid.append({"error": "bad_transfer_row"})
            continue
        dig = str(t.get("digest") or "").lower()
        if dig.startswith("sha256:"):
            dig = dig[7:]
        if len(dig) != 64:
            invalid.append({"digest": dig, "error": "bad_digest"})
            continue
        row = {
            "digest": dig,
            "from_site": t.get("from_site"),
            "to_site": t.get("to_site"),
        }
        if store.has(dig):
            present.append(row)
        else:
            missing.append(row)
    return {
        "ok": True,
        "archive_root": str(Path(archive_root)),
        "site_id": site_id,
        "checked": len(present) + len(missing) + len(invalid),
        "present_count": len(present),
        "missing_count": len(missing),
        "invalid_count": len(invalid),
        "present": present,
        "missing": missing,
        "invalid": invalid,
        "note": (
            "Local CAS presence check only — does not copy blobs to remote "
            "replicas and does not invent digests."
        ),
    }
