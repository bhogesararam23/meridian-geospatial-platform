"""Load / verify ADR-0018 partition_set catalogue entries.

Does not invent member digests. Resolves overlay + partition SHAs from
the routing catalogue and optionally checks CAS presence.
"""
from __future__ import annotations

from pathlib import Path
from collections.abc import Mapping

from . import catalogue


def resolve_partition_set(
        catalogue_path: str | Path,
        *,
        partition_set_sha256: str | None = None,
) -> dict | None:
    """Return the newest active partition_set entry, or one by digest."""
    if partition_set_sha256:
        entry = catalogue.find_by_sha(catalogue_path, partition_set_sha256)
        if entry is None or entry.get("kind") != "partition_set":
            return None
        if entry.get("retired"):
            return None
        return entry
    active = catalogue.list_active(catalogue_path, kind="partition_set")
    if not active:
        return None
    active.sort(key=lambda a: a.get("registered_at") or "", reverse=True)
    return active[0]


def member_digests(entry: Mapping) -> dict:
    """Extract overlay + partition member digests from a catalogue entry."""
    rec = entry.get("record") or {}
    overlay = (
        entry.get("overlay_sha256")
        or rec.get("overlay_sha256")
    )
    members = list(rec.get("partition_shas") or [])
    set_sha = (
        entry.get("partition_set_sha256")
        or rec.get("partition_set_sha256")
        or entry.get("sha256")
    )
    return {
        "partition_set_sha256": set_sha,
        "overlay_sha256": overlay,
        "partition_shas": members,
        "member_count": len(members),
    }


def verify_members_in_store(entry: Mapping, store) -> dict:
    """Check that overlay + partition digests exist in ``store``.

    ``store`` must expose ``has(sha256) -> bool`` (ArchiveStore / LocalStore).
    """
    dig = member_digests(entry)
    missing = []
    checked = []
    overlay = dig.get("overlay_sha256")
    if isinstance(overlay, str) and len(overlay) == 64:
        checked.append(overlay)
        if not store.has(overlay):
            missing.append(overlay)
    for sha in dig.get("partition_shas") or []:
        if not isinstance(sha, str) or len(sha) != 64:
            continue
        checked.append(sha)
        if not store.has(sha):
            missing.append(sha)
    return {
        "ok": len(missing) == 0 and len(checked) > 0,
        "checked": checked,
        "missing": missing,
        "member_count": dig["member_count"],
        "overlay_sha256": overlay,
        "partition_set_sha256": dig.get("partition_set_sha256"),
        "note": (
            "Presence only — does not load graphs or invent stitch costs"
        ),
    }


def stitch_readiness(
        catalogue_path: str | Path,
        store,
        *,
        partition_set_sha256: str | None = None,
) -> dict:
    """Resolve a partition_set and verify CAS members for stitch research.

    Does not invent overlay geometry or route costs. Reports whether
    digests required for ADR-0018 stitch experiments are present.
    """
    entry = resolve_partition_set(
        catalogue_path, partition_set_sha256=partition_set_sha256)
    if entry is None:
        return {
            "ok": False,
            "ready": False,
            "error": "no active partition_set in catalogue",
            "note": "Register a partition_set before stitch experiments",
        }
    dig = member_digests(entry)
    ver = verify_members_in_store(entry, store)
    ready = bool(
        ver.get("ok")
        and dig.get("overlay_sha256")
        and dig.get("member_count", 0) > 0
    )
    return {
        "ok": ver.get("ok"),
        "ready": ready,
        "entry_sha256": entry.get("sha256"),
        "digests": dig,
        "store": ver,
        "note": (
            "Research readiness for partitioned stitch — not a production "
            "router switch and not an MRGBIN02 proposal."
        ),
    }
