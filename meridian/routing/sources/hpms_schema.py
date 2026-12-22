"""HPMS / ARNOLD schema audit helpers — evaluation only, **not admitted**.

FHWA HPMS Field Manual documents a Facility Type attribute with codes:

| Code | Description (Field Manual) |
| --- | --- |
| 1 | One-Way Roadway |
| 2 | Two-Way Roadway |
| 3 | One-Way, part of a one-way couplet |

This module maps those codes into Meridian's directionality vocabulary
**without inventing travel direction relative to digitization**.

Critical gap: Facility Type says *whether* a facility is one-way, not
whether digitization runs with or against traffic. Without an additional
source field (travel direction / F_SYSTEM orientation / LRS direction),
``yes`` vs ``reverse`` cannot be chosen safely — callers must keep
``geometry_direction`` as ``unknown`` and must not invent it.

Status: research / schema audit. Do **not** call admission APIs.
Licence: U.S. Government works are often public domain — verify the
specific NTAD/HPMS redistribution card before any product use.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping

# Not an admission. Evaluation vocabulary only.
SOURCE_ID = "fhwa_hpms_arnold"
ADMISSION_STATUS = "not_admitted"
EVALUATION_ONLY = True

# Public Field Manual Facility Type codes (documented; not a download).
FACILITY_TYPE_CODES = {
    1: "one_way_roadway",
    2: "two_way_roadway",
    3: "one_way_couplet",
}

# Column name aliases seen in public HPMS / ARNOLD releases (case-folded).
FACILITY_TYPE_FIELDS = (
    "facility_type",
    "facilitytype",
    "f_type",
    "ftype",
    "fac_type",
)


def normalize_facility_type(raw: Any) -> int | None:
    """Parse a Facility Type code; return None if missing/invalid."""
    if raw is None or raw is False:
        return None
    if isinstance(raw, float) and raw != raw:  # NaN
        return None
    try:
        v = int(float(raw))
    except (TypeError, ValueError):
        return None
    if v not in FACILITY_TYPE_CODES:
        return None
    return v


def map_facility_type(code: int | None) -> dict:
    """Map Facility Type → Meridian directionality disclosure.

    Returns a dict suitable for schema-audit reports. Never asserts
    forward vs reverse relative to geometry.
    """
    if code is None:
        return {
            "oneway": "unknown",
            "confidence": "missing",
            "facility_type": None,
            "facility_label": None,
            "geometry_direction": "unknown",
            "note": "no Facility Type; treat as unknown (not asserted bidirectional)",
            "source": SOURCE_ID,
            "admission": ADMISSION_STATUS,
        }
    label = FACILITY_TYPE_CODES[code]
    if code == 2:
        return {
            "oneway": "no",
            "confidence": "source_asserted",
            "facility_type": code,
            "facility_label": label,
            "geometry_direction": "n/a",
            "note": "two-way asserted; both traversal dirs allowed",
            "source": SOURCE_ID,
            "admission": ADMISSION_STATUS,
        }
    # One-way / couplet: direction vs digitization still unknown.
    return {
        "oneway": "unknown",
        "confidence": "partial",
        "facility_type": code,
        "facility_label": label,
        "geometry_direction": "unknown",
        "note": (
            "Facility Type asserts one-way operation but not travel "
            "direction relative to digitization; do not invent yes/reverse"
        ),
        "source": SOURCE_ID,
        "admission": ADMISSION_STATUS,
        "would_be_if_oriented": "yes_or_reverse",
    }


def extract_facility_type(attrs: Mapping[str, Any] | None) -> int | None:
    """Find Facility Type in a feature attribute dict (case-insensitive)."""
    if not isinstance(attrs, Mapping):
        return None
    folded = {str(k).lower().replace(" ", "_"): v for k, v in attrs.items()}
    for name in FACILITY_TYPE_FIELDS:
        if name in folded:
            return normalize_facility_type(folded[name])
    return None


def audit_feature(attrs: Mapping[str, Any] | None) -> dict:
    """Schema-audit one feature's directional completeness."""
    code = extract_facility_type(attrs)
    mapped = map_facility_type(code)
    mapped["attrs_present"] = sorted(
        str(k) for k in (attrs or {}) if str(k).lower().replace(" ", "_")
        in FACILITY_TYPE_FIELDS
    )
    return mapped


