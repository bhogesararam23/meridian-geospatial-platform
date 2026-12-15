# GEO-0010 — Adversarial Review (gateway)

Scope: `meridian/gateway/{server,auth,ratelimit,proxy,catalogue,client}.py`,
migration `0013_api_access.sql`, `meridian/cli.py` apikey commands,
`tests/test_gateway.py`. Date: 2026-12-03.

## Review G1 — security & correctness

Method: line-by-line read + live smoke on :8800 against all upstreams.

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| G1-1 | MEDIUM | `proxy_request` buffers the full upstream body (`await resp.aread()`) — large `.pmtiles` archives load entirely into gateway memory per request. BIG_READ timeout (120 s) bounds duration, not bytes. | ACCEPTED for dev-grade; production needs true streaming (`StreamingResponse` over `aiter_bytes`) or a cache layer. Recorded in RESULTS_M8. |
| G1-2 | LOW | Proxied request bodies are fully buffered (`await request.body()`) with no size cap; routing/map-match payloads are small in practice. | ACCEPTED — add `Content-Length` cap when productised. |
| G1-3 | LOW | `/v1/indexes*` has no `FAMILY_SCOPE` entry → `required_scope` returns None → any valid key passes (search upstream anyway). | ACCEPTED — R3-4 carry-over; map `indexes`→`search:read` when productised. |
| G1-4 | INFO | Keys accepted via `Authorization: Bearer` or `X-Api-Key` header only — never query string, so keys can't leak into URL logs. Raw secret shown once; only sha256 stored; prefix stored for operator identification. | VERIFIED. |
| G1-5 | INFO | Admin endpoints require BOTH a valid API key (middleware) and `X-Admin-Token` — defence in depth; `/v1/usage` gated the same way. | VERIFIED live (403 without token). |
| G1-6 | INFO | Error model sanitizes upstream failures: transport errors → 503 `upstream_unavailable` with exception *type name only*; no locators, paths, or stack traces in any observed response. | VERIFIED. |
| G1-7 | LOW | `style_doc` 404 returns `request_id: "-"` (no middleware rid available in handler). | ACCEPTED — cosmetic; middleware still stamps `x-request-id` header. |
| G1-8 | INFO | CORS: explicit allowlist, `allow_credentials=False`, no wildcard; `MERIDIAN_CORS_ORIGINS` override documented. | VERIFIED. |
| G1-9 | INFO | Rate limiter is a single Postgres upsert (`INSERT .. ON CONFLICT .. count+1`) — atomic across workers; allow→deny verified at limit in tests. Fixed-window ~2× boundary burst is ADR-documented. | VERIFIED. |
| G1-10 | INFO | Usage metering records method/path/status/duration — `path` excludes query string, so no query PII; `record_usage` failures roll back and never break requests. | VERIFIED. |

## Concurrency smoke (dev hardware, loopback)

30 parallel `GET /v1/search?q=bern&limit=3` via ThreadPoolExecutor(10):
**30/30 HTTP 200**, mean 2422 ms, max 3414 ms, wall 8.25 s — latency is
dominated by the upstream search service, not the gateway hop. Single
uvicorn worker, no tuning. NOT a load benchmark — see RESULTS_M8.

## Residual risks
- True streaming for large artifacts (G1-1) before production tile/CDN.
- `api_usage_events` retention job (ops task, ADR-0015).
- No JS SDK; no deployment manifest; no CI job exercising the gateway.

---

## G1 update — post-hardening dispositions (2026-12-04)

All G1 findings re-verified against `2a69ef6`+:

