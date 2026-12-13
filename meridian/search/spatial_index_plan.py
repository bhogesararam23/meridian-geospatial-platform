"""Large spatial-index planning for search (research).

Chooses index strategies for place documents without building indexes
or inventing geometries. PostGIS GiST remains the production default.
"""
from __future__ import annotations

from typing import Sequence


STRATEGIES = (
    {
        "id": "postgis_gist",
        "status": "production_default",
        "requires_measured_benefit_to_replace": True,
        "note": "Authoritative spatial filter in retrieve/rank path",
    },
    {
        "id": "xyz_cell_prefilter",
        "status": "optional",
        "requires_measured_benefit_to_replace": False,
        "note": "Coverage XYZ cells — do not replace with H3/S2 without evidence",
    },
    {
        "id": "aabb_prefilter",
        "status": "research",
        "requires_measured_benefit_to_replace": False,
        "note": "Rust/Python AABB filter kernels for offline batches",
    },
    {
        "id": "geohash_prefix",
        "status": "research",
        "requires_measured_benefit_to_replace": True,
        "note": "Hierarchical ID experiment only — not hybrid ID replacement",
    },
    {
        "id": "h3_cells",
        "status": "rejected_without_evidence",
        "requires_measured_benefit_to_replace": True,
        "note": "Do not replace XYZ without measured evidence",
    },
)


def inventory_spatial_indexes(
        *,
        include_rejected: bool = True,
) -> dict:
    rows = []
    for s in STRATEGIES:
        if not include_rejected and s["status"] == "rejected_without_evidence":
            continue
        rows.append(dict(s))
    return {
        "ok": True,
        "strategy_count": len(rows),
        "strategies": rows,
        "production_default": "postgis_gist",
        "replace_xyz": False,
        "note": (
            "Inventory only — does not build indexes; PostGIS GiST remains "
            "default; XYZ cells retained."
        ),
    }


def plan_index_build(
        *,
        generation_id: str,
        strategy_id: str = "postgis_gist",
        estimated_documents: int | None = None,
) -> dict:
    """Plan a build for one strategy; never invents document counts."""
    if not str(generation_id).strip():
        raise ValueError("generation_id required")
    match = next((s for s in STRATEGIES if s["id"] == strategy_id), None)
    if match is None:
        raise ValueError(f"unknown strategy {strategy_id!r}")
    if match["status"] == "rejected_without_evidence":
        return {
            "ok": False,
            "error": "strategy_rejected_without_evidence",
            "strategy_id": strategy_id,
            "executed": False,
            "note": match["note"],
        }
    if estimated_documents is not None and estimated_documents < 0:
        raise ValueError("estimated_documents must be >= 0")
    return {
        "ok": True,
        "generation_id": str(generation_id),
        "strategy_id": strategy_id,
        "status": match["status"],
        "estimated_documents": estimated_documents,
        "executed": False,
        "note": (
            "Index build plan only — PostGIS DDL/index creation not run; "
            + match["note"]
        ),
    }
