# Self-Hosted Deployment (M8 / GEO-0010)

Meridian deploys as one Docker image with per-service commands, fronted
by a single nginx origin. Only the `web` service publishes a **non-loopback**
host port. PostGIS (and the tile service, for operator Range smoke) bind
`127.0.0.1` only. The unauthenticated tile process must not be reachable
from other hosts.

## Architecture

```
browser ──> web (nginx :8080) ──static──> renderer dist + config.js
                │
                └──/v1/*──> gateway :8800 ──> tile :8787
                                          ──> search :8790
                                          ──> routing :8791
                                          ──> raster :8792
                        all ──> postgis (canonical DB, api_keys, usage)
                        app services ──> /data volume (artifacts + raster cache)
```

## Prerequisites

- Docker + Compose v2.
- ~4 GB RAM recommended (rasterio/GDAL image is large).

## Quickstart

```bash
git clone <repo> && cd meridian-geospatial-platform
cp .env.deploy.example .env.deploy
$EDITOR .env.deploy          # replace CHANGE_ME_* with openssl rand -hex 32
docker compose -f docker-compose.deploy.yml --env-file .env.deploy up -d --build
```

All Python services share one image tag (`meridian-app:${MERIDIAN_VERSION}`);
Compose builds it once. `migrate` runs once and exits; upstream tile/search/
routing/raster must pass `/health` before the gateway starts; nginx waits for
a healthy gateway. Example placeholder secrets are rejected when
`MERIDIAN_DEPLOY_SECRET_GUARDS=1` (enabled in the deploy compose file).

Open `http://localhost:8080` (or `MERIDIAN_WEB_PORT`).

## First-run checklist

1. **Apply migrations** — automatic via the `migrate` service.
   Verify: `docker compose -f docker-compose.deploy.yml exec postgis \
     psql -U meridian -d meridian -c '\dt'`
2. **Issue an operator key** — inside any app container or locally with
   the same env:
   ```bash
   docker compose -f docker-compose.deploy.yml exec gateway \
     python -m meridian apikey create --label operator \
       --scopes map:read search:read geocode:read routing:read data:read \
       --rate-limit-rpm 6000
   ```
   The raw `mrk_live_*`/`mrk_d_*` secret is printed **once**.
3. **Issue a browser key** — same command with
   `--scopes map:read search:read geocode:read routing:read` and a
   generous `--rate-limit-rpm` (interactive maps issue hundreds of tile
   requests per minute; 300 rpm is too low — use ≥6000 for dev).
   Pass `--allowed-origins https://your.public.host` (and
   `POST /v1/admin/keys` `allowed_origins`) so the key in `config.js`
   is rejected from other browser Origins. A leaked publishable key
   can still be used by a non-browser client that spoofs `Origin`;
   it cannot mint admin keys, write canonical data, or skip rate
   limits. Do not put an operator key (empty `allowed_origins`) in
   `MERIDIAN_BROWSER_API_KEY`.
4. **Set `MERIDIAN_BROWSER_API_KEY`** in `.env.deploy`, then
   `docker compose -f docker-compose.deploy.yml up -d webdist web` to
   re-render `config.js`.
5. **Load pilot data** — nothing is preloaded. Use the documented
   acquisition/extract/propose/publish workflows
   (`docs/architecture/INTERNAL_API.md`, task packets) or restore a
   backup (below). Without data the map boots but has no tiles.

## Configuration

See `.env.deploy.example`. Notable:

| Var | Purpose |
|---|---|
| `MERIDIAN_VERSION` | image tag for shared `meridian-app` (default `dev`) |
| `MERIDIAN_ADMIN_TOKEN` | sole credential for `/v1/admin/*`, `/v1/usage`, `/v1/raster/cache` (header `X-Admin-Token`; no API key); ≥32 chars when deploy guards are on |
| `MERIDIAN_PG_PASSWORD` | Postgres password; ≥32 chars when deploy guards are on |
| `MERIDIAN_POSTGIS_MEM_LIMIT` | cgroup memory cap for PostGIS (default `2g`) |
| `MERIDIAN_GATEWAY_MEM_LIMIT` | cgroup memory cap for gateway (default `1g`) |
| `MERIDIAN_APP_MEM_LIMIT` | cgroup memory cap per app worker service (default `768m`) |
| `MERIDIAN_GATEWAY_AUTH` | `on` required outside local dev |
| `MERIDIAN_GATEWAY_WORKERS` | uvicorn workers (rate limits are Postgres-backed, safe >1) |
| `MERIDIAN_CORS_ORIGINS` | browser origins allowed by the gateway |
| `MERIDIAN_USAGE_RETENTION_DAYS` | usage-event retention (default 30) |
| `MERIDIAN_MAX_BODY_BYTES` | request body cap (default 4 MiB) |
| `MERIDIAN_RASTER_CACHE_MAX_MB` | per-worker raster tile cache cap |
| `MERIDIAN_BROWSER_API_KEY` | restricted key rendered into `config.js` |
| `MERIDIAN_PUBLIC_API_URL` | `""` = same origin (recommended) |
| `MERIDIAN_TRUST_PROXY` | `1` to honour `X-Forwarded-For` (only behind nginx) |
| `MERIDIAN_AUTH_FAIL_PER_IP_RPM` | in-process failed-auth cap per IP (default 60) |
| `MERIDIAN_AUTH_NEG_TTL_S` | unknown-key negative cache TTL (default 2) |

