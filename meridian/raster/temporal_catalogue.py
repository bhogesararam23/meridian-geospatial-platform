"""Temporal raster dataset catalogue planning (no invented scenes).

Records caller-supplied time-series asset cards for change detection
and mosaics without inventing acquisition times or licences.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


REQUIRED_FIELDS = (
    "asset_id",
    "acquired_at",
    "licence_domain",
)


def inventory_temporal_assets(assets: Sequence[Mapping]) -> dict:
    """Summarize temporal raster cards; skip incomplete rows."""
    rows = []
    skipped = []
    for raw in assets:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        missing = [
            f for f in REQUIRED_FIELDS
            if raw.get(f) in (None, "")
        ]
        if missing:
            skipped.append({
                "asset_id": raw.get("asset_id"),
                "missing": missing,
            })
            continue
        rows.append({
            "asset_id": str(raw["asset_id"]),
            "acquired_at": str(raw["acquired_at"]),
            "licence_domain": str(raw["licence_domain"]),
            "bbox": raw.get("bbox"),
            "bands": raw.get("bands"),
            "evaluation_only": bool(raw.get("evaluation_only")),
        })
    # Sort by acquired_at string (ISO-8601 sorts lexicographically when well-formed)
    rows.sort(key=lambda r: str(r.get("acquired_at") or ""))
    return {
        "ok": True,
        "asset_count": len(rows),
        "assets": rows,
        "skipped_count": len(skipped),
        "skipped": skipped,
        "times_invented": False,
        "note": (
            "Temporal catalogue only — does not invent acquisition times or "
            "licences; pair with change_detect_plan for AOI windows."
        ),
    }


def plan_temporal_pairs(
        inventory: Mapping,
        *,
        max_pairs: int = 64,
) -> dict:
    """Plan consecutive baseline/compare pairs from a sorted inventory."""
    if max_pairs < 1:
        raise ValueError("max_pairs must be >= 1")
    assets = list(inventory.get("assets") or [])
    pairs: list = []
    truncated = False
    for i in range(len(assets) - 1):
        if len(pairs) >= max_pairs:
            truncated = True
            break
        a, b = assets[i], assets[i + 1]
        if a.get("licence_domain") != b.get("licence_domain"):
            continue
        if a.get("evaluation_only") or b.get("evaluation_only"):
            # Still planable for evaluation, but never product_publishable.
            product = False
        else:
            product = True
        pairs.append({
            "baseline_asset_id": a["asset_id"],
            "compare_asset_id": b["asset_id"],
            "baseline_acquired_at": a["acquired_at"],
            "compare_acquired_at": b["acquired_at"],
            "licence_domain": a["licence_domain"],
            "product_publishable": product and not (
                a.get("evaluation_only") or b.get("evaluation_only")),
        })
    return {
        "ok": True,
        "pair_count": len(pairs),
        "pairs": pairs,
        "truncated": truncated,
        "times_invented": False,
        "executed": False,
        "note": (
            "Temporal pair plan only — does not run change detection or "
            "invent scenes; evaluation_only pairs stay non-publishable."
        ),
    }
