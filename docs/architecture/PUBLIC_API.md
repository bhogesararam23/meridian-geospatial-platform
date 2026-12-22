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

Every `/v1/*` request except preflight, `/health`, and the admin
surface requires an API key:

```
Authorization: Bearer mrk_d_<secret>
# or
X-Api-Key: mrk_d_<secret>
```

Publishable (browser) keys set `allowed_origins` to the map's
origin(s). Requests must send a matching `Origin` or `Referer`.
Operator keys leave `allowed_origins` empty (no binding). Optional
`daily_quota` counts `api_usage_events` for the UTC day.

The raw secret must match `mrk_[dsl]_[A-Za-z0-9_-]{32,64}` or the
gateway returns **401 without opening a database connection**. Unknown
hashes are negatively cached (`MERIDIAN_AUTH_NEG_TTL_S`, default 2s).
Failed authentications are counted per client IP
(`MERIDIAN_AUTH_FAIL_PER_IP_RPM`, default 60); excess returns **429**.
(The pytest process disables this counter unless
`MERIDIAN_AUTH_FAIL_UNDER_TEST=1`.)
`X-Forwarded-For` is used only when `MERIDIAN_TRUST_PROXY=1`. nginx
`limit_req` / `limit_conn` on `/v1/` is the first layer
(`deploy/nginx.conf`): tile, PMTiles, and raster-tile paths allow
100 req/s per IP (burst 300); remaining `/v1/` paths stay at 10 req/s
(burst 20). Excess nginx hits return 429 with the gateway JSON error
envelope. See `docs/deployment/SELF_HOSTED.md`.

Keys are issued by operators only — `meridian apikey create|list|revoke`
or `POST /v1/admin/keys` with `X-Admin-Token` (`MERIDIAN_ADMIN_TOKEN`)
**alone** (no API key). Missing `X-Admin-Token` → `401`; wrong or
unset `MERIDIAN_ADMIN_TOKEN` → `403`. Admin routes skip API-key
verification, scopes, rate limits, and usage metering so the first
key can be issued over HTTP. Only `sha256(key)` is stored; the raw
secret is shown once at creation.

`MERIDIAN_GATEWAY_AUTH=off` disables **API-key** auth on data-plane
routes — **dev only**. `/v1/admin/*`, `/v1/usage`, and `/v1/raster/cache`
still require a valid `X-Admin-Token` matching `MERIDIAN_ADMIN_TOKEN`
(401 if the header is absent, 403 if it does not match or the env
token is unset). Startup logs a warning when auth is off and
`MERIDIAN_GATEWAY_BIND` is not loopback.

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
`rate_limit_rpm` (default 600). Exceeding returns `429` with
`Retry-After` (seconds) plus `X-RateLimit-Limit` /
`X-RateLimit-Remaining: 0`. Successful authenticated responses send
`X-RateLimit-Limit` and `X-RateLimit-Remaining` (`max(0, limit-used)`
from `check_and_increment`; when `MERIDIAN_RATELIMIT_RESERVE` > 1
this remaining value is an in-process estimate). CORS exposes those
headers. Auth, rate-limit upserts, and `touch_key` run in Starlette's
threadpool against a bounded process-local pool
(`MERIDIAN_GATEWAY_POOL_SIZE`, default 8) — not on the event loop,
and not a new TCP session per request. Usage events are queued and
flushed in batches on that same pool (best-effort; drops if the
queue is full). Successful API-key lookups stay cached for
`MERIDIAN_AUTH_CACHE_TTL_S` (default 2s); with `--workers` > 1 a
revoke is instant only in the worker that handled it.

Every request is metered into `api_usage_events`;
`GET /v1/usage?since_hours=24` (admin token) returns the rollup.
Fixed windows allow ~2× burst at boundaries — documented limitation.

Usage retention is operator-controlled: `api_usage_events` and stale
`api_rate_counters` windows grow without bound otherwise. Run
periodically (cron/systemd):

```bash
python -m meridian usage prune --days 30 --batch 5000   # MERIDIAN_USAGE_RETENTION_DAYS default
python -m meridian usage prune --dry-run               # report only
```

Deletion is batched and transaction-safe; active keys and current
rate windows are never touched.

## Request limits & streaming

- Request bodies are capped at `MERIDIAN_MAX_BODY_BYTES`
  (default 4 MiB). Oversized bodies are rejected with `413` before
  buffering; `Content-Length` is not trusted — the body is counted
  as it streams.
