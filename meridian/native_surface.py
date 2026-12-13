"""Python-side inventory of the Rust meridian-geo engine surface.

Documents available facade groups without invoking the binary. Pair with
``native/rust/meridian-geo/ENGINE_SURFACE.md``.
"""
from __future__ import annotations


ENGINE_GROUPS = (
    {
        "id": "distance",
        "ops": ["distances_m", "corridor_bbox", "densify_and_bbox"],
        "production_path": True,
    },
    {
        "id": "filters",
        "ops": [
            "filter_radius", "filter_aabb", "filter_boxes",
            "doc_overlaps", "split_query_bbox",
        ],
        "production_path": True,
    },
    {
        "id": "ring",
        "ops": ["ring_area", "point_in_ring", "validate_ring"],
        "production_path": True,
    },
    {
        "id": "webmercator",
        "ops": ["tile_xy", "tile_bounds_deg"],
        "production_path": True,
        "note": "XYZ retain — do not replace with H3/S2 without evidence",
    },
    {
        "id": "graph_qc",
        "ops": ["scc", "degrees", "undirected_components"],
        "production_path": True,
    },
    {
        "id": "routing_research",
        "ops": ["alt_query", "ch_contract", "ch_query"],
        "production_path": False,
        "note": "Toy CH / ALT research — not wired into production HTTP router",
    },
    {
        "id": "terrain_research",
        "ops": ["slope", "aspect", "hillshade"],
        "production_path": False,
        "note": "Prefer GDAL/Rasterio for production COG terrain",
    },
)


def inventory_engine_surface(*, include_research: bool = True) -> dict:
    rows = []
    for g in ENGINE_GROUPS:
        if not include_research and not g.get("production_path"):
            continue
        rows.append(dict(g))
    return {
        "ok": True,
        "group_count": len(rows),
        "groups": rows,
        "simd_adopted": False,
        "cxx_scaffold": False,
        "note": (
            "Inventory only — does not invoke meridian-geo; see "
            "ENGINE_SURFACE.md for authoritative notes."
        ),
    }
