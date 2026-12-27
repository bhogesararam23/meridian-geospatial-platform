# Current implementation record

**Purpose:** Describe Meridian as it exists in this repository, using source, schemas, tests, and recorded command output.

**Scope:** The Python package `meridian/`, the renderer under `renderer/`, migrations in `db/migrations/`, the gateway, and the measurements cited below.

**Last verified:** 2026-12-13, against commit `1528af6d5fef8712a686c3f074cb35759346afea` on `main`. Later documentation commits do not change runtime behaviour.

**Not this document:** The historical blueprint in `docs/MERIDIAN_MASTER_PROJECT_REPORT_v0.1.md` and the milestone narrative in `docs/roadmap/ROADMAP.md`. Those remain as history. Where they disagree with this directory, this directory is the current record.

## How to read the set

| Document | What it is |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Planes, processes, and the paths a request actually takes |
| [DATA_MODEL.md](DATA_MODEL.md) | Canonical tables, licence gates, coverage counts |
| [ENGINES.md](ENGINES.md) | Search, routing, tiles, raster, coverage |
| [API.md](API.md) | HTTP surfaces that exist in the servers |
| [STORAGE.md](STORAGE.md) | Postgres, the local object store, and the S3-compatible store |
| [OPERATIONS.md](OPERATIONS.md) | How a local stack is started, and what was actually run |
| [ROADMAP.md](ROADMAP.md) | Work sorted by evidence, not by the old milestone names alone |
| [ADR_AUDIT.md](ADR_AUDIT.md) | Each ADR header versus the code that implements it |

## Two databases, two counts

Do not merge these figures.

| Record | Where | What was counted |
| --- | --- | --- |
| Local pilot | Postgres database `meridian` on `127.0.0.1:55432`, container `meridian-geospatial-platform-postgis-1` | `SELECT count(*) FROM entities` returned 51246 on 2026-12-13. Active tileset `rel-m5-pilot-01-adr0016-webmerc`, 459 tiles, sha256 `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9`. |
| Earlier regional load | Described in `benchmarks/RESULTS_M9.md` | 114,631 entities and a GeoNames staging load of about 13.5 million features. That is not the local pilot. |
| NL operator e2e | Postgres database `meridian_nl_e2e` on `127.0.0.1:55435`, container `meridian-nl-test-pg` | 23421 entities on 2026-12-27, including 80 bounded BGT buildings. Active tileset `rel-nl-admin-places-bgt-20261227T000553Z-webmerc`, 44 tiles, z0–8. This is not the local pilot. |
| GR operator e2e | Postgres database `meridian_gr_e2e` on `127.0.0.1:55435`, container `meridian-nl-test-pg` | 37074 GeoNames place entities on 2026-12-27. Search generation scope `gr`. This is not the local pilot and is not mixed with the NL e2e database. |

## Verification status

Commands cited in [OPERATIONS.md](OPERATIONS.md) were run on the machine that holds this checkout. Tests that truncate canonical tables were not run against the pilot database. A test that exists in `tests/` is not the same thing as a test that was executed here.
