"""Meridian public API gateway (GEO-0010 / M8, ADR-0014/0015).

Single public `/v1` transport: auth, scopes, Postgres rate limits,
usage metering, and path-prefix proxying to the internal services
(tile/search/routing/raster) plus gateway-owned system, style and
data-catalogue endpoints.

Internal service URLs come from env (defaults are loopback dev ports):
  MERIDIAN_TILE_URL    default http://127.0.0.1:8787
  MERIDIAN_SEARCH_URL  default http://127.0.0.1:8790
  MERIDIAN_ROUTING_URL default http://127.0.0.1:8791
  MERIDIAN_RASTER_URL  default http://127.0.0.1:8792
"""
