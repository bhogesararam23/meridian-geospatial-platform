# Getting started without the pilot database

**Purpose:** Let someone clone the repository and run checks that do not need the development pilot or a private password.

**Last verified:** 2026-12-13. The commands in the "checks that do not need Postgres" section are the ones to copy. A full browser stack was not rebuilt for this page.

## What you need

- Git.
- Python 3.11 or newer (`pyproject.toml`).
- For database tests only: Docker, and a database whose name contains `test`. The CI workflow `.github/workflows/canonical-quality.yml` uses database `meridian_test` and the password `ci-only-password`. That password is for CI. Do not point it at a database that already holds data you care about.
- For the renderer tests: Node.js. `renderer/package.json` uses `node --test`.

You do not need `MERIDIAN_PG_PASSWORD` to read the code or to run the tests listed below.

## Install

From the repository root:

```text
python -m pip install -e .
```

Optional extract adapters:

```text
python -m pip install -e ".[extract]"
```

## Checks that do not need Postgres

PostGIS-backed tests fail loudly by default (`RuntimeError`) when no database is reachable. For offline runs without Postgres/Docker, set `MERIDIAN_PG_OPTIONAL=1` (or use the wrapper script `./scripts/test_offline.sh` / `.\scripts\test_offline.ps1`):

```text
MERIDIAN_PG_OPTIONAL=1 python -m pytest -q -p no:cacheprovider
python scripts/check_docs.py
```

On PowerShell:

```powershell
.\scripts\test_offline.ps1
```

`check_docs.py` exits 0 when there are no broken relative links or missing required documentation sections. Warnings do not fail the run.

## Checks that need a scratch database

`tests/db_util.py` truncates canonical tables. `assert_scratch_db` refuses a database name that does not contain `test`.

Do not set `MERIDIAN_PG_DB=meridian` on port 55432 for these tests. That is the local pilot.

```text
docker compose up -d postgis
```

Compose requires `MERIDIAN_PG_PASSWORD` in the environment or a `.env` file that is not committed. Create an empty database named `meridian_test` if you need the truncating suite. The compose file's default database name is `meridian`. Using that default for pytest will be refused by `assert_scratch_db` when the helper is called, and it will destroy pilot rows if a test skips that helper. Prefer the CI pattern: database name `meridian_test`.

## CI test behaviour (`MERIDIAN_REQUIRE_DB=1`)

In GitHub Actions (`.github/workflows/canonical-quality.yml`), CI runs against a throwaway PostGIS container (`meridian_test`) with `MERIDIAN_REQUIRE_DB=1` and `scripts/ci_assert_db_tests_ran.py`. If PostGIS is unreachable or PostGIS-backed tests skip silently, CI fails.

## Run the services

Each service is a separate process. The gateway proxies to the others. Defaults are in `docs/current/ARCHITECTURE.md`. Set `MERIDIAN_PG_*` to the database you intend, then for example:

```text
python -m uvicorn meridian.gateway.server:app --host 127.0.0.1 --port 8800
```

`MERIDIAN_GATEWAY_AUTH=off` skips API keys. Do not use that on a shared network. With auth on, create a key through the operator CLI (`meridian apikey create` in `meridian/cli.py`). The raw key is printed once.

The map is `renderer/public/index.html`. It calls `http://127.0.0.1:8800` unless `config.js` overrides it. CORS defaults include `http://127.0.0.1:8090`.

## What will not work on a fresh clone

- Search, tiles, and routing return empty or errors until a release, a search generation, a tileset, and a routing generation exist. This repository does not include the pilot database.
- `data/artifacts/` on a developer machine may hold local PMTiles. Those files are build products. Do not assume they are in Git or that they are licensed for redistribution. See `docs/licensing/DATASETS.md`.
- There is no root software `LICENSE`. See `docs/licensing/SOFTWARE.md`.

## Environment variables

| Variable | Used by |
| --- | --- |
| `MERIDIAN_PG_HOST` | `meridian/db.py`, default `127.0.0.1` |
| `MERIDIAN_PG_PORT` | default `5432` in code; compose maps `55432` |
| `MERIDIAN_PG_USER` | default `meridian` |
| `MERIDIAN_PG_PASSWORD` | required by `connect()` |
| `MERIDIAN_PG_DB` | default `meridian` |
| `MERIDIAN_STORE` | object store, `local://` or `s3://` |
| `MERIDIAN_S3_ENDPOINT` | S3-compatible tests |
| `MERIDIAN_GATEWAY_AUTH` | `off` disables key checks |
| `MERIDIAN_PG_OPTIONAL` | `1` skips PostGIS-backed tests when running offline without a database |
| `MERIDIAN_REQUIRE_DB` | `1` (set in CI) fails the run if PostGIS is unavailable or DB tests skip |
| `MERIDIAN_AUTH_CACHE_TTL_S` | key cache, default 2 seconds |
| `MERIDIAN_ADMIN_TOKEN` | admin and usage routes |
| `MERIDIAN_TILE_URL`, `MERIDIAN_SEARCH_URL`, `MERIDIAN_ROUTING_URL`, `MERIDIAN_RASTER_URL` | gateway upstreams |
| `MERIDIAN_RELEASE_FULL_STATE_MAX` | in-memory release threshold, default 2000 |
| `MERIDIAN_CORS_ORIGINS` | browser origins |

Do not commit `.env`.
