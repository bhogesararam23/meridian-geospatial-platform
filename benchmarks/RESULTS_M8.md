# RESULTS_M8 — Public Provider & Developer Platform (GEO-0010)

Self-hostable developer preview. All evidence below was actually run;
nothing is extrapolated. Dates: 2026-12-03 → 2026-12-04.

## Delivered

- **Gateway** (`meridian/gateway/`): FastAPI `/v1` surface, sha256 API
  keys (scopes, expiry, revocation), Postgres fixed-window rate limits,
  usage metering, admin token (`secrets.compare_digest`), sanitized
  errors, `x-request-id` everywhere.
- **Hardening** (`2a69ef6`, `d10ed3e`, `620fc57`): true streaming
  proxy (64 KiB chunks, range/206/304/HEAD preserved, upstream closed
  on completion/disconnect/cancel, metering after stream end);
  `MERIDIAN_MAX_BODY_BYTES` cap counted while streaming; `indexes`→
  `search:read` scope; CORS outermost fix; `/v1/raster/cache` admin-
  gated with path-free stats; `usage prune` retention CLI.
- **SDKs**: Python `sdks/python` (`meridian_client.MeridianClient`); TypeScript
  `sdks/typescript/` (`@meridian/sdk`, typed client, 15 node:test
  cases, tsc clean, examples). Neither published. The former
  `meridian.gateway.client` import is a deprecated re-export shim.
- **Web map**: gateway-only via runtime `config.js`; search, routing,
  raster+DEM+hillshade, layer toggles, inspection, resize.
- **Deployment**: root `Dockerfile` (multi-stage, renderer built in
  image), `docker-compose.deploy.yml` (postgis+migrate+4 services+
  gateway+nginx web), `deploy/nginx.conf`, `.env.deploy.example`,
  `docs/deployment/SELF_HOSTED.md`.
- **E2E**: `e2e/run.mjs` Playwright/Chromium — 17/17 checks.

## Verified

| Check | Command | Result |
|---|---|---|
| Gateway unit+DB | `pytest tests/test_gateway.py` (meridian_test, host) | 18/18 |
| Same suite in deployed container | `docker compose exec gateway python -m unittest test_gateway` | 18/18 |
| Renderer unit | `cd renderer && npm test` | 46/46 |
| TS SDK | `cd sdks/typescript && npm test && npm run build` | 15/15, tsc clean |
| Browser E2E | `cd e2e && node run.mjs` (live :8090→:8800) | 17/17 |
| Deploy stack | `docker compose -f docker-compose.deploy.yml up -d --build` | all healthy |
| Same-origin API | `curl :8080/v1/system/health` (Bearer key) | 200, 4 upstreams ok |
| Auth gates | no key→401, bad scope→403, revoked→403, admin token required | verified |
| Streaming/range | gateway tests + live Range GET on pmtiles | verified |

E2E checks: app boot, WebGL loop, search→camera, vector tiles via
PMTiles ranges, raster PNG + DEM Terrarium fetch+decode, hillshade
elevation decoded, routing 200, layer list, wheel zoom, resize,
raster-outage resilience, mobile viewport, zero third-party requests,
clean console.

## Performance evidence

- Concurrency smoke (earlier): 30 parallel `/v1/search` → 30/30 200,
  mean 2.4 s — upstream-bound, single worker. NOT a load benchmark.
- Browser key rate limit: 300 rpm produced 429s under real map tile
  load; raised to 6000 for dev (G2-1).
- Decode cost under software WebGL (swiftshader): cumulative decode
  ~370–485 s for ~55 tiles at z11.5 — CPU-bound raster decode, expected
  on CI-class hardware; real GPUs are far faster. NOT a production
  latency claim.

## NOT RUN / limitations

- No formal p50/p95/p99 load benchmark with multiple uvicorn workers —
  the fixed-window limiter is Postgres-atomic so multi-worker is safe,
  but throughput numbers are not measured. M9 task.
- Pilot PMTiles archive contains z8 tiles only (G2-5); world view shows
  raster layers, vector detail requires z≥8 over pilot AOIs.
- No TLS, no HA, single-node compose (G3-6).
- Fixed-window rate limiting ~2× boundary burst (ADR-0015).
- `api_usage_events` grows until `usage prune` is scheduled.
- Data catalogue lists registry metadata; pilot tile/raster content
  must be loaded via documented workflows — not preloaded in image.
