# Local operations that were actually used

**Purpose:** Repeat the checks that produced the numbers in this directory, and name the checks that were not run.

**Last verified:** 2026-12-13.

## Environment

- Windows, PowerShell, Python 3.13.
- Docker engine 29.8.0 when the daemon is running. The engine is not always up. Start Docker Desktop, then `docker start meridian-geospatial-platform-postgis-1`. Do not `docker compose down -v`.
- Pilot: `127.0.0.1:55432`, database `meridian`, user `meridian`. Password is `POSTGRES_PASSWORD` inside the container. Do not write it into Git.
- NL operator e2e (GEO-0015): `127.0.0.1:55435`, database `meridian_nl_e2e`, container `meridian-nl-test-pg`. Pytest uses `meridian_test` on the same port. Do not mix these with the pilot. On 2026-12-27 the active NL tileset after the BUILD_VERSION 1.4 rebuild was `rel-nl-admin-places-bgt-20261227T000553Z-b1.4-webmerc` (44 tiles, z0–8, pmtiles sha256 `7e67455ee2fae976bc01b03ab84eb89dfc4e999efd75a3814a71190ec7e50211`) and region `nl` v6. Search ranking 1.4 is query-time; comma queries such as `Bergen, Noord-Holland` return the matching province. Unnamed BGT buildings are tiled and omitted from search. Live gateway `:8800` and Playwright journey against renderer `:8090` passed after the four-tile load cap. Snapshot checks on that database: GeoNames admin code tables `current`; bounded BGT items URL `current` after GET fallback, without upstream size headers. `NL.zip` and BRK manifests were not in the current archive folder and were not probed.
- GR operator e2e (GEO-0015): same host/port, database `meridian_gr_e2e`. Do not pytest against it. Do not load GR into `meridian_nl_e2e`. On 2026-12-27 GeoNames `GR.zip` produced 37074 places, search scope `gr`, tileset `rel-gr-geonames-20261227T020131Z-webmerc` (72 tiles, z0–8), and region `gr` v1. Throwaway search on `:8793` resolved `Αθήνα` to Athens with Greek `matched_name`. GR gateway and browser journey were not run.
- JP operator e2e (GEO-0015): same host/port, database `meridian_jp_e2e`. Do not pytest against it. On 2026-12-27 GeoNames `JP.zip` produced 103771 places, search scope `jp`, tileset `rel-jp-geonames-20261227T172436Z-webmerc` (223 tiles, z0–8), and region `jp` v1. Throwaway search on `:8794` resolved `東京`, `大阪`, `京都`, and `Tokyo`. Region-filtered independent v2 recall was 0.7143 / hit@1 0.5714 on 7 positives; this is not global accuracy. JP gateway and browser journey were not run.
- EG operator e2e (GEO-0015): same host/port, database `meridian_eg_e2e`. Do not pytest against it. On 2026-12-27 GeoNames `EG.zip` produced 35031 places, search scope `eg`, tileset `rel-eg-geonames-20261227T213814Z-webmerc` (131 tiles, z0–8), and region `eg` v1. Throwaway search on `:8795` resolved `القاهرة` to Cairo with Arabic `matched_name`, and `الإسكندرية` to Alexandria. Region-filtered independent v2 recall was 1.0 / hit@1 1.0 on 2 positives; this is not global accuracy. EG gateway and browser journey were not run.
- Deploy compose, when present, uses host port 55433 and must not be confused with the pilot.
- `s3mock` from `docker-compose.yml` publishes `127.0.0.1:59000`.

## Commands that were run for the current record

Unit tests, 2026-12-13:

```text
python -m unittest tests.test_gateway_touch tests.test_coverage_attribution
```

Result: 4 tests, OK.

Search harness, twice, 20 seconds, levels 1, 4, 8, workloads `search,autocomplete,reverse,search_direct`, ports 8811 / 8794 / 8788, `--allow-non-scratch`, `--skip-tiles`:

```text
python benchmarks/load_m9.py --allow-non-scratch --duration 20 --levels 1,4,8 --skip-tiles --only search,autocomplete,reverse,search_direct --gateway-port 8811 --search-port 8794 --tile-port 8788 --out benchmarks/results/load_m9_geo0013_after.json
```

The first file is `benchmarks/results/load_m9_geo0013.json`. Both exited 0. The first run printed a traceback from the sampler thread because `/proc` is missing. The harness still finished. `_pg_pids` now returns an empty list when `/proc` is not a directory. The second run did not print that traceback.

Pilot entity count:

```text
docker exec meridian-geospatial-platform-postgis-1 psql -U meridian -d meridian -tAc "SELECT count(*) FROM entities"
```

Result on 2026-12-13: `51246`.

## Commands not run in this documentation pass

- Any test module that imports `truncate_canonical`, including `tests/test_coverage_cells.py` and `tests/test_release_db.py`.
- A full `python -m unittest discover`.
- PITR restore.
- Activation of `rel-m5-pilot-01-spool-webmerc` or `rel-m5-pilot-01-spool13-webmerc`.
- Deploy tile host port: loopback-only `127.0.0.1:${MERIDIAN_TILE_PORT:-8787}` (see `docker-compose.deploy.yml`). Do not publish tile on `0.0.0.0`.
- A fresh Delaware route timing.

## Documentation check

```text
python scripts/check_docs.py
```

Run this after editing markdown. It fails on broken relative links and on ADR numbers that have no file. It does not fetch external URLs.

## Secret handling

`.env` is not in Git. Compose refuses to start PostGIS without `MERIDIAN_PG_PASSWORD`. Gateway admin actions authenticate with `X-Admin-Token` matching `MERIDIAN_ADMIN_TOKEN` only (no API key). Benchmarks create an API key and revoke it in a `finally` block (`benchmarks/load_m9.py`). Do not commit the raw key.
