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
