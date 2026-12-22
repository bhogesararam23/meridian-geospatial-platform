"""Geographic artifact replication planning (offline).

Plans replica placement by region locality without inventing replica
health or activating publication.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_artifact_replication(
        *,
        artifacts: Sequence[Mapping],
        replica_regions: Sequence[str],
        max_replicas_per_artifact: int = 2,
) -> dict:
    """Assign each artifact to up to N replica regions.

    Prefer replicas whose region_id differs from the artifact's source
    region when both are known.
    """
    if max_replicas_per_artifact < 1:
        raise ValueError("max_replicas_per_artifact must be >= 1")
    replicas = [str(r).strip() for r in replica_regions if str(r).strip()]
    if not replicas:
        raise ValueError("replica_regions must be non-empty")

    plans = []
    for art in artifacts:
        aid = str(art.get("artifact_id") or "").strip()
        if not aid:
            continue
        source = str(art.get("region_id") or "").strip() or None
        chosen: list = []
        for rid in replicas:
            if len(chosen) >= max_replicas_per_artifact:
                break
            if source and rid == source and len(replicas) > 1:
                continue
            chosen.append(rid)
        # Fill remaining slots if we skipped the source region.
        if len(chosen) < max_replicas_per_artifact:
            for rid in replicas:
                if len(chosen) >= max_replicas_per_artifact:
                    break
                if rid not in chosen:
                    chosen.append(rid)
        plans.append({
            "artifact_id": aid,
            "source_region_id": source,
            "replica_region_ids": chosen,
            "replica_count": len(chosen),
            "content_addressed": bool(art.get("content_addressed")),
            "activated": False,
        })
    return {
        "ok": True,
        "plans": plans,
        "plan_count": len(plans),
        "max_replicas_per_artifact": max_replicas_per_artifact,
        "activated": False,
        "health_invented": False,
        "note": (
            "Replication plan only — does not invent replica health or "
            "activate publication."
        ),
    }
