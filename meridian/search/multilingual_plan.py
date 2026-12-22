"""Multilingual place-search planning (offline).

Plans which language codes to query and how to merge ranked lists from
caller-supplied per-lang candidate pools. Does not invent translations.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_language_fanout(
        *,
        query_lang: str | None,
        available_langs: Sequence[str],
        fallback_langs: Sequence[str] = ("en",),
        max_langs: int = 4,
) -> dict:
    """Choose language codes for a federated name lookup."""
    if max_langs < 1:
        raise ValueError("max_langs must be >= 1")
    avail = []
    seen = set()
    for raw in available_langs:
        lang = str(raw or "").strip().lower()
        if not lang or lang in seen:
            continue
        seen.add(lang)
        avail.append(lang)
    ordered: list[str] = []
    q = str(query_lang or "").strip().lower() or None
    if q and q in seen:
        ordered.append(q)
    for lang in avail:
        if lang not in ordered:
            ordered.append(lang)
        if len(ordered) >= max_langs:
            break
    for fb in fallback_langs:
        fl = str(fb or "").strip().lower()
        if fl and fl in seen and fl not in ordered and len(ordered) < max_langs:
            ordered.append(fl)
    truncated = len(avail) > len(ordered)
    return {
        "ok": True,
        "query_lang": q,
        "langs": ordered,
        "lang_count": len(ordered),
        "available_count": len(avail),
        "truncated": truncated,
        "note": (
            "Language fan-out plan only — does not translate queries or "
            "invent name variants; caller supplies available langs."
        ),
    }


def merge_lang_rankings(
        *,
        per_lang: Mapping[str, Sequence[Mapping]],
        prefer_lang: str | None = None,
        limit: int = 10,
) -> dict:
    """Merge per-language hit lists with a soft prefer-lang boost.

    Each hit needs ``entity_id`` and optional ``score``. Duplicate ids
    keep the best score (+ prefer boost).
    """
    if limit < 1:
        raise ValueError("limit must be >= 1")
    prefer = str(prefer_lang or "").strip().lower() or None
    best: dict[str, dict] = {}
    for lang, rows in per_lang.items():
        lang_s = str(lang).strip().lower()
        if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
            continue
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            eid = str(row.get("entity_id") or row.get("id") or "").strip()
            if not eid:
                continue
            try:
                score = float(row.get("score") or 0.0)
            except (TypeError, ValueError):
                score = 0.0
            if prefer and lang_s == prefer:
                score += 0.05
            prev = best.get(eid)
            if prev is None or score > prev["score"]:
                best[eid] = {
                    "entity_id": eid,
                    "score": round(score, 6),
                    "lang": lang_s,
                    "name": row.get("name"),
                }
    ranked = sorted(best.values(), key=lambda r: (-r["score"], r["entity_id"]))
    top = ranked[:limit]
    return {
        "ok": True,
        "prefer_lang": prefer,
        "match_count": len(top),
        "matches": top,
        "unique_entities": len(best),
        "note": (
            "Offline multilingual merge only — does not query indexes or "
            "invent translations."
        ),
    }