- Proxied responses are **true streaming** (`StreamingResponse`):
  upstream bytes are forwarded incrementally, never fully buffered.
  `Content-Length`, `ETag`, `Accept-Ranges`, `Content-Range`,
  `Cache-Control` and 206/304 semantics are preserved; HEAD works;
  upstream streams close on completion, client disconnect and
  cancellation. Usage metering finalizes only after the stream ends.

## Information exposure

- `/v1/raster/cache` statistics are restricted to the admin token —
  ordinary `map:read` keys receive `403`. Public stats contain no
  filesystem paths.
- Proxied upstream errors are sanitized: no stack traces, storage
  locators, absolute paths or secrets. Every response carries
  `x-request-id`; error payloads include `request_id`.
- Admin token comparison is constant-time.

## TypeScript SDK

`sdks/typescript/` — typed `MeridianClient` (search, geocode,
autocomplete, route, matrix, isochrone, map-match, tilesets, raster,
catalogue, styles, system). Node + browser, `fetch` injectable,
`AbortSignal`, typed errors, idempotent-only retries. Not published
to npm.

```ts
import { MeridianClient } from "@meridian/sdk"; // or ./dist
const mc = new MeridianClient({ baseUrl, apiKey });
await mc.search("Zurich");
```

## Endpoint map

Gateway-owned:
- `GET /health`, `GET /v1/system/{health,capabilities,version}`
- `GET /v1/data/{datasets,releases,releases/{key},raster,coverage}`,
  `GET /v1/data/artifacts/{id}` (streamed; Range/206; checksum from
  the DB row, not re-hashed on GET; ETag/304)
- `GET /v1/data/coverage` — per-family coverage summary (vector tiles,
  raster tiles, routing graph, search index) with zoom ranges, counts
  and bounds where structurally known; `data:read` scope. Vector-tile
  bounds are the union of tile footprints at the archive's finest
  zoom (padded to tile edges), `null` for archives predating bounds
  recording.
- `GET /v1/styles`, `/v1/styles/{name}`
- Admin: `POST /v1/admin/keys`, `POST /v1/admin/keys/{id}/revoke`,
  `GET /v1/admin/keys`, `GET /v1/admin/native` (cached Go worker
  probe; not on the public `/v1/system/version` path), `GET /v1/usage`
- `GET /v1/system/version` returns `{version, api}` only.

Proxied (path-prefix forward, request-id propagated, upstream errors
sanitized — no locators/stack traces):
- `/v1/tiles/*` → tile service (`/tiles/*`, `/dynamic/*`)
- `/v1/search*`, `/v1/geocode/*`, `/v1/autocomplete`, `/v1/indexes*`
  → search service
- `/v1/routing/*` → routing service
- `/v1/raster/*` → raster service

## Python SDK

`sdks/python/` — stdlib-only `meridian_client.MeridianClient` (path-segment
encoding, redirect refusal, idempotent retries). Not published to PyPI.
The old `meridian.gateway.client` import is a deprecated shim that
re-exports this package.

```python
from meridian_client import MeridianClient
mc = MeridianClient("http://127.0.0.1:8800", "mrk_d_...")
mc.search("bern")
mc.geocode_forward("Bern", limit=5)
mc.route([(7.44, 46.95), (8.54, 47.37)], profile="car")
mc.tilesets(); mc.raster_tilesets(); mc.datasets(); mc.styles()
```

## Error model

```json
{"error": {"code": "unauthorized|forbidden|rate_limited|not_found|
                    validation_error|upstream_unavailable|internal",
           "message": "...", "request_id": "..."}}
```

`x-request-id` is set on every response. A client-supplied
`X-Request-Id` is used only if it matches `[A-Za-z0-9._-]{1,64}`;
otherwise the gateway mints a fresh 16-hex id. `x-ratelimit-limit`
is sent on authenticated responses.

## Metrics

`GET /metrics` (Prometheus text 0.0.4) is **not** under `/v1/` and is
not proxied by nginx. It requires `X-Admin-Token`. Every series
includes a `worker` label (OS pid) so two uvicorn workers in one
container do not look like counter resets. Tile/search/routing/raster
increment in-process counters but **do not** expose `/metrics`; only
the gateway is scrapeable.

## CORS

`MERIDIAN_CORS_ORIGINS` (comma-separated). Dev default allows
`localhost:8000/8080` only — never implicit `*`.
