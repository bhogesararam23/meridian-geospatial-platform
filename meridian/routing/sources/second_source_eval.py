"""Second road-network source evaluation (research — not admission).

Compares candidate sources against documented criteria for directionality,
licence/redistribution, update frequency, and geographic completeness.
Does not invent permissions, directionality, or admit any source.

OSM remains evaluation_only and must stay isolated from open product
admission paths.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

# Criteria keys used in comparison reports (stable contract).
CRITERIA = (
    "licence_redistribution",
    "directional_metadata",
    "turn_restrictions",
    "update_frequency",
    "geographic_completeness",
    "quality_documented",
    "compatible_with_tiger_product",
)

# Static research inventory — values are qualitative assessments from
# published source docs, not measured Meridian coverage percentages.
# ``admission`` is never ``admitted`` here.
CANDIDATES: dict[str, dict[str, Any]] = {
    "us-census-tiger": {
        "id": "us-census-tiger",
        "name": "US Census TIGER/Line roads",
        "role": "primary_admitted_pilot",
        "licence_redistribution": "us_gov_public_domain_verify_card",
        "directional_metadata": "absent_as_unknown",
        "turn_restrictions": "absent",
        "update_frequency": "annual_vintage",
        "geographic_completeness": "us_national",
        "quality_documented": True,
        "compatible_with_tiger_product": True,
        "admission": "admitted_pilot",
        "notes": (
            "Pilot graph source; unknown oneway expands both ways for "
            "exploratory routing — not verified bidirectional."
        ),
    },
    "fhwa_hpms_arnold": {
        "id": "fhwa_hpms_arnold",
        "name": "FHWA HPMS / ARNOLD",
        "role": "second_source_candidate",
        "licence_redistribution": "us_gov_verify_ntad_card",
        "directional_metadata": "facility_type_partial",
        "turn_restrictions": "absent",
        "update_frequency": "annual_hpms",
        "geographic_completeness": "us_federal_aid_focus",
        "quality_documented": True,
        "compatible_with_tiger_product": "pending_rights_review",
        "admission": "not_admitted",
        "blocker": (
            "Facility Type asserts one-way vs two-way but not travel "
            "direction relative to digitization; orientation fields "
            "require schema verification before yes/reverse mapping."
        ),
        "notes": "See hpms_schema.py; do not call admission APIs.",
    },
    "osm-highways": {
        "id": "osm-highways",
        "name": "OpenStreetMap highways",
        "role": "evaluation_only",
        "licence_redistribution": "odbl_share_alike",
        "directional_metadata": "oneway_and_turn_restrictions",
        "turn_restrictions": "relation_based",
        "update_frequency": "continuous",
        "geographic_completeness": "global_variable",
        "quality_documented": True,
        "compatible_with_tiger_product": False,
        "admission": "evaluation_only",
        "blocker": (
            "ODbL share-alike incompatible with open-product merge; "
            "must remain isolated evaluation_only."
        ),
        "notes": "Never map OSM attributes into open product domains.",
    },
    "usgs-ntd": {
        "id": "usgs-ntd",
        "name": "USGS National Transportation Dataset (NTD)",
        "role": "second_source_candidate",
        "licence_redistribution": "mixed_tiger_plus_here_quarantine",
        "directional_metadata": "unknown_pending_schema_audit",
        "turn_restrictions": "absent_or_unknown",
        "update_frequency": "national_map_refresh",
        "geographic_completeness": "us_national",
        "quality_documented": True,
        "compatible_with_tiger_product": "pending_rights_review",
        "admission": "not_admitted",
        "blocker": (
            "USGS catalog states NTD/TNM transportation is based on "
            "TIGER/Line and supplemented with HERE road data for tile "
            "cache base maps; HERE-derived content requires explicit "
            "redistribution rights verification before any product merge. "
            "Do not treat free download as licence clearance."
        ),
        "evidence_urls": [
            "https://data.usgs.gov/datacatalog/data/"
            "USGS:ad3d631d-f51f-4b6a-91a3-e617d6a58b4e",
        ],
        "notes": (
            "Research inventory only — quarantine until rights and "
            "directionality schema are verified; not a TIGER replacement."
        ),
    },
    "bts-ntad-roads": {
        "id": "bts-ntad-roads",
        "name": "BTS National Transportation Atlas Database (NTAD) roads",
        "role": "second_source_candidate",
        "licence_redistribution": "us_gov_work_verify_per_layer",
        "directional_metadata": "unknown_pending_schema_audit",
        "turn_restrictions": "absent_or_unknown",
        "update_frequency": "ntad_release_cycle",
        "geographic_completeness": "us_national_layers_vary",
        "quality_documented": True,
        "compatible_with_tiger_product": "pending_rights_review",
        "admission": "not_admitted",
        "blocker": (
            "NTAD layers are typically U.S. government works but each "
            "layer's source lineage and attribute rights must be verified "
            "per release; directionality/turn fields are not yet audited "
            "into Meridian's four-value oneway model."
        ),
        "evidence_urls": [
            "https://www.bts.gov/geography/geospatial-portal/"
            "NTAD-direct-download",
        ],
        "notes": (
            "Candidate for schema inventory only; do not call admission "
            "APIs or invent oneway from geometry."
        ),
    },
}


def list_candidates() -> list[dict]:
    """Return the static candidate inventory (copy)."""
    return [dict(v) for v in CANDIDATES.values()]


def evaluate_candidate(source_id: str) -> dict:
    """Return one candidate's evaluation row or an unknown stub."""
    row = CANDIDATES.get(source_id)
    if row is None:
        return {
            "id": source_id,
            "admission": "unknown",
            "compatible_with_tiger_product": False,
            "blocker": "source not in research inventory",
            "criteria": list(CRITERIA),
        }
    out = dict(row)
    out["criteria"] = list(CRITERIA)
    return out