nginx (`deploy/nginx.conf`, included from http `conf.d`) applies
`server_tokens off`, `limit_req`/`limit_conn` on `/v1/` and static
files, gzip for JS/CSS, security headers (including a CSP matched to
`index.html`), and split `proxy_read_timeout` values for large
`/v1/data/*` downloads vs interactive API calls.

Effective per-IP nginx limits (before the gateway per-key rpm cap):

| Path | Zone | Rate | Burst | Concurrent connections |
|---|---|---|---|---|
| `/v1/tiles/` (MVT, TileJSON, dynamic MVT, PMTiles Range) | `meridian_tiles` | 100 req/s | 300 | 64 |
| `/v1/raster/tilesets/{key}/{z}/{x}/{y}.{png,webp,terrarium}` | `meridian_tiles` | 100 req/s | 300 | 64 |
| other `/v1/` (auth, search, geocode, routing, admin, catalogue, raster metadata, data downloads) | `meridian_v1` | 10 req/s | 20 | 16 |
| static map shell (`/`) | `meridian_static` | 50 req/s | 100 | — |

The 100 req/s tile zone matches the browser-key guidance of
`--rate-limit-rpm ≥ 6000`; tile locations use `limit_req ... burst 300
nodelay` and `limit_conn ... 64`. nginx rejects excess `limit_req` and
`limit_conn` hits with **429** and a JSON body matching the gateway
error envelope (`error.code=rate_limited`). Tune by editing the
`limit_req_zone` rates and the matching `limit_req`/`limit_conn`
values in `deploy/nginx.conf`, then recreating the `web` container.
Clients that share one public IP (NAT, campus, carrier) share these
per-IP buckets.

The live-stack CI job validates these limits through the nginx front
door with `e2e/live_burst.mjs` (#145): 200 `Range` requests on
`/v1/tiles/...` issued within 2 s from one client must all be answered
without 429/503 (the integration fixture has no activated tileset, so the
honest tile-service response is 404), and a burst of invalid-key
requests must still be throttled with the gateway's 429 JSON envelope
(`too many failed authentication attempts`). `nginx -t` runs in the
`deployment-config` CI job.

`webdist` copies the image's built web assets into the `webroot` volume,
then generates `config.js` with `scripts/render_browser_config.py`
(JSON-encoded env values). The runtime file is written last so it wins.
`.dockerignore` excludes `renderer/public/config.js` and `renderer/dist`
from the build context, so a local browser key is not copied into the
image. The admin token must never appear in browser config.

Public **HTTPS** is not terminated inside the default compose file; use
the supported outer proxy profile in [`docs/deployment/TLS.md`](TLS.md)
(Caddy or nginx + ACME) and set `MERIDIAN_TRUST_PROXY=1` on the gateway.

## Persistence & backup

- `pgdata` — canonical DB. Backup: `pg_dump` inside the postgis
  container; restore: `psql` into a fresh volume.
- `meridian-data` — `/data/artifacts` (object-store root,
  `MERIDIAN_STORE=local:///data/artifacts`) and `/data/raster-cache`.
  Artifacts are content-addressed; back up the whole volume.
- `webroot` — generated static files; disposable, rebuilt by `webdist`.

Migrations are forward-only and recorded in `schema_migrations`;
roll back by restoring a DB backup, not by editing applied files.

## Operations

- Health: `GET /healthz` (nginx), `GET /health` and `/v1/system/health`
  (gateway), per-service `/health` on the internal network.
- Metrics: scrape the **gateway** on the compose network
  (`http://gateway:8800/metrics`), not the public nginx port.
  `/metrics` is admin-gated. Tile/search/routing/raster have no
  scrape endpoint. Recommended: `MERIDIAN_GATEWAY_WORKERS=1` so one
  process owns the counters; if you keep the compose default of 2,
  filter Prometheus by the `worker` pid label. Smoke check (internal
  network only):

  ```bash
  docker compose -f docker-compose.deploy.yml exec gateway \
    python -c "import os,urllib.request as u; r=u.Request('http://127.0.0.1:8800/metrics',headers={'X-Admin-Token':os.environ['MERIDIAN_ADMIN_TOKEN']}); print(u.urlopen(r).read()[:200])"
  ```

  A Prometheus sidecar on the compose network should scrape
  `gateway:8800/metrics` with the `X-Admin-Token` header. nginx does
  not forward `/metrics`.
- Logs: `docker compose -f docker-compose.deploy.yml logs -f <svc>`.
  Deploy services use the `json-file` driver with `max-size=10m` /
  `max-file=5` so container stdout cannot grow without bound.
- Usage retention (cron on the host or a scheduled container):
  ```bash
  docker compose -f docker-compose.deploy.yml exec gateway \
    python -m meridian usage prune --days 30
  ```
- Graceful shutdown: compose `stop` sends SIGTERM; uvicorn drains.
- Do **not** run the pytest suite inside the deployment database —
  tests require a disposable `*_test` database.

## Data and licence boundaries

Only publish datasets whose licence evidence permits the intended
use (`docs/data/DATA_AND_LICENSING_POLICY.md`). Raster attribution is
served per tileset (`X-Attribution` header, tileset metadata) and
shown in the map UI — do not strip it.

## Limitations

- Fixed-window rate limiting allows ~2× burst at window boundaries
  (ADR-0015); move to sliding-window if that matters.
- Single-node compose deployment; no HA. TLS terminates per
  [`docs/deployment/TLS.md`](TLS.md) — not inside the default `web`
  container.
- Pilot coverage only — see `benchmarks/RESULTS_M8.md`.
