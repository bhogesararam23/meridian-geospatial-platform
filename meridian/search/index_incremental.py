"""Incremental search-index update planning (no live DB writes).

Given explicit add/update/delete entity ids and an optional prior
generation entity set, produce a bounded rebuild plan. Never invents
entity ids or claims an index was rebuilt.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence


def _norm_ids(ids: Sequence[str] | Iterable[str] | None) -> list[str]:
    if not ids:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in ids:
        eid = str(raw or "").strip()
        if not eid or eid in seen:
            continue
        seen.add(eid)
        out.append(eid)
    return out


def plan_incremental_index(
        *,
        generation_id: str,
        upsert_entity_ids: Sequence[str] | None = None,
        delete_entity_ids: Sequence[str] | None = None,
        previous_entity_ids: Sequence[str] | None = None,
        max_batch: int = 5000,
) -> dict:
    """Plan upsert/delete batches for a search index generation.

    ``previous_entity_ids`` is optional coverage context so deletes
    outside the prior set are reported as no-ops rather than executed.
    """
    if not str(generation_id).strip():
        raise ValueError("generation_id required")
    if max_batch <= 0:
        raise ValueError("max_batch must be positive")

    upserts = _norm_ids(upsert_entity_ids)
    deletes = _norm_ids(delete_entity_ids)
    prev = set(_norm_ids(previous_entity_ids))

    # Upserts win over deletes for the same id within one plan.
    delete_set = set(deletes) - set(upserts)
    upsert_set = set(upserts)

    effective_deletes = sorted(delete_set & prev) if prev else sorted(delete_set)
    noop_deletes = sorted(delete_set - prev) if prev else []
    growth = sorted(upsert_set - prev) if prev else sorted(upsert_set)
    refresh = sorted(upsert_set & prev) if prev else []

    upsert_batches = [
        upserts[i:i + max_batch] for i in range(0, len(upserts), max_batch)
    ] if upserts else []
    delete_batches = [
        effective_deletes[i:i + max_batch]
        for i in range(0, len(effective_deletes), max_batch)
    ] if effective_deletes else []

    return {
        "ok": True,
        "generation_id": str(generation_id),
        "upsert_count": len(upserts),
        "delete_count": len(effective_deletes),
        "noop_delete_count": len(noop_deletes),
        "growth_count": len(growth),
        "refresh_count": len(refresh),
        "upsert_batches": upsert_batches,
        "delete_batches": delete_batches,
        "batch_count": len(upsert_batches) + len(delete_batches),
        "max_batch": int(max_batch),
        "executed": False,
        "note": (
            "Incremental search-index plan only — does not write rows or "
            "activate generations; entity ids must be caller-supplied."
        ),
    }


def plan_index_invalidate(
        *,
        generation_ids: Sequence[str],
        reason: str,
) -> dict:
    """Plan cache/query invalidation after an index generation change."""
    gids = _norm_ids(generation_ids)
    if not gids:
        raise ValueError("generation_ids required")
    if not str(reason).strip():
        raise ValueError("reason required")
    return {
        "ok": True,
        "generation_ids": gids,
        "reason": str(reason).strip(),
        "actions": [
            {"id": "drop_query_cache_keys", "status": "pending"},
            {"id": "bump_generation_epoch", "status": "pending"},
            {"id": "notify_federation_peers", "status": "pending"},
        ],
        "completed": False,
        "note": (
            "Invalidation plan only — QueryCache/federation peers are not "
            "mutated here."
        ),
    }
