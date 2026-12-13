"""Spatial interest / subscription research helpers.

Models caller-declared geographic watch regions without inventing a
message bus or push delivery. Persistence and fan-out are out of scope;
this module validates shapes and detects overlap for planning only.
"""
from __future__ import annotations

from typing import Mapping, Sequence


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
