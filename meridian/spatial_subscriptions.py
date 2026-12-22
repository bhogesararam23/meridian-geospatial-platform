"""Spatial interest / subscription research helpers.

Models caller-declared geographic watch regions without inventing a
message bus or push delivery. Persistence and fan-out are out of scope;
this module validates shapes and detects overlap for planning only.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def validate_bbox(bbox: Sequence[float]) -> list[float]:
    """Require ``[west, south, east, north]`` with finite ordering."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError("bbox must be [west, south, east, north]")
    west, south, east, north = (float(x) for x in bbox)
    if not (-180 <= west <= 180 and -180 <= east <= 180):
        raise ValueError("longitude out of range")
    if not (-90 <= south <= 90 and -90 <= north <= 90):
        raise ValueError("latitude out of range")
    if west >= east:
        raise ValueError("west must be < east (no antimeridian wrap here)")
    if south >= north:
        raise ValueError("south must be < north")
    return [west, south, east, north]


def bbox_area_deg2(bbox: Sequence[float]) -> float:
    west, south, east, north = validate_bbox(bbox)
    return (east - west) * (north - south)


def bboxes_overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    aw, as_, ae, an = validate_bbox(a)
    bw, bs, be, bn = validate_bbox(b)
    return not (ae <= bw or be <= aw or an <= bs or bn <= as_)


def normalize_subscription(raw: Mapping) -> dict:
    """Normalize a subscription document (research schema)."""
    if not isinstance(raw, Mapping):
        raise ValueError("subscription must be a mapping")
    sid = str(raw.get("id") or "").strip()
    if not sid:
        raise ValueError("subscription.id required")
    bbox = validate_bbox(raw.get("bbox") or [])
    layers = raw.get("layers") or []
    if not isinstance(layers, (list, tuple)):
        raise ValueError("layers must be a list")
    layer_ids = [str(x) for x in layers if str(x).strip()]
    return {
        "id": sid,
        "bbox": bbox,
        "layers": layer_ids,
        "area_deg2": round(bbox_area_deg2(bbox), 8),
        "note": (
            "Research interest record only — no delivery transport; "
            "do not invent Kafka/NATS/gRPC without measured need"
        ),
    }


def overlap_report(subs: Sequence[Mapping]) -> dict:
    """Pairwise overlap among normalized subscriptions."""
    norms = [normalize_subscription(s) for s in subs]
    pairs = []
    for i in range(len(norms)):
        for j in range(i + 1, len(norms)):
            a, b = norms[i], norms[j]
            if bboxes_overlap(a["bbox"], b["bbox"]):
                pairs.append({"a": a["id"], "b": b["id"]})
    return {
        "subscription_count": len(norms),
        "overlap_pairs": pairs,
        "overlap_count": len(pairs),
        "subscriptions": norms,
        "note": "Planning overlap only — not a live notification graph",
    }


def _layer_from_change_key(key: str) -> str:
    # coverage_change keys are ``layer:scope``
    if ":" in key:
        return key.split(":", 1)[0]
    return key


def subscription_matches_layers(
        sub: Mapping,
        layer_ids: Sequence[str],
) -> bool:
    """True when sub watches any of the layers (empty layers = all)."""
    norm = normalize_subscription(sub) if "area_deg2" not in sub else dict(sub)
    watched = list(norm.get("layers") or [])
    if not watched:
        return True
    wanted = {str(x) for x in layer_ids if str(x).strip()}
    return bool(wanted & set(watched))


def match_change_diff(
        subs: Sequence[Mapping],
        change_diff: Mapping,
        *,
        event_bbox: Sequence[float] | None = None,
) -> dict:
    """Map inventory change-diff keys onto overlapping subscriptions.

    When ``event_bbox`` is provided, only geographically overlapping
    subscriptions are considered. Without it, matching is layer-only —
    never invents coordinates or a push bus.
    """
    if not isinstance(change_diff, Mapping):
        raise ValueError("change_diff must be a mapping")
    keys: list[str] = []
    for field in ("added", "removed"):
        for k in change_diff.get(field) or []:
            keys.append(str(k))
    for row in change_diff.get("changed") or []:
        if isinstance(row, Mapping) and row.get("key"):
            keys.append(str(row["key"]))
    layers = sorted({_layer_from_change_key(k) for k in keys})
    hits = []
    skipped_geo = 0
    for raw in subs:
        norm = normalize_subscription(raw)
        if event_bbox is not None and not bboxes_overlap(norm["bbox"], event_bbox):
            skipped_geo += 1
            continue
        if not subscription_matches_layers(norm, layers):
            continue
        matched_keys = [
            k for k in keys
            if subscription_matches_layers(norm, [_layer_from_change_key(k)])
        ]
        hits.append({
            "subscription_id": norm["id"],
            "matched_keys": matched_keys,
            "matched_layers": sorted({
                _layer_from_change_key(k) for k in matched_keys
            }),
        })
    return {
        "ok": True,
        "change_key_count": len(keys),
        "layers": layers,
        "hit_count": len(hits),
        "hits": hits,
        "skipped_non_overlapping_bbox": skipped_geo,
        "event_bbox": list(event_bbox) if event_bbox is not None else None,
        "note": (
            "Interest match against inventory diffs only — not a live "
            "spatial event bus and not geometry change detection."
        ),
    }


def match_structure_gap(
        subs: Sequence[Mapping],
        structure_gap: Mapping | None,
        *,
        event_bbox: Sequence[float] | None = None,
        layer: str = "roads",
) -> dict:
    """Notify interested subscriptions when package structure QC fails.

    Uses ``coverage_intel.package_structure_gap``-shaped reports. Does not
    invent geometry repairs or introduce a message bus.
    """
    if not isinstance(structure_gap, Mapping) or not structure_gap.get("known"):
        return {
            "ok": True,
            "hit_count": 0,
            "hits": [],
            "structure_issues": False,
            "note": "No known structure gap — nothing to match",
        }
    issues = bool(structure_gap.get("known") and not structure_gap.get("structure_ok"))
    if not issues:
        return {
            "ok": True,
            "hit_count": 0,
            "hits": [],
            "structure_issues": False,
            "note": "Structure QC ok — no subscription hits",
        }
    # Reuse change-diff matcher with a synthetic roads-layer key.
    synthetic = {
        "added": [],
        "removed": [],
        "changed": [{"key": f"{layer}:structure_qc"}],
    }
    rep = match_change_diff(subs, synthetic, event_bbox=event_bbox)
    return {
        **rep,
        "structure_issues": True,
        "edge_issue_count": structure_gap.get("edge_issue_count"),
        "turn_issue_count": structure_gap.get("turn_issue_count"),
        "generation_id": structure_gap.get("generation_id"),
        "note": (
            "Structure-gap interest match only — not a live push bus; "
            "does not invent geometry repairs."
        ),
    }
