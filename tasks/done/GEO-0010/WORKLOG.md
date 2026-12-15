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

## 2026-12-03 — closeout pass
- Adversarial review G1 written (REVIEWS.md): 10 findings, top item
  G1-1 full-body buffering on proxied payloads (accepted-for-dev,
  streaming is production work).
- Concurrency smoke: 30 parallel search requests 30/30 200.
- RESULTS_M8.md + TASK.md acceptance checklist updated.
- Commits this session: 76b701b, 1487bc7, 64f748d, 2f62ba3 (+9f84c5e
  raster attribution fix under GEO-0009).

## 2026-12-04 — continuation packet execution (Stages A–H)

- Stage A: reconciled M7 doc drift; cache audit of
  `meridian/raster/cache.py` (per-process byte metrics, overwrite
  double-count, stats path leak — all fixed earlier this session).
- Stage C gateway hardening committed: `2a69ef6` streaming/body-limits/
  scopes/retention; `d10ed3e` CORS outermost; `620fc57` get_client
  import fix + deterministic admin-token test.
- Stage D: TS SDK `50b2ebf` (15 tests, tsc clean).
- Stage E: web map gateway-only `5a3ff1a`, dist build `06e9705`/`c1e5214`;
  engine minzoom fix `016a72e`; E2E harness `d0b775a` — 17/17 green.
- Stage F: deployment `453938e` — Dockerfile, compose.deploy, nginx,
  SELF_HOSTED.md. Live verified: all services healthy, /v1 proxied,
  /v1/system/health aggregates 4 upstreams, 18/18 tests in-container.
- Stage G/H: REVIEWS G1-update/G2/G3 written; RESULTS_M8 rewritten;
  HANDOFF.md created; GEO-0009 HANDOFF/RESULTS_M7 stale cache/E2E
  claims corrected; ROADMAP milestone names fixed.
- Incidents: deploy compose shares project name with dev compose —
  `up` recreated postgis without host port (dev :55432 went away);
  tests then ran inside deploy postgis `meridian_test` instead.
  Local gateway :8800 died at some point (not restarted — deploy stack
  supersedes for verification).
- Browser key `browser-dev` rate_limit_rpm 300→6000 (G2-1): real map
  tile load exceeds 300 rpm.
- Commits this session: d10ed3e, 016a72e, d0b775a, 620fc57, 453938e
  (+ earlier 06e9705, 5a3ff1a, 50b2ebf, 2a69ef6).
- NOT RUN: formal load benchmark; TLS; data reload into deploy DB
  (catalogue metadata present via migrations; tile/raster pilots not
  imported — documented).
