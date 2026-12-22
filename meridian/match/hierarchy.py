"""Hierarchical place / admin matching helpers (research).

Compares multi-level administrative assertions without inventing
geometries or auto-merging. Useful when two sources disagree on locality
but agree on admin1/country.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from .conflicts import normalize_assertion


DEFAULT_LEVELS = (
    "country",
    "admin1",
    "admin2",
    "locality",
    "neighbourhood",
)


def level_agreement(
        sources: Sequence[Mapping[str, Any]],
        levels: Sequence[str] = DEFAULT_LEVELS,
        *,
        source_id_key: str = "source_dataset_id",
) -> dict:
    """Per-level agreement / conflict across sources."""
    rows = []
    first_conflict = None
    for level in levels:
        by_value: dict[str, list[str]] = {}
        missing: list[str] = []
        for src in sources:
            if not isinstance(src, Mapping):
                continue
            sid = str(src.get(source_id_key) or src.get("source") or "?")
            norm = normalize_assertion(src.get(level))
            if norm is None:
                missing.append(sid)
                continue
            by_value.setdefault(norm, []).append(sid)
        distinct = sorted(by_value.keys())
        conflict = len(distinct) > 1
        agreement = len(distinct) == 1 and len(by_value[distinct[0]]) >= 2
        if conflict and first_conflict is None:
            first_conflict = level
        rows.append({
            "level": level,
            "conflict": conflict,
            "agreement": agreement,
            "distinct_values": distinct,
            "missing_sources": sorted(set(missing)),
        })
    return {
        "levels": rows,
        "first_conflict_level": first_conflict,
        "coarser_agree": (
            first_conflict is not None
            and all(
                (not r["conflict"])
                for r in rows
                if levels.index(r["level"]) < levels.index(first_conflict)
            )
        ) if first_conflict else None,
        "note": (
            "Hierarchical disagreement does not invent a winner — "
            "preserve all assertions and quarantine for review"
        ),
    }
