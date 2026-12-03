# GEO-0010 Worklog — M8 Public API Gateway

## 2026-12-03 — start (mid-GEO-0009 session)
- Pivoted from GEO-0009 closeout while meridian_test tile_build drained.
- Wrote ADR-0014 (gateway) + ADR-0015 (keys/rate-limit); commit 1f93126.
- Migration 0013_api_access.sql: api_keys, api_rate_counters,
  api_usage_events.
- meridian/gateway/: auth.py (keygen/hash/verify/scopes),
  ratelimit.py (fixed-window upsert counters + usage events +
  usage_summary), proxy.py (httpx prefix forwarding, timeouts,
  streaming, request-id, sanitized errors), catalogue.py (datasets/
  releases/artifacts/raster catalogue), server.py (FastAPI app,
  middleware auth+RL+metering, owned routes, admin endpoints).
- meridian/cli.py: `apikey create|list|revoke` operator commands.
- tests/test_gateway.py: 7 tests green on meridian_test.
- Fixes during bring-up: middleware/dispatch restructure (owned vs
  proxied families), catalogue dataset_releases↔releases type-join bug
  (R3-2), httpx 0.28 send(timeout=) kwarg removed -> request
  extensions (R3-3), window_start epoch-int -> timestamptz.
- Live verification :8800 against tiles:8787 search:8790 routing:8791
  raster:8792 — all families 200, auth 401/403/429 paths exercised,
  usage metering confirmed.
- Commits: 1f93126 (ADRs), 76b701b (gateway+tests+cli), 1487bc7
  (Python SDK), 64f748d (docs).

## Verification actually run
- `python -m unittest test_gateway` — 7/7 OK (meridian_test).
- `python -m unittest test_raster` — 16/16 OK after attribution join.
- Live curl matrix on :8800 — see session transcript; all green.
- MeridianClient smoke — all methods exercised against live gateway.

## Known limitations
- Fixed-window rate limits (~2x boundary burst) — ADR-documented.
- api_usage_events unbounded — retention job is ops task.
- No JS SDK, no deployment manifest, no load benchmark, no gateway
  adversarial review yet.
- /v1/indexes lacks explicit scope mapping (R3-4).
