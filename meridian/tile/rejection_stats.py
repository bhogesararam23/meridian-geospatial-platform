"""Aggregate per-partition clip/rejection accounting for tile manifests."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

# Recorded on every placement attempt; not counted as feature rejections.
_NON_REJECTION_REASONS = frozenset({"simplified", "repaired"})


def partition_features_rejected(part: Mapping) -> int:
    """Rejected feature count from a partition encode output."""
    if "features_rejected" in part:
        return int(part["features_rejected"] or 0)
    return int(part.get("capped_features") or 0)


def _reason_histogram(part: Mapping) -> Counter:
    geom = part.get("geometry") or {}
    if not isinstance(geom, Mapping):
        return Counter()
    return Counter({str(k): int(v) for k, v in geom.items() if int(v)})


def _rejection_reasons_from_histogram(hist: Counter) -> dict[str, int]:
    out: dict[str, int] = {}
    for k, v in hist.items():
        if k in _NON_REJECTION_REASONS:
            continue
        out[k] = v
    return out


def aggregate_partition_accounting(parts: list[Mapping]) -> dict:
    """Sum partition encode stats for one matrix archive.

    Each partition corresponds to a spatial unit at ``zoom`` (primary zoom
    in the plan). Stats for multi-zoom partitions are stored under that
    primary zoom only — totals sum each partition once.
    """
    total_seen = 0
    total_excluded = 0
    total_clipped = 0
    total_rejected = 0
    all_reasons: Counter = Counter()
    by_zoom: dict[str, dict] = {}

    for p in parts:
        zkey = str(int(p["zoom"]))
        bucket = by_zoom.setdefault(zkey, {
            "features_seen": 0,
            "excluded": 0,
            "clipped": 0,
            "features_rejected": 0,
            "reasons": Counter(),
        })
        seen = int(p.get("features_seen") or 0)
        excl = int(p.get("excluded") or 0)
        clip = int(p.get("clipped") or 0)
        rej = partition_features_rejected(p)
        reasons = _reason_histogram(p)

        for target in (bucket,):
            target["features_seen"] += seen
            target["excluded"] += excl
            target["clipped"] += clip
            target["features_rejected"] += rej
            target["reasons"].update(reasons)

        total_seen += seen
        total_excluded += excl
        total_clipped += clip
        total_rejected += rej
        all_reasons.update(reasons)

    reject_reasons = _rejection_reasons_from_histogram(all_reasons)
    ratio = (total_rejected / total_seen) if total_seen else (
        1.0 if total_rejected else 0.0)
    by_zoom_out = {}
    for zkey, bucket in sorted(by_zoom.items(), key=lambda kv: int(kv[0])):
        by_zoom_out[zkey] = {
            "features_seen": bucket["features_seen"],
            "excluded": bucket["excluded"],
            "clipped": bucket["clipped"],
            "features_rejected": bucket["features_rejected"],
            "reasons": _rejection_reasons_from_histogram(bucket["reasons"]),
        }

    return {
        "features_seen": total_seen,
        "excluded": total_excluded,
        "clipped": total_clipped,
        "features_rejected": {
            "total": total_rejected,
            "ratio": round(ratio, 6),
            "reasons": reject_reasons,
            "by_zoom": by_zoom_out,
        },
    }


def rejection_ratio_from_manifest(manifest: Mapping | None) -> float | None:
    """Return the stored rejection ratio, or None when not recorded."""
    if not manifest:
        return None
    block = manifest.get("features_rejected")
    if not isinstance(block, Mapping):
        return None
    if "ratio" in block:
        try:
            return float(block["ratio"])
        except (TypeError, ValueError):
            pass
    total = block.get("total")
    seen = manifest.get("features_seen")
    try:
        total_i = int(total or 0)
        seen_i = int(seen or 0)
    except (TypeError, ValueError):
        return None
    if seen_i <= 0:
        return 1.0 if total_i else 0.0
    return total_i / seen_i


def max_rejection_ratio() -> float:
    import os
    raw = os.environ.get("MERIDIAN_TILE_MAX_REJECTION_RATIO", "0.30")
    try:
        v = float(raw)
    except ValueError:
        v = 0.30
    return max(0.0, min(1.0, v))