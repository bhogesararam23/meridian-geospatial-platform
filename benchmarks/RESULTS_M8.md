# RESULTS_M8 — Public API Gateway (GEO-0010, partial)

Dev-grade gateway per ADR-0014/0015. Evidence below is what was
actually run on 2026-12-03.

## Built
- `meridian/gateway/` — auth (sha256 keys, scopes, expiry/revocation),
  ratelimit (Postgres fixed-window counters + usage events), proxy
  (httpx prefix forwarding, streaming, timeouts, request-id, sanitized
  errors), catalogue (datasets/releases/artifacts/raster), server
  (FastAPI, middleware auth+RL+metering, admin endpoints).
- Migration `0013_api_access.sql`; CLI `meridian apikey *`;
  Python SDK `meridian.gateway.client.MeridianClient`;
  docs `docs/architecture/PUBLIC_API.md`.

## Verified
- Unit/DB: `tests/test_gateway.py` 7/7 on meridian_test
  (create/verify/revoke/expiry/scopes, rate-limit allow→deny,
  usage summary).
- Live smoke :8800 → upstreams :8787/:8790/:8791/:8792:
  `/v1/search?q=bern` 200, `/v1/tiles` 200, `/v1/raster/tilesets` 200,
  `/v1/data/datasets|releases|raster` 200, `/v1/styles` 200,
  `/v1/system/capabilities` 200; no-key → 401; bad scope → 403;
  admin endpoints gated by X-Admin-Token; usage rows recorded.
- MeridianClient exercised all methods live.
- Concurrency smoke: 30 parallel `/v1/search` requests — 30/30 200,
  mean 2.4 s (upstream-bound), single worker. NOT a load benchmark.
- Adversarial review: `tasks/active/GEO-0010/REVIEWS.md` (G1-1
  full-body buffering accepted-for-dev is the top residual).
- NOT RUN: load/latency benchmark of gateway hop; multi-worker
  concurrency test; JS SDK (absent); browser CORS check.

## Known limitations
- Fixed-window RL ~2× boundary burst (ADR-documented).
- api_usage_events unbounded (retention ops task).
- /v1/indexes lacks scope mapping (R3-4).
- No tile caching at gateway or upstream.
