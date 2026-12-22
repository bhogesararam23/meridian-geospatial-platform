"""Artifact placement plans for geographic locality (CAS-aware).

Given region→worker assignments and per-region digest lists, plan which
digests should be present on which worker homes. Does not copy blobs.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .locality import plan_locality_assignments


def plan_artifact_placement(
        *,
        region_digests: Mapping[str, Sequence[str]],
        workers: Sequence[Mapping],
) -> dict:
    """Map digests to preferred workers via locality affinity.

    ``region_digests``: ``{region_id: [sha256, ...]}`` (caller-supplied).
    """
    region_ids = sorted(str(r) for r in region_digests.keys() if str(r))
    assign = plan_locality_assignments(
        region_ids=region_ids, workers=workers)
    by_worker: dict[str, list[dict]] = {}
    unplaced = []
    assigned = {
        a["region_id"]: a["worker_id"] for a in assign.get("assignments") or []
    }
    for rid, digests in region_digests.items():
        rid_s = str(rid)
        wid = assigned.get(rid_s)
        digs = []
        for d in digests or []:
            dig = str(d).removeprefix("sha256:").strip()
            if dig:
                digs.append(dig)
        if not wid:
            unplaced.append({"region_id": rid_s, "digests": digs})
            continue
        bucket = by_worker.setdefault(wid, [])
        for dig in digs:
            bucket.append({"region_id": rid_s, "digest": dig})
    return {
        "ok": True,
        "assignments": assign,
        "by_worker": {k: list(v) for k, v in by_worker.items()},
        "unplaced": unplaced,
        "unplaced_count": len(unplaced),
        "placed_digest_count": sum(len(v) for v in by_worker.values()),
        "executed": False,
        "note": (
            "Artifact locality plan only — does not replicate CAS blobs or "
            "start workers."
        ),
    }
