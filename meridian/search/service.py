"""Search service facade — domain logic independent of HTTP transport
(GEO-0007 / M5, Workstream L)."""
from __future__ import annotations

import os

from ..observability import get_logger, incr
from . import geocode, index

log = get_logger("meridian.search")

# Cap parallel regional queries. More than this many simultaneous
# connections per request is a connection storm, not a speedup.
MAX_FEDERATION_WORKERS = 4


class SearchService:
    def __init__(self, conn, actor: str = "meridian/search"):
        self.conn = conn
        self.actor = actor

    # ---- queries ----
    # Generation targeting: an explicit generation_id wins; `region`
    # selects that scope's active generation; otherwise every active
    # generation (one per scope, country-disjoint by activation rule) is
    # queried and merged. With exactly one active generation the
    # behaviour is identical to the pre-regional single-index path.

    def _targets(self, region, generation_id):
        if generation_id:
            return [{"generation_id": str(generation_id),
                     "scope": None, "scope_countries": None}], None
        if region:
            g = index.active_generation(self.conn, scope=region)
            if not g:
                return [], f"no active search generation for region {region!r}"
            return [{"generation_id": str(g[0]), "scope": region,
                     "scope_countries": None}], None
        return index.active_generations(self.conn), None

    def _federate(self, fn, kind, args, kw, limit):
        region = kw.pop("region", None)
        gid = kw.pop("generation_id", None)
        metas, err = self._targets(region, gid)
        country = kw.get("country")
        metas, skipped = prune_generations(metas, country=country)
        targets = [g["generation_id"] for g in metas]
        if err or not targets:
            if err:
                msg = err
            elif skipped:
                msg = "no active search index covers that country"
            else:
                msg = "no active search index"
            base = {"generation_id": None, "results": [],
                    "query": args[0] if isinstance(args[0], str) else None,
                    "warnings": [msg]}
            if kind == "autocomplete":
                base = {"generation_id": None, "suggestions": [],
                        "query": base["query"],
                        "warnings": base["warnings"]}
            return base
        if len(targets) == 1 and not skipped:
            return fn(self.conn, *args, generation_id=targets[0], **kw)
        parts = self._query_regions(fn, targets, args, kw)
        ok_parts = []
        failed_ids: list[str] = []
        for p_, t in zip(parts, targets, strict=False):
            if p_ is None:
                failed_ids.append(t)
                continue
            ok_parts.append(p_)
            for r in p_.get("results") or p_.get("suggestions") or []:
                r["generation_id"] = t
        failures = len(failed_ids)
        if not ok_parts:
            base = {"generation_id": None, "results": [],
                    "query": args[0] if isinstance(args[0], str) else None,
                    "warnings": ["partial regional failure"],
                    "generation_ids": targets,
                    "failed_generation_ids": failed_ids}
            if kind == "autocomplete":
                base["suggestions"] = []
                base.pop("results", None)
            incr("search.federation", mode="failed", outcome="error")
            return base
        parts = ok_parts
        # Alert on search.federation{outcome=partial}: incomplete results
        # when any region times out or errors (see failed_generation_ids).
        incr("search.federation",
             mode="parallel" if len(targets) > 1 else "single",
             outcome="partial" if failures else "ok")
        # a per-region warning ("no candidates matched") only holds for
        # the whole request when EVERY region reports it; the
        # low-confidence note is recomputed from the merged top result
        sets = [set(p_.get("warnings", [])) for p_ in parts]
        warnings = set.intersection(*sets) if sets else set()
        warnings.discard("top match is low-confidence")
        if kind == "autocomplete":
            sugg = [x for p_ in parts for x in p_.get("suggestions", [])]
            q = (args[0] or "").lower().strip()
            sugg.sort(key=lambda x: (
                0 if x["name"].lower().startswith(q) else 1,
                -(x.get("population") or 0), x["name"].lower()))
            out = dict(parts[0], suggestions=sugg[:limit])
        else:
            rs = [x for p_ in parts for x in p_.get("results", [])]
            if kind == "reverse":
                rs.sort(key=lambda x: (not x.get("contained"),
                                       x.get("distance_m", 1e18)))
            else:
                rs.sort(key=lambda x: (-x.get("score", 0), x["name"]))
            out = dict(parts[0], results=rs[:limit])
        out["generation_ids"] = targets
        out["generation_id"] = (
            (out.get("results") or out.get("suggestions") or [{}])[0]
            .get("generation_id") or targets[0])
        top = (out.get("results") or [{}])[0]
        if kind == "forward" and top.get("confidence") == "low":
            warnings.add("top match is low-confidence")
        if failures:
            warnings.add("partial regional failure")
            out["failed_generation_ids"] = failed_ids
        out["warnings"] = sorted(warnings)
        return out

    def _query_regions(self, fn, targets, args, kw):
        """Run one retrieval per generation.

        Uses the caller's connection when it already has an open
        transaction (so uncommitted reads stay correct) or when parallel
        workers are disabled. Otherwise uses up to
        ``MAX_FEDERATION_WORKERS`` fresh connections. A failure on a
        fresh connection becomes a missing part; a failure on the
        caller's connection propagates, after rollback, because that
        transaction is already aborted.
        """
        workers = _federation_workers()
        parallel = (workers > 1 and len(targets) > 1
                    and _conn_is_idle(self.conn))
        timeout_ms = _statement_timeout_ms()
        if not parallel:
            out = []
            for t in targets:
                try:
                    _apply_statement_timeout(self.conn, timeout_ms)
                    out.append(fn(self.conn, *args, generation_id=t,
                                  **dict(kw)))
                except Exception:
                    try:
                        self.conn.rollback()
                    except Exception:  # noqa: S110 — best-effort rollback before re-raise
                        pass
                    raise
            return out
        from concurrent.futures import ThreadPoolExecutor
        from ..db import search_federation_pool

        pool = search_federation_pool()

        def run(gid):
            conn = None
            discard = False
            try:
                conn = pool.acquire()
                _apply_statement_timeout(conn, timeout_ms)
                return fn(conn, *args, generation_id=gid, **dict(kw))
            except Exception as exc:
                discard = True
                log.warning("regional search failed",
                            extra={"error_category": type(exc).__name__,
                                   "generation_id": gid})
                if conn is not None:
                    try:
                        conn.rollback()
                    except Exception:  # noqa: S110 — best-effort rollback on failed regional search
                        pass
                return None
            finally:
                if conn is not None:
                    pool.release(conn, discard=discard)

        with ThreadPoolExecutor(max_workers=min(workers, len(targets))) as ex:
            return list(ex.map(run, targets))

    def search(self, q: str, **kw) -> dict:
        return self._federate(geocode.forward_geocode, "forward", (q,), kw,
                              kw.get("limit", 10))

    def autocomplete(self, q: str, **kw) -> dict:
        return self._federate(geocode.autocomplete, "autocomplete", (q,),
                              kw, kw.get("limit", 8))

    def geocode_forward(self, q: str, **kw) -> dict:
        return self._federate(geocode.forward_geocode, "forward", (q,), kw,
                              kw.get("limit", 10))

    def geocode_structured(self, fields: dict, **kw) -> dict:
        return self._federate(geocode.structured_geocode, "forward",
                              (fields,), kw, kw.get("limit", 10))

    def geocode_reverse(self, lat: float, lon: float, **kw) -> dict:
        return self._federate(geocode.reverse_geocode, "reverse",
                              (lat, lon), kw, kw.get("limit", 5))

    # ---- index lifecycle ----
    def start_generation(self, release_id: str, scope: str = "global",
                         countries: list[str] | None = None) -> str:
        return index.start_generation(self.conn, release_id, self.actor,
                                      scope=scope, countries=countries)

    def build_generation(self, generation_id: str) -> dict:
        return index.build_generation(self.conn, generation_id,
                                      self.actor)

    def validate_generation(self, generation_id: str) -> dict:
        return index.validate_generation(self.conn, generation_id)

    def activate_generation(self, generation_id: str) -> dict:
        return index.activate_generation(self.conn, generation_id,
                                         self.actor)

    def retire_generation(self, generation_id: str,
                          force: bool = False) -> dict:
        return index.retire_generation(self.conn, generation_id, self.actor,
                                       force=force)

    def active_generations(self) -> list[dict]:
        out = index.active_generations(self.conn)
        for g in out:
            if g.get("activated_at"):
                g["activated_at"] = g["activated_at"].isoformat()
        return out

    def active_generation(self, scope: str | None = None):
        g = index.active_generation(self.conn, scope=scope)
        if not g:
            return None
        return {
            "generation_id": str(g[0]), "release_id": str(g[1]),
            "release_manifest_sha256": g[2],
            "search_schema_version": g[3],
            "normalization_version": g[4], "ranking_version": g[5],
            "doc_count": g[6], "name_count": g[7],
            "activated_at": g[8].isoformat() if g[8] else None}

    def list_generations(self, limit: int = 50):
        return index.list_generations(self.conn, limit)