| # | Original | Resolution | Evidence |
|---|----------|-----------|----------|
| G1-1 | full-body buffering | FIXED — `open_request` + `StreamingResponse` 64 KiB chunks; Content-Length/ETag/Accept-Ranges/Content-Range/Cache-Control/206/304/HEAD preserved; upstream closed on completion, disconnect, cancellation; metering finalizes after stream end | `test_proxy_streams_and_preserves_headers`, `test_range_request_forwarded`; live range GET through gateway |
| G1-2 | unbounded request bodies | FIXED — `MERIDIAN_MAX_BODY_BYTES` (default 4 MiB), counted while streaming, 413 before buffering, Content-Length not trusted | `test_body_limit_413`, `test_body_under_limit_passes_gate` |
| G1-3 | indexes scope | FIXED — `indexes`→`search:read` in FAMILY_SCOPE; regression tests for 401/403/allow | `test_indexes_requires_search_scope` |
| G1-7 | style 404 request id | FIXED — middleware request id now propagated into owned-route error payloads | code review + tests |
| G1-8 | CORS | FIXED + regression — access-control middleware was outermost so its direct responses bypassed CORSMiddleware (no ACAO on 401/403/429!). CORS re-registered outermost (`d10ed3e`) | browser E2E exercises authenticated cross-origin calls |
| — | cache stats path leak | FIXED — `/v1/raster/cache` is admin-token gated; public stats omit filesystem paths | `test_raster_cache_stats_admin_gated` |
| — | usage retention | FIXED — `python -m meridian usage prune [--days --batch --dry-run]`, batched txn deletes of old `api_usage_events` + stale `api_rate_counters` | `test_usage_prune_dry_run_and_real` |
| — | admin compare | FIXED — `secrets.compare_digest` for `X-Admin-Token` | code review |
| — | /v1/system/health 500 | FIXED — `get_client` import dropped in rewrite; regression test `test_system_health_200` (`620fc57`) | found by deploy smoke, verified in-container |

New issues found during hardening: none remaining open.

## G2 — developer experience & SDK review (2026-12-04)

Scope: `sdks/typescript/`, `meridian/gateway/client.py`, web app,
docs accuracy. Method: build + unit tests + live E2E.

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| G2-1 | MEDIUM | Browser key at 300 rpm cannot sustain interactive map use — a single z11 viewport issues ~200 raster tile requests plus vector/PMTiles traffic; E2E hit 429s. | DOCUMENTED — rate limits must be sized per key for tile workloads (SELF_HOSTED.md recommends ≥6000 rpm for browser keys); dev key raised to 6000. Consider exempting or separately budgeting tile families in M9. |
| G2-2 | LOW | TS SDK covers all gateway families; 15 node:test cases pass; tsc build clean; examples runnable (`examples/search-route.mjs`). | VERIFIED. |
| G2-3 | LOW | Python SDK unchanged and functional; heavy raster deps not required for API calls (client imports only httpx+stdlib). | VERIFIED. |
| G2-4 | INFO | Web app: search→camera, vector+raster+DEM render, routing 200, layer toggles, resize, mobile viewport, no third-party requests, clean console — 17/17 Playwright checks (`e2e/run.mjs`). | VERIFIED — see RESULTS_M8. |
| G2-5 | LOW | Pilot PMTiles archive physically contains z8 tiles only despite manifest claiming z0–8 — lower-zoom overview tiles were never written by the tile build. Vector rendering verified at z≥8; world-view shows raster only. | OPEN — tile-build defect carried to M9 backlog; E2E documents the constraint. |

## G3 — deployment & operational review (2026-12-04)

Scope: `Dockerfile`, `docker-compose.deploy.yml`, `deploy/nginx.conf`,
`.env.deploy.example`, `docs/deployment/SELF_HOSTED.md`.

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| G3-1 | HIGH (found+fixed) | `/v1/system/health` returned sanitized 500 in the deployed stack — `get_client` import lost in the streaming rewrite; unit tests didn't cover the route. | FIXED `620fc57` + regression test; verified `{"ok":true,...}` through nginx→gateway→all four upstreams. |
| G3-2 | MEDIUM | Compose YAML anchor `x-app-env` was defined after first use — invalid for strict parsers (docker compose accepted it, but portability risk). | FIXED — anchor moved to top; `docker compose config` clean. |
| G3-3 | LOW | `environment: *app-env` alias relies on YAML merge semantics; verified rendered env inside running container (all MERIDIAN_* present). | VERIFIED live. |
| G3-4 | LOW | Only `web` publishes a host port; internal services unreachable externally. Healthchecks on all five app services; `migrate` is a completed-once dependency; `webdist` renders `config.js` from env so no secrets in the image. | VERIFIED — `docker compose ps` all healthy; `curl :8080/` 200, `/config.js` rendered, `/v1/*` proxied. |
| G3-5 | INFO | Persistence: `pgdata` (DB), `meridian-data` (`/data/artifacts` store + `/data/raster-cache`), `webroot` disposable. Backup/restore documented. | DOCUMENTED. |
| G3-6 | LOW | No TLS termination, no HA, single-node — acceptable for self-hosted preview; documented in SELF_HOSTED.md limitations. | ACCEPTED. |
| G3-7 | INFO | 18/18 gateway tests executed INSIDE the deployed gateway container against `meridian_test` in the deploy PostGIS — proves image correctness, not just host runs. | VERIFIED. |