def compare_to_tiger(source_id: str) -> dict:
    """Differential criteria vs TIGER without inventing measurements."""
    tiger = CANDIDATES["us-census-tiger"]
    other = evaluate_candidate(source_id)
    diffs = {}
    for key in CRITERIA:
        tv = tiger.get(key)
        ov = other.get(key)
        diffs[key] = {
            "tiger": tv,
            "candidate": ov,
            "same": tv == ov,
        }
    return {
        "tiger_id": tiger["id"],
        "candidate_id": other.get("id"),
        "candidate_admission": other.get("admission"),
        "compatible_with_tiger_product": other.get(
            "compatible_with_tiger_product"),
        "blocker": other.get("blocker"),
        "diffs": diffs,
        "note": (
            "Qualitative schema/policy comparison only — not a coverage "
            "measurement and not an admission decision."
        ),
    }


def admission_gate(source_id: str) -> dict:
    """Explicit gate: may this source enter product admission workflows?

    Always False for evaluation_only / not_admitted / unknown.
    """
    row = evaluate_candidate(source_id)
    status = str(row.get("admission") or "unknown")
    allowed = status == "admitted_pilot"
    return {
        "source_id": row.get("id"),
        "admission": status,
        "may_enter_admission_workflow": allowed,
        "reason": (
            None if allowed else
            row.get("blocker") or f"admission status is {status!r}"
        ),
    }


def evaluation_report(
        source_ids: Sequence[str] | None = None,
        *,
        hpms_audit: Mapping[str, Any] | None = None,
) -> dict:
    """Bundle multi-candidate comparison + optional HPMS audit summary.

    ``hpms_audit`` should be output from ``hpms_schema.summarize_audit``
    or ``summarize_orientation_inventory`` when available.
    """
    ids = list(source_ids) if source_ids is not None else list(CANDIDATES)
    rows = [evaluate_candidate(i) for i in ids]
    comparisons = [
        compare_to_tiger(i) for i in ids if i != "us-census-tiger"
    ]
    gates = [admission_gate(i) for i in ids]
    return {
        "criteria": list(CRITERIA),
        "candidates": rows,
        "comparisons_vs_tiger": comparisons,
        "admission_gates": gates,
        "hpms_audit": dict(hpms_audit) if isinstance(hpms_audit, Mapping) else None,
        "osm_isolated": True,
        "note": (
            "Research evaluation only. Do not admit unverified or legally "
            "incompatible sources. OSM stays evaluation_only."
        ),
    }
