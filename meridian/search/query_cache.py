"""In-process geographic query result cache (research / gateway-local).

TTL + LRU eviction for identical normalized query keys. Does not persist
across processes and does not invent search hits.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from typing import Any
from collections.abc import Mapping


def normalize_cache_key(
        *,
        kind: str,
        query: str,
        generation_id: str | None = None,
        generation_ids: list[str] | None = None,
        lang: str | None = None,
        country: str | None = None,
        extra: Mapping[str, Any] | None = None,
) -> str:
    """Stable cache key from query parameters.

    Prefer ``generation_ids`` (federated). A lone ``generation_id`` is
    folded into the sorted list when ``generation_ids`` is omitted.
    """
    # Preserve legacy single-generation key shape when only generation_id
    # is set (no generation_ids field). Federated callers pass generation_ids.
    payload: dict[str, Any] = {
        "kind": str(kind),
        "query": str(query).casefold().strip(),
        "generation_id": generation_id,
        "lang": lang,
        "country": country,
        "extra": dict(extra or {}),
    }
    if generation_ids is not None:
        gids = sorted({str(g) for g in generation_ids if str(g).strip()})
        payload["generation_ids"] = gids
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class QueryCache:
    """Bounded TTL LRU for search/autocomplete JSON-ish payloads."""

    def __init__(self, *, max_entries: int = 256, default_ttl_s: float = 30.0):
        if max_entries < 1:
            raise ValueError("max_entries must be >= 1")
        if default_ttl_s <= 0:
            raise ValueError("default_ttl_s must be positive")
        self.max_entries = int(max_entries)
        self.default_ttl_s = float(default_ttl_s)
        self._data: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str, *, now: float | None = None) -> Any | None:
        t0 = float(now if now is not None else time.time())
        item = self._data.get(key)
        if item is None:
            self.misses += 1
            return None
        expires, value = item
        if expires <= t0:
            self._data.pop(key, None)
            self.misses += 1
            return None
        self._data.move_to_end(key)
        self.hits += 1
        return value

    def put(
            self,
            key: str,
            value: Any,
            *,
            ttl_s: float | None = None,
            now: float | None = None,
    ) -> None:
        t0 = float(now if now is not None else time.time())
        ttl = self.default_ttl_s if ttl_s is None else float(ttl_s)
        if ttl <= 0:
            raise ValueError("ttl_s must be positive")
        self._data[key] = (t0 + ttl, value)
        self._data.move_to_end(key)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {
            "ok": True,
            "entries": len(self._data),
            "max_entries": self.max_entries,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": (self.hits / total) if total else 0.0,
            "note": "In-process cache only — not distributed coherence",
        }

    def clear(self) -> None:
        self._data.clear()
