"""Incremental recompute scoped by artifact locality (offline).

Composes ``incremental.plan_incremental`` with
``artifact_locality.plan_artifact_placement`` so dirty regions stay near
their artifacts — without inventing dirty sets or copying blobs.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .incremental import plan_incremental
from .artifact_locality import plan_artifact_placement


def plan_incremental_locality(
        *,
        previous_region_ids: Sequence[str],
        dirty_region_ids: Sequence[str] | None = None,
        change_bbox: Sequence[float] | None = None,
        base_zoom: int | None = None,
        region_digests: Mapping[str, Sequence[str]] | None = None,
        workers: Sequence[Mapping] | None = None,
        max_regions: int = 4096,
        include_ancestors: bool = False,
) -> dict:
    """Plan incremental recompute with locality-aware artifact placement."""
    incr = plan_incremental(
        previous_region_ids=previous_region_ids,
        dirty_region_ids=dirty_region_ids,
        change_bbox=change_bbox,
        base_zoom=base_zoom,
        max_regions=max_regions,
        include_ancestors=include_ancestors,
    )
    locality = None
    if region_digests is not None and workers is not None:
        locality = plan_artifact_placement(
            region_digests=region_digests,
            workers=workers,
        )
    return {
        "ok": True,
        "incremental": incr,
        "locality": locality,
        "recompute_region_ids": list(incr.get("recompute") or incr.get("dirty") or []),
        "executed": False,
        "dirty_invented": False,
        "blobs_copied": False,
        "note": (
            "Incremental locality plan only — does not invent dirty regions "
            "beyond caller ids / bbox expansion, and does not copy remote "
            "blobs."
        ),
    }
