"""Incremental recomputation planning over XYZ regions.

Given a previous region set and a change set (dirty region ids or a
change bbox), decide which regions must be recomputed — without loading
global payloads into memory.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from .cross_region import regions_for_bbox
from .hierarchical_index import dirty_ancestors


def plan_incremental(
        *,
        previous_region_ids: Sequence[str],
        dirty_region_ids: Sequence[str] | None = None,
        change_bbox: Sequence[float] | None = None,
        base_zoom: int | None = None,
        max_regions: int = 4096,
        include_ancestors: bool = False,
) -> dict:
    """Return regions to recompute and regions that can be skipped.

    Prefer explicit ``dirty_region_ids``. When only a change bbox is
    provided, ``base_zoom`` is required to expand it to region ids.
    Optional ``include_ancestors`` expands dirty leaves to parent XYZ
    cells for pyramid invalidate — still never invents leaf dirtiness.
    """
    prev = {str(r) for r in previous_region_ids}
    dirty: set[str] = set()
    if dirty_region_ids:
        dirty |= {str(r) for r in dirty_region_ids}
    bbox_expand = None
    if change_bbox is not None:
        if base_zoom is None:
            raise ValueError("base_zoom required when change_bbox is set")
        if len(change_bbox) != 4:
            raise ValueError("change_bbox must be west,south,east,north")
        west, south, east, north = (float(x) for x in change_bbox)
        bbox_expand = regions_for_bbox(
            base_zoom=int(base_zoom),
            west=west, south=south, east=east, north=north,
            max_regions=max_regions,
        )
        dirty |= set(bbox_expand.get("region_ids") or [])
    ancestor_ids: list[str] = []
    if include_ancestors and dirty:
        anc = dirty_ancestors(sorted(dirty))
        ancestor_ids = list(anc.get("ancestors") or [])
        dirty |= set(ancestor_ids)
    # Only recompute intersection with previous plan, plus brand-new dirty
    # regions that fall inside the prior coverage union when listed.
    recompute = sorted(dirty & prev) if prev else sorted(dirty)
    # Newly dirty regions not in previous are also recomputed (coverage growth).
    growth = sorted(dirty - prev)
    skip = sorted(prev - dirty) if dirty else sorted(prev)
    return {
        "ok": True,
        "previous_count": len(prev),
        "dirty_count": len(dirty),
        "recompute": recompute,
        "recompute_count": len(recompute),
        "growth": growth,
        "growth_count": len(growth),
        "skip": skip,
        "skip_count": len(skip),
        "include_ancestors": bool(include_ancestors),
        "ancestor_count": len(ancestor_ids),
        "ancestors": ancestor_ids,
        "change_bbox_truncated": bool(
            bbox_expand and bbox_expand.get("truncated")),
        "note": (
            "Incremental plan only — does not execute encode/query and does "
            "not invent dirty regions beyond explicit ids / bbox expansion "
            "(plus optional ancestor expand)."
        ),
    }


def fingerprint_region_inputs(
        region_id: str,
        input_digests: Mapping[str, str] | Iterable[tuple[str, str]],
) -> dict:
    """Stable digest map for a region's input artifacts (caller-supplied).

    Digests must be provided by the caller (e.g. CAS sha256). This helper
    only sorts and validates shape — it does not hash file bytes.
    """
    if isinstance(input_digests, Mapping):
        items = [(str(k), str(v)) for k, v in input_digests.items()]
    else:
        items = [(str(k), str(v)) for k, v in input_digests]
    for k, v in items:
        if not k or not v:
            raise ValueError("input digests must be non-empty key/value pairs")
    items.sort(key=lambda kv: kv[0])
    return {
        "ok": True,
        "region_id": str(region_id),
        "inputs": [{"name": k, "digest": v} for k, v in items],
        "input_count": len(items),
        "note": "Caller-supplied digests only — not a content hasher",
    }
