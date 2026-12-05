"""Search service facade — domain logic independent of HTTP transport
(GEO-0007 / M5, Workstream L)."""
from __future__ import annotations

from . import geocode, index, retrieve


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
            return [str(generation_id)], None
        if region:
            g = index.active_generation(self.conn, scope=region)
            if not g:
                return [], f"no active search generation for region {region!r}"
            return [str(g[0])], None
        return [g["generation_id"]
                for g in index.active_generations(self.conn)], None

    def _federate(self, fn, kind, args, kw, limit):
        region = kw.pop("region", None)
        gid = kw.pop("generation_id", None)
        targets, err = self._targets(region, gid)
        if err or not targets:
            base = {"generation_id": None, "results": [],
                    "query": args[0] if isinstance(args[0], str) else None,
                    "warnings": [err or "no active search index"]}
            if kind == "autocomplete":
                base = {"generation_id": None, "suggestions": [],
                        "query": base["query"],
                        "warnings": base["warnings"]}
            return base
        if len(targets) == 1:
            return fn(self.conn, *args, generation_id=targets[0], **kw)
        parts = [fn(self.conn, *args, generation_id=t, **kw)
                 for t in targets]
        for p_, t in zip(parts, targets):
            for r in p_.get("results") or p_.get("suggestions") or []:
                r["generation_id"] = t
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
        out["warnings"] = sorted(warnings)
        return out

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
