"""Search service facade — domain logic independent of HTTP transport
(GEO-0007 / M5, Workstream L)."""
from __future__ import annotations

from . import geocode, index, retrieve


class SearchService:
    def __init__(self, conn, actor: str = "meridian/search"):
        self.conn = conn
        self.actor = actor

    # ---- queries ----
    def search(self, q: str, **kw) -> dict:
        return geocode.forward_geocode(self.conn, q, **kw)

    def autocomplete(self, q: str, **kw) -> dict:
        return geocode.autocomplete(self.conn, q, **kw)

    def geocode_forward(self, q: str, **kw) -> dict:
        return geocode.forward_geocode(self.conn, q, **kw)

    def geocode_structured(self, fields: dict, **kw) -> dict:
        return geocode.structured_geocode(self.conn, fields, **kw)

    def geocode_reverse(self, lat: float, lon: float, **kw) -> dict:
        return geocode.reverse_geocode(self.conn, lat, lon, **kw)

    # ---- index lifecycle ----
    def start_generation(self, release_id: str) -> str:
        return index.start_generation(self.conn, release_id, self.actor)

    def build_generation(self, generation_id: str) -> dict:
        return index.build_generation(self.conn, generation_id,
                                      self.actor)

    def validate_generation(self, generation_id: str) -> dict:
        return index.validate_generation(self.conn, generation_id)

    def activate_generation(self, generation_id: str) -> dict:
        return index.activate_generation(self.conn, generation_id,
                                         self.actor)

    def active_generation(self):
        g = index.active_generation(self.conn)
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
