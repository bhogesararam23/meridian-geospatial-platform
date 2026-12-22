"""Artifact replication planning for content-addressed blobs.

Plans which digests must be present at which regional replica roots.
Does not copy bytes and does not invent CAS contents — callers supply
digest inventories per site.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_replication(
        *,
        required_digests: Sequence[str],
        site_inventories: Mapping[str, Sequence[str]],
        primary_site: str | None = None,
) -> dict:
    """Compute missing digests per site for a required set.

    ``site_inventories`` maps site_id → list of sha256 hex digests known
    present. Digests are normalized to lowercase hex; invalid entries
    are skipped (reported).
    """
    required: list[str] = []
    bad_required = 0
    seen_req: set[str] = set()
    for d in required_digests:
        h = _norm_digest(d)
        if h is None:
            bad_required += 1
            continue
        if h not in seen_req:
            seen_req.add(h)
            required.append(h)

    sites = {}
    for site, inv in site_inventories.items():
        present: set[str] = set()
        bad = 0
        for d in inv or []:
            h = _norm_digest(d)
            if h is None:
                bad += 1
                continue
            present.add(h)
        missing = [h for h in required if h not in present]
        sites[str(site)] = {
            "present_count": len(present),
            "missing_count": len(missing),
            "missing": missing,
            "skipped_invalid": bad,
            "complete": len(missing) == 0,
        }

    complete_sites = [s for s, v in sites.items() if v["complete"]]
    incomplete = [s for s, v in sites.items() if not v["complete"]]
    source = primary_site if primary_site in sites else (
        complete_sites[0] if complete_sites else None
    )
    transfers = []
    if source is not None:
        for site in incomplete:
            for dig in sites[site]["missing"]:
                transfers.append({
                    "digest": dig,
                    "from_site": source,
                    "to_site": site,
                })

    return {
        "ok": True,
        "required_count": len(required),
        "bad_required": bad_required,
        "site_count": len(sites),
        "complete_sites": sorted(complete_sites),
        "incomplete_sites": sorted(incomplete),
        "source_site": source,
        "transfer_count": len(transfers),
        "transfers": transfers,
        "sites": sites,
        "note": (
            "Replication plan only — does not copy blobs; digests must "
            "already exist in the content-addressed archive."
        ),
    }


def _norm_digest(value: object) -> str | None:
    if value is None:
        return None
    s = str(value).strip().lower()
    if s.startswith("sha256:"):
        s = s[7:]
    if len(s) != 64:
        return None
    if any(c not in "0123456789abcdef" for c in s):
        return None
    return s
