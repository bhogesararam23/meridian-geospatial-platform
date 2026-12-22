"""Research catalogue of candidate soft-mode / accessibility data sources.

Does not download, admit, or invent attributes. OSM remains
evaluation_only. Entries record licence posture as *research notes*
that must be re-verified before any admission workflow.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

# Explicit research inventory — not an admission list.
CANDIDATE_SOURCES: tuple[dict, ...] = (
    {
        "id": "us-census-tiger",
        "name": "US Census TIGER/Line roads",
        "geography": "United States",
        "soft_mode_fields": (),
        "directionality": "absent_as_unknown",
        "licence_note": "Public domain US government work (verify current terms).",
        "status": "admitted_roads_open_domain",
        "gaps": ("sidewalk", "cycleway", "kerb", "wheelchair", "crossing"),
    },
    {
        "id": "fhwa-hpms",
        "name": "FHWA Highway Performance Monitoring System",
        "geography": "United States (sample / national network)",
        "soft_mode_fields": (),
        "directionality": "facility_type_partial",
        "licence_note": "US government; confirm redistribution before product mix.",
        "status": "research_orientation_only",
        "gaps": ("sidewalk", "cycleway", "turn_restrictions"),
    },
    {
        "id": "local-ada-gis",
        "name": "Municipal / MPO ADA sidewalk inventories",
        "geography": "City / county (heterogeneous)",
        "soft_mode_fields": ("sidewalk", "kerb", "tactile_paving", "width_m"),
        "directionality": "n_a",
        "licence_note": "Per-jurisdiction; often open data with attribution — verify each.",
        "status": "candidate_not_admitted",
        "gaps": ("national_coverage", "schema_uniformity"),
    },
    {
        "id": "osm-highways",
        "name": "OpenStreetMap highway + sidewalk tags",
        "geography": "Global (uneven completeness)",
        "soft_mode_fields": (
            "sidewalk", "cycleway", "footway", "crossing", "kerb",
            "wheelchair", "incline", "width_m", "lit",
        ),
        "directionality": "oneway_and_turn_restrictions",
        "licence_note": "ODbL — evaluation_only; do not merge into open product domain.",
        "status": "evaluation_only",
        "gaps": ("licence_isolation", "variable_tag_quality"),
    },
    {
        "id": "usgs-ntd",
        "name": "USGS National Transportation Dataset (NTD)",
        "geography": "United States",
        "soft_mode_fields": (),
        "directionality": "unknown_pending_schema_audit",
        "licence_note": (
            "Catalog states TIGER/Line base supplemented with HERE for "
            "tile-cache base maps — quarantine until redistribution rights "
            "for HERE-derived content are verified."
        ),
        "status": "candidate_not_admitted",
        "gaps": ("here_lineage", "soft_mode_fields", "directionality_schema"),
    },
)


def list_candidates(*, status: str | None = None) -> list[dict]:
    """Return candidate source records; optional status filter."""
    out = []
    for row in CANDIDATE_SOURCES:
        if status is not None and row.get("status") != status:
            continue
        out.append(dict(row))
    return out


def soft_mode_coverage_gaps(
        inventory: Mapping,
        *,
        candidates: Sequence[Mapping] | None = None,
) -> dict:
    """Compare edge-field inventory against candidate source capabilities.

    ``inventory`` is the dict from ``soft_mode_inventory.inventory_edge_fields``.
    Does not recommend inventing missing values.
    """
    absent = inventory.get("absent_unless_sourced") or {}
    missing = sorted(k for k, n in absent.items() if int(n or 0) == 0)
    cands = list(candidates) if candidates is not None else list_candidates()
    fillers: dict[str, list[str]] = {f: [] for f in missing}
    blocked: list[str] = []
    for c in cands:
        cid = str(c.get("id") or "")
        if c.get("status") == "evaluation_only":
            blocked.append(cid)
            continue
        for field in c.get("soft_mode_fields") or ():
            if field in fillers and cid not in fillers[field]:
                fillers[field].append(cid)
    return {
        "missing_fields": missing,
        "candidate_fillers": fillers,
        "evaluation_only_blocked": blocked,
        "note": (
            "Research only. Admitting a filler requires rights review, "
            "schema mapping, and an explicit admission workflow. "
            "OSM fillers stay evaluation_only."
        ),
    }


RIGHTS_REVIEW_STEPS = (
    "confirm_publisher_and_licence_text",
    "confirm_redistribution_and_derivative_terms",
    "confirm_attribution_requirements",
    "confirm_no_share_alike_conflict_with_open_product",
    "map_schema_fields_without_invention",
    "record_geographic_scope_and_freshness",
    "explicit_admission_decision_recorded",
)


def rights_review_checklist(source_id: str) -> dict:
    """Return a fail-closed rights review checklist for one candidate.

    All steps start ``pending``. Does not admit anything.
    """
    row = None
    for c in CANDIDATE_SOURCES:
        if c.get("id") == source_id:
            row = dict(c)
            break
    if row is None:
        return {
            "ok": False,
            "source_id": source_id,
            "error": "unknown_candidate",
            "may_admit": False,
            "steps": [],
        }
    status = str(row.get("status") or "")
    steps = [
        {"id": s, "status": "pending"}
        for s in RIGHTS_REVIEW_STEPS
    ]
    return {
        "ok": True,
        "source_id": source_id,
        "candidate_status": status,
        # Checklist never auto-admits; evaluation_only is hard-blocked.
        "may_admit": False,
        "hard_blocked": status == "evaluation_only",
        "licence_note": row.get("licence_note"),
        "steps": steps,
        "completed_steps": 0,
        "note": (
            "Fail-closed checklist — completing steps does not auto-admit; "
            "OSM stays evaluation_only; municipal ADA requires per-jurisdiction "
            "verification."
        ),
    }