def prune_generations(gens, *, country=None):
    """Drop regional generations that cannot contain ``country``.

    ``country`` must be an ISO-3166 alpha-2 code. Anything else (a name,
    alpha-3, empty) does not prune: pruning on a guess would hide
    results. A generation with no country list (global, or a pinned id)
    is always kept. Returns ``(kept, skipped)``.
    """
    gens = list(gens or [])
    if not isinstance(country, str):
        return gens, []
    cc = country.strip().upper()
    if len(cc) != 2 or not cc.isalpha():
        return gens, []
    kept, skipped = [], []
    for g in gens:
        countries = g.get("scope_countries") or []
        folded = {str(c).strip().upper() for c in countries}
        if not folded or cc in folded:
            kept.append(g)
        else:
            skipped.append(g)
    return kept, skipped


def _federation_workers() -> int:
    raw = os.environ.get("MERIDIAN_SEARCH_FEDERATION_WORKERS", "3")
    try:
        n = int(raw)
    except ValueError:
        return 1
    return max(1, min(MAX_FEDERATION_WORKERS, n))


DEFAULT_STATEMENT_TIMEOUT_MS = 8000


def _statement_timeout_ms() -> int:
    raw = os.environ.get("MERIDIAN_SEARCH_STATEMENT_TIMEOUT_MS",
                         str(DEFAULT_STATEMENT_TIMEOUT_MS))
    try:
        return max(0, int(raw))
    except ValueError:
        return DEFAULT_STATEMENT_TIMEOUT_MS


def _apply_statement_timeout(conn, timeout_ms: int) -> None:
    if not timeout_ms:
        return
    conn.execute(
        "SELECT set_config('statement_timeout', %s, false)",
        (str(timeout_ms),))


def _conn_is_idle(conn) -> bool:
    try:
        return int(conn.info.transaction_status) == 0
    except Exception:
        return False
