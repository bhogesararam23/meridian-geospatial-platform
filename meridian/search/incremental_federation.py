"""Incremental search-index updates with federated region planning.

Plans per-generation incremental batches without inventing entity ids
or writing live indexes.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .index_incremental import plan_incremental_index
from .query_plan import plan_search_regions


def plan_incremental_federation(
        *,
        available_regions: Sequence[Mapping],
        upsert_entity_ids: Sequence[str] | None = None,
        delete_entity_ids: Sequence[str] | None = None,
        previous_entity_ids: Sequence[str] | None = None,
        countries: Sequence[str] | None = None,
        bbox: Sequence[float] | None = None,
        max_regions: int = 16,
        max_batch: int = 5000,
) -> dict:
    """Select federated generations then plan incremental batches per region."""
    fed = plan_search_regions(
        available_regions=available_regions,
        countries=countries,
        bbox=bbox,
        max_regions=max_regions,
    )
    plans = []
    for row in fed.get("selected") or []:
        if not isinstance(row, Mapping):
            continue
        gid = str(row.get("generation_id") or "").strip()
        if not gid:
            continue
        plans.append(plan_incremental_index(
            generation_id=gid,
            upsert_entity_ids=upsert_entity_ids,
            delete_entity_ids=delete_entity_ids,
            previous_entity_ids=previous_entity_ids,
            max_batch=max_batch,
        ))
    return {
        "ok": bool(fed.get("ok")),
        "federation": fed,
        "incremental_plans": plans,
        "plan_count": len(plans),
        "executed": False,
        "entity_ids_invented": False,
        "index_written": False,
        "note": (
            "Incremental federation plan only — does not invent entity "
            "ids or write live search indexes."
        ),
    }
