# Public API Gateway (M8 / GEO-0010)

Single FastAPI transport (`meridian.gateway.server:app`) that owns the
public `/v1` namespace and proxies domain families to internal
services. Decisions: `decisions/adr/ADR-0014-public-api-gateway.md`,
`ADR-0015-api-keys-and-rate-limiting.md`.

## Run

```bash
uvicorn meridian.gateway.server:app --port 8800
```

Internal services (unchanged ports): tiles `:8787`, search `:8790`,
routing `:8791`, raster `:8792`. Upstream URLs are configurable:
`MERIDIAN_TILE_URL`, `MERIDIAN_SEARCH_URL`, `MERIDIAN_ROUTING_URL`,
`MERIDIAN_RASTER_URL`.

## Authentication

Every `/v1/*` request (except preflight/`/health`) requires an API key:

```
Authorization: Bearer mrk_d_<secret>
# or
X-Api-Key: mrk_d_<secret>
```

Keys are issued by operators only — `meridian apikey create|list|revoke`
or `POST /v1/admin/keys` with `X-Admin-Token` (`MERIDIAN_ADMIN_TOKEN`).
Only `sha256(key)` is stored; the raw secret is shown once at creation.

`MERIDIAN_GATEWAY_AUTH=off` disables auth entirely — **dev only**.

## Scopes

| Scope | Families |
|---|---|
| `map:read` | tiles, raster, styles |
| `search:read` | search, indexes |
| `geocode:read` | geocode, autocomplete |
| `routing:read` | routing |
| `data:read` | data catalogue |
| — (admin token) | admin keys, usage |

## Rate limiting & usage

Postgres fixed-window counters (`api_rate_counters`), per-key
`rate_limit_rpm` (default 600). Exceeding returns `429` +
`Retry-After`. Every request is metered into `api_usage_events`;
`GET /v1/usage?since_hours=24` (admin token) returns the rollup.
Fixed windows allow ~2× burst at boundaries — documented limitation.

## Endpoint map

Gateway-owned:
- `GET /health`, `GET /v1/system/{health,capabilities,version}`
- `GET /v1/data/{datasets,releases,releases/{key},raster}`,
  `GET /v1/data/artifacts/{id}` (immutable download + sha256/ETag/304)
- `GET /v1/styles`, `/v1/styles/{name}`
- Admin: `POST /v1/admin/keys`, `POST /v1/admin/keys/{id}/revoke`,
  `GET /v1/admin/keys`, `GET /v1/usage`

Proxied (path-prefix forward, request-id propagated, upstream errors
sanitized — no locators/stack traces):
- `/v1/tiles/*` → tile service (`/tiles/*`, `/dynamic/*`)
- `/v1/search*`, `/v1/geocode/*`, `/v1/autocomplete`, `/v1/indexes*`
  → search service
- `/v1/routing/*` → routing service
- `/v1/raster/*` → raster service

## Python SDK

```python
from meridian.gateway.client import MeridianClient
mc = MeridianClient("http://127.0.0.1:8800", api_key="mrk_d_...")
mc.search("bern")
mc.geocode_forward("Bern", limit=5)
mc.route({"profile": "...", "coordinates": [...]})
mc.tilesets(); mc.raster_tilesets(); mc.datasets(); mc.styles()
```

## Error model

```json
{"error": {"code": "unauthorized|forbidden|rate_limited|not_found|
                    upstream_unavailable|internal", "message": "...",
           "request_id": "..."}}
```

`x-request-id` is echoed on every response; `x-ratelimit-limit` on
authenticated ones.

## CORS

`MERIDIAN_CORS_ORIGINS` (comma-separated). Dev default allows
`localhost:8000/8080` only — never implicit `*`.