def summarize_audit(rows: list[dict]) -> dict:
    """Aggregate audit rows (from ``audit_feature``)."""
    total = len(rows)
    by_oneway: dict[str, int] = {}
    by_conf: dict[str, int] = {}
    for r in rows:
        ow = r.get("oneway", "unknown")
        by_oneway[ow] = by_oneway.get(ow, 0) + 1
        c = r.get("confidence", "missing")
        by_conf[c] = by_conf.get(c, 0) + 1
    oriented = sum(
        1 for r in rows
        if r.get("facility_type") in (1, 3) and r.get("geometry_direction") == "unknown"
    )
    return {
        "source": SOURCE_ID,
        "admission": ADMISSION_STATUS,
        "evaluation_only": EVALUATION_ONLY,
        "count": total,
        "by_oneway": by_oneway,
        "by_confidence": by_conf,
        "one_way_without_geometry_orientation": oriented,
        "blocker": (
            "Cannot safely map one-way Facility Type to yes/reverse without "
            "a digitization-relative travel-direction field"
            if oriented else None
        ),
    }


# Candidate attribute names that *might* encode travel direction vs
# digitization or LRS measure direction. Presence is inventoried only —
# values are never interpreted as yes/reverse here.
ORIENTATION_CANDIDATE_FIELDS = (
    "travel_dir",
    "traveldir",
    "travel_direction",
    "dir_travel",
    "direction_of_travel",
    "flow_dir",
    "flowdir",
    "oneway_dir",
    "from_to",
    "ft_dir",
    "trafdir",
    "traf_dir",
    "dir",
    "route_dir",
    "routedir",
    "lrs_dir",
    "lrsdir",
    "meas_dir",
    "measure_dir",
    "beg_measure",
    "end_measure",
    "f_system",
)

LRS_MEASURE_FIELDS = (
    "beg_measure",
    "end_measure",
    "begin_msr",
    "end_msr",
    "from_meas",
    "to_meas",
    "start_mp",
    "end_mp",
)


def inventory_orientation_fields(attrs: Mapping[str, Any] | None) -> dict:
    """Inventory orientation/LRS candidate fields without interpreting them.

    Returns which candidate names are present and whether any LRS measure
    pair exists. Never maps values to Meridian ``yes``/``reverse``.
    """
    if not isinstance(attrs, Mapping):
        return {
            "orientation_candidates_present": [],
            "lrs_measure_fields_present": [],
            "has_orientation_candidate": False,
            "has_lrs_measures": False,
            "geometry_direction": "unknown",
            "interpretable_yes_reverse": False,
            "note": "no attrs; orientation remains unknown",
            "source": SOURCE_ID,
            "admission": ADMISSION_STATUS,
        }
    folded = {str(k).lower().replace(" ", "_"): k for k, v in attrs.items()}
    orient = [
        folded[name] for name in ORIENTATION_CANDIDATE_FIELDS if name in folded
    ]
    lrs = [folded[name] for name in LRS_MEASURE_FIELDS if name in folded]
    return {
        "orientation_candidates_present": orient,
        "lrs_measure_fields_present": lrs,
        "has_orientation_candidate": bool(orient),
        "has_lrs_measures": len(lrs) >= 2,
        "geometry_direction": "unknown",
        "interpretable_yes_reverse": False,
        "note": (
            "Candidates listed for human/schema review only; do not invent "
            "yes/reverse from Facility Type or LRS measures alone"
        ),
        "source": SOURCE_ID,
        "admission": ADMISSION_STATUS,
    }


def summarize_orientation_inventory(rows: list[dict]) -> dict:
    """Aggregate ``inventory_orientation_fields`` rows."""
    with_orient = sum(1 for r in rows if r.get("has_orientation_candidate"))
    with_lrs = sum(1 for r in rows if r.get("has_lrs_measures"))
    field_hits: dict[str, int] = {}
    for r in rows:
        for name in r.get("orientation_candidates_present") or []:
            field_hits[str(name)] = field_hits.get(str(name), 0) + 1
    return {
        "source": SOURCE_ID,
        "admission": ADMISSION_STATUS,
        "evaluation_only": EVALUATION_ONLY,
        "count": len(rows),
        "with_orientation_candidate": with_orient,
        "with_lrs_measure_pair": with_lrs,
        "orientation_field_hits": field_hits,
        "interpretable_yes_reverse_count": 0,
        "blocker": (
            "No safe yes/reverse mapping without verified digitization-"
            "relative travel-direction semantics"
        ),
    }
