# GEO-0013 execution queue

Statuses: NOT STARTED, INVESTIGATING, IMPLEMENTING, TESTING, REVIEW REQUIRED, BLOCKED, COMPLETE.

COMPLETE requires integration evidence, not only code.

## P0 — Release data plane

| Item | Priority | Depends on | State | Files | Tests | Evidence | Last action | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Licence gate without retaining assertion payloads | P0 | none | TESTING | `meridian/release/engine.py` | `tests/test_release_bounded.py` | SQL gate runs before state load. Messages match `_check_gates`. Assertion `subject_id` compared as text. Quality result is `quarantined`. Scopes above 2000 entities use batched GeoJSON. Parquet/GeoPackage refused at that size. `python -m unittest tests.test_release_bounded tests.test_release_stream tests.test_storage.LocalStoreTest` — 14 OK. Database release tests NOT RUN (they truncate the pilot). | Implemented `_check_gates_sql` and `_build_bounded` | Commit, then run the gate against a scratch database, not port 55432 `meridian` |
| GeoJSON byte contract | P0 | none | COMPLETE | `meridian/release/engine.py` | `tests/test_release_stream.py` | Streamed FeatureCollection matches `_canonical_json`. Re-run this session: OK | Re-ran with the gate change | Keep |
| GeoParquet / GeoPackage memory | P0 | licence gate | IMPLEMENTING | `meridian/release/engine.py` | `tests/test_release_bounded.py` | Large scopes raise instead of building an in-memory table. No streaming writer exists for those formats | Refusal added | Measure a small parquet export and record the library limit; do not claim streaming |
| Local object storage streaming | P0 | none | COMPLETE | `meridian/storage/__init__.py` | `tests/test_storage.py`, `tests/test_storage_stream.py` | `put()` hashes existing objects with `sha256_file`. 48 MiB `put_file` tracemalloc peak under 6 MiB. Windows `file:///` corrupt-object test uses `_local_path`. 20 storage tests OK | Fixed `read_bytes` on republish | Keep |
| S3 multipart and checksum | P0 | local contract | COMPLETE | `meridian/storage/__init__.py` | `tests/test_storage.py` | Live s3mock `127.0.0.1:59000`. Put, get, range, reuse, missing, read-back SHA-256, and a 9 MiB multipart `put_file` passed. CRC32 auto-checksums are disabled because s3mock rejected CompleteMultipartUpload. Failed uploads abort incomplete parts | Ran `S3StoreTest` against s3mock | Keep. This is s3mock, not AWS S3 |
| Release integration on the pilot | P0 | bounded builder | NOT STARTED | release artifacts | not the pilot-truncating suite | Previous GeoJSON was 33,286,543 bytes for `rel-m5-pilot-01` before this gate | Not rebuilt | Isolated build after the scratch-database gate test. Do not truncate `meridian` |

## P0 — Tiles

| Item | Priority | Depends on | State | Files | Tests | Evidence | Last action | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Disk spool review | P0 | none | COMPLETE | `meridian/tile/spool.py`, `meridian/tile/jobs.py` | `tests/test_tile_spool.py`, `tests/test_tile_assemble.py` | `ENCODE_EPOCH=disk-spool-1` forces a fresh encode. Cleanup removes the spool directory if encoding raises. 10 partitions, 0 replays, 0 rejections | Candidate workflow `18804e59-53bc-443d-8b01-d7ed20415d99` | Keep |
| Candidate tileset rebuild | P0 | spool review | COMPLETE | `benchmarks/build_spool_candidate.py`, `benchmarks/results/tile_spool_candidate.json` | PMTiles reader, HTTP range, browser | `rel-m5-pilot-01-spool-webmerc` status `built`. 459 tiles, z0–7, sha256 `30c1c5cca9c2a589f60e086c3eda713b000dada845e902066d7a1f88fc1f003f`, 18,080,848 bytes. Decoded MVT matches the active archive on all 459 tiles. Protobuf bytes differ. HTTP 206 `bytes 0-15/18080848`. Browser at zoom 4 decoded 12 tiles from the candidate. Peak RSS 967 MB, wall 256 s, 4 workers. Active archive sha unchanged. Not activated | Build and compare | Leave built until a byte-identical or explicitly approved swap |

## P0 — Search

| Item | Priority | Depends on | State | Files | Tests | Evidence | Last action | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `load_m9.py` execution | P0 | free ports | COMPLETE | `benchmarks/load_m9.py`, `benchmarks/results/load_m9_geo0013.json` | harness | 20 s trials, levels 1/4/8, zero errors. Gateway search 5.1 / 15.3 / 11.1 req/s. Direct search 12.1 / 38.4 / 39.0 req/s. Ports 8811, 8794, 8788. Database `meridian` on 55432 with `--allow-non-scratch`. Key created and revoked | Ran the harness | Keep the JSON |
| Latency investigation | P0 | harness run | COMPLETE | `meridian/gateway/server.py`, `benchmarks/results/load_m9_geo0013_after.json` | `tests/test_gateway_touch.py` plus the same harness | Auth connection is closed before the upstream call. Gateway search concurrency 8 went from 11.1 req/s, p99 1,602 ms to 15.9 req/s, p99 819 ms. Direct search concurrency 1 was slower on the second run, so the host was not identical. The rate-limit counter still updates on every request | Re-ran `load_m9.py` | Keep. Do not treat autocomplete's drop as a search-SQL regression |

## P1 — Routing

| Item | Priority | Depends on | State | Files | Tests | Evidence | Last action | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Persistent graph generation | P1 | storage contract | NOT STARTED | `db/migrations/0010_routing.sql`, `meridian/routing/` | routing tests | Table `routing_graph_generations` exists. Edges are rows, not one JSONB blob. Activation is one active row. Delaware is not yet published through a generation artifact workflow | Schema read | Load the existing Delaware graph via the catalogue, test activate and rollback, no absolute developer paths |
| Second road source | P1 | licence evidence | NOT STARTED | decisions | primary licence docs | OSM stays quarantined | Not started | Two lawful candidates or a documented refusal |

## P1 — Governance

| Item | Priority | Depends on | State | Files | Tests | Evidence | Last action | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Multi-source attribution | P1 | none | TESTING | `meridian/coverage.py` | `tests/test_coverage_attribution.py` | Served count is `sum(sv)`. Unserved is `sum(max(0, staged-served))` per cell. The database fixture in `tests/test_coverage_cells.py` was updated and NOT RUN, because that suite truncates the pilot | SQL changed in `f0c4542` | Run `tests/test_coverage_cells.py` on a scratch database |

## P2 — Raster, reliability, review

| Item | Priority | Depends on | State | Files | Tests | Evidence | Last action | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sentinel-2 scale and a lawful DEM | P2 | official docs | NOT STARTED | raster | fail-closed tests | Not re-checked this session | None | Read the product spec before changing offsets |
| Security, metrics, TLS, PITR | P2 | isolated restore | NOT STARTED | gateway, deploy | drills | No PITR drill. Do not claim one | None | Metrics and access checks that do not touch the pilot volume |
| Independent review | P1 | completed units | NOT STARTED | reviews | reviewer notes | No separate reviewer has reported on the SQL gate | None | Delegate read-only reviews when a worktree is available. Until then label reviews as not independent |

## Stop rule

Do not retire `rel-m5-pilot-01-adr0016-webmerc` until a spool candidate passes. Do not run pytest suites that call `truncate_canonical` against the pilot database.
