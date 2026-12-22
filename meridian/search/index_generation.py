"""Search index generation planning for regional corpora (offline).

Plans shard-local index builds without inventing documents, tokens, or
live relevance scores.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_search_index_generation(
        *,
        regions: Sequence[Mapping],
        languages: Sequence[str] | None = None,
        incremental: bool = False,
        dirty_region_ids: Sequence[str] | None = None,
) -> dict:
    """Plan per-region search index builds.

    When ``incremental`` is true, only regions listed in
    ``dirty_region_ids`` (or marked dirty) are scheduled. Never invents
    document membership or translations.
    """
    langs = [str(lang).strip().lower() for lang in (languages or []) if str(lang).strip()]
    dirty = {str(d).strip() for d in (dirty_region_ids or []) if str(d).strip()}
    jobs = []
    skipped = []
    for raw in regions:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        rid = str(raw.get("region_id") or raw.get("generation_id") or "").strip()
        if not rid:
            skipped.append({"reason": "missing_region_id"})
            continue
        marked_dirty = bool(raw.get("dirty")) or rid in dirty
        if incremental and not marked_dirty:
            skipped.append({"region_id": rid, "reason": "clean_skip"})
            continue
        doc_count = raw.get("document_count")
        jobs.append({
            "region_id": rid,
            "generation_id": raw.get("generation_id") or rid,
            "languages": langs or list(raw.get("languages") or []),
            "document_count": int(doc_count) if doc_count is not None else None,
            "incremental": bool(incremental),
            "dirty": bool(marked_dirty) if incremental else True,
            "executed": False,
        })
    return {
        "ok": True,
        "jobs": jobs,
        "job_count": len(jobs),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "incremental": bool(incremental),
        "languages": langs,
        "executed": False,
        "documents_invented": False,
        "translations_invented": False,
        "note": (
            "Search index generation plan only — does not invent documents, "
            "tokens, or translations; pair with index_incremental helpers."
        ),
    }
