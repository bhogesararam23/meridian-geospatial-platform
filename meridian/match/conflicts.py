"""Multi-source attribute conflict detection (research; never auto-merge).

Compares caller-supplied source assertions for the same entity key and
reports disagreements. Does not invent resolution winners or overwrite
historical records.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence


def normalize_assertion(value: Any) -> str | None:
    """Canonical string form for comparison; None means absent."""
    if value is None:
        return None
    if isinstance(value, float):
        if value != value:  # NaN
            return None
        return f"{value:.6g}"
    if isinstance(value, (int, bool)):
        return str(value)
    s = str(value).strip()
    return s.lower() if s else None


def compare_assertions(
        sources: Sequence[Mapping[str, Any]],
        fields: Sequence[str],
        *,
        source_id_key: str = "source_dataset_id",
) -> dict:
    """Detect per-field conflicts across source records.

    Each entry in ``sources`` should carry ``source_id_key`` plus field
    values. Agreement requires ≥2 non-null normalized values that match.
    """
    field_reports = []
    conflict_count = 0
    for field in fields:
        by_value: dict[str, list[str]] = {}
        missing: list[str] = []
        for src in sources:
            if not isinstance(src, Mapping):
                continue
            sid = str(src.get(source_id_key) or src.get("source") or "?")
            norm = normalize_assertion(src.get(field))
            if norm is None:
                missing.append(sid)
                continue
            by_value.setdefault(norm, []).append(sid)
        distinct = sorted(by_value.keys())
        conflict = len(distinct) > 1
        if conflict:
            conflict_count += 1
        field_reports.append({
            "field": field,
            "distinct_values": distinct,
            "by_value": {k: sorted(v) for k, v in by_value.items()},
            "missing_sources": sorted(set(missing)),
            "conflict": conflict,
            "agreement": len(distinct) == 1 and len(by_value[distinct[0]]) >= 2,
        })
    return {
        "source_count": len(sources),
        "field_count": len(fields),
        "conflict_field_count": conflict_count,
        "fields": field_reports,
        "has_conflicts": conflict_count > 0,
        "note": (
            "Conflicts are reported only — do not silently merge or "
            "overwrite historical assertions"
        ),
    }


# Fields whose conflicts block product merge more strongly.
HIGH_SEVERITY_FIELDS = frozenset({
    "licence_domain",
    "geometry",
    "lon",
    "lat",
    "geom",
    "oneway",
    "admission_status",
})
MEDIUM_SEVERITY_FIELDS = frozenset({
    "population",
    "admin1",
    "admin2",
    "country",
    "road_class",
})


def conflict_severity(field_report: Mapping[str, Any]) -> str:
    """Classify one field conflict: high | medium | low | none."""
    if not field_report.get("conflict"):
        return "none"
    field = str(field_report.get("field") or "")
    if field in HIGH_SEVERITY_FIELDS:
        return "high"
    if field in MEDIUM_SEVERITY_FIELDS:
        return "medium"
    return "low"


def summarize_entity_bundle(
        entity_id: str,
        sources: Sequence[Mapping[str, Any]],
        fields: Sequence[str],
        *,
        include_hierarchy: bool = True,
) -> dict:
    """Bundle-level conflict summary for one entity id."""
    cmp = compare_assertions(sources, fields)
    severities = [conflict_severity(f) for f in cmp.get("fields") or []]
    worst = "none"
    for level in ("high", "medium", "low"):
        if level in severities:
            worst = level
            break
    licence_domains = sorted({
        str(s.get("licence_domain"))
        for s in sources
        if isinstance(s, Mapping) and s.get("licence_domain")
    })
    cross_licence = len(licence_domains) > 1
    hierarchy = None
    if include_hierarchy:
        from . import hierarchy as H
        hierarchy = H.level_agreement(sources)
    return {
        "entity_id": entity_id,
        **cmp,
        "licence_domains": licence_domains,
        "cross_licence_domain": cross_licence,
        "worst_severity": "high" if cross_licence and worst != "high" else worst,
        "field_severities": {
            f["field"]: conflict_severity(f) for f in cmp.get("fields") or []
        },
        "hierarchy": hierarchy,
        "note": (
            cmp.get("note")
            + "; severity guides review priority — never auto-merge"
        ),
    }
