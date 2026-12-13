"""Multi-source attribute conflict detection (research; never auto-merge).

Compares caller-supplied source assertions for the same entity key and
reports disagreements. Does not invent resolution winners or overwrite
historical records.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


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


def summarize_entity_bundle(
        entity_id: str,
        sources: Sequence[Mapping[str, Any]],
        fields: Sequence[str],
) -> dict:
    """Bundle-level conflict summary for one entity id."""
    cmp = compare_assertions(sources, fields)
    return {
        "entity_id": entity_id,
        **cmp,
        "licence_domains": sorted({
            str(s.get("licence_domain"))
            for s in sources
            if isinstance(s, Mapping) and s.get("licence_domain")
        }),
    }
