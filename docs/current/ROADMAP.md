# Evidence-based roadmap

**Purpose:** Sort work by what the repository can show, not by the milestone names alone.

**Last verified:** 2026-12-13. Historical milestone text remains in `docs/roadmap/ROADMAP.md`.

Identifiers below are the existing task ids. No new GEO id is opened here.

Known limitations and NOT-RUN items from this roadmap (and status/handoff prose) are indexed as GitHub issues in [docs/known-limitations.md](../known-limitations.md). That index tracks work; it does not mark items complete.

## 1. Implemented and verified on the local pilot

| Item | Evidence |
| --- | --- |
| Canonical tables and proposal pipeline | `db/migrations/0001_canonical_core.sql`, `meridian/canonical/` |
| SQL licence gate before payload load | `meridian/release/engine.py`, `tests/test_release_bounded.py` (run 2026-12-08, 3 tests OK, plus the stream test) |
| Content-addressed local and S3-compatible stores | `meridian/storage/__init__.py`. Live s3mock 9 MiB multipart passed on 2026-12-08. Not AWS S3. |
| ADR-0016 tile bins and a measured active archive | Active tileset `rel-m5-pilot-01-adr0016-webmerc`, 459 tiles |
| Disk spool candidates (1.2 + BUILD 1.3 `spool13`/`spool13r`), decoded equal to active, not activated | `docs/engineering/SPOOL_BYTE_IDENTITY.md` |
| Search harness on the 51,246-entity pilot | `benchmarks/results/load_m9_geo0013.json`, `benchmarks/results/load_m9_geo0013_after.json` |
| Gateway closes its database connection before the upstream call | `017ee81`, second harness file |
| Served coverage is not `LEAST(staged, served)` | `meridian/coverage.py`. Unit check `tests/test_coverage_attribution.py`. Database fixture not run. |
| WebGL2 map can search without tiles | `renderer/src/main.js` |

## 2. Implemented, not fully verified in this pass

| Item | Gap |
| --- | --- |
| Delaware routing generation in Postgres | Rows exist (167,746 nodes, 334,879 edges). Package artifact published to object store (`stats.package`); online path still uses rows. Offline route measured ~84.5 km Wilmington→Dover. |
| Raster catalogue and Sentinel-2 path | Code is in `meridian/raster/`. Scale and offset were not re-checked against the official product metadata. |
| Self-hosted compose | `docker-compose.deploy.yml` and `docs/deployment/SELF_HOSTED.md`. The deploy stack on port 8080 was observed earlier and was not rebuilt for this audit. |
| SDKs | `sdks/python` (`meridian_client`), `sdks/typescript`. Not published. |
| `tests/test_coverage_cells.py` | Updated for the new served count. Not executed, because it truncates canonical tables. |

## 3. Partially implemented

| Item | What is missing |
| --- | --- |
| GEO-0013 release memory | Parquet and GeoPackage still materialise a table. They are refused above 2,000 entities instead of streamed. |
| Tile publication | `spool13` is `built` (sha `b33c8ed0…`); twin confirms stability. Not activated — vs active still compressed-byte diverge / decode match. |
| Search performance | Gateway concurrency 8 improved. Rate-limit reserve batches exist (`MERIDIAN_RATELIMIT_RESERVE`, default 1). Search SQL was not rewritten. |
| Coverage attribution | Cell aggregates no longer clip served counts; `append_points` can upsert deltas. Still does not list source records separately from canonical entities. |
| Routing generations | Schema + package publish + opt-in Rust mrgbin. Online serving still loads edge rows by default. |

## 4. Designed, not implemented as a serving path

| Item | Design |
| --- | --- |
| ADR-0005 physical partitioning | Deferred. H3 and S2 are not the canonical partition. |
| ADR-0009 self-hosted inference | Header says proposed. No inference service is in `meridian/`. |
| Point-in-time recovery | Mentioned in task packets. No recovery drill is recorded. |
| TLS profile | Not exercised in this audit. |

## 5. Not designed far enough to build

A second lawful road source. OSM stays quarantined until ADR-0008's legal gate is actually satisfied. No new source was admitted in this documentation pass.

## 6. Blocked or deliberately not done

| Item | Why |
| --- | --- |
| Activate spool (`spool-webmerc` or `spool13-webmerc`) | Decoded tiles match. Compressed bytes differ vs active. Owner approval or 1.3 serving rebuild required. |
| Run truncating tests on the pilot | `tests/db_util.py` truncates canonical tables. |
| Treat 114,631 entities or 13.5 million GeoNames rows as the local pilot | Those counts are a different database, recorded in `benchmarks/RESULTS_M9.md`. |

## 7. Deprecated as a current claim

Reading `PROJECT_STATUS.md` "immediate priorities" items 1 and 2 as if the canonical schema and CRS rules were still only drafts. The schema and `meridian/canonical/geometry.py` exist. The priorities list is historical.

## GEO task state, unchanged as history

| Id | How to read it |
| --- | --- |
| GEO-0001 | Architecture and research. Documents under `docs/architecture/` from that task are the blueprint. |
| GEO-0009 | Closed in `PROJECT_STATUS.md` as M7. Residuals called out there were not re-tested here. |
| GEO-0011 | M9. Still not a completed global platform. Its worklog is the regional-load record. |
| GEO-0012 | Map product: search, place card, directions, saved state. Renderer code is the implementation. |
| GEO-0013 | Data plane. `tasks/active/GEO-0013/EXECUTION_QUEUE.md` is the engineering ledger. This roadmap does not replace that ledger. |
