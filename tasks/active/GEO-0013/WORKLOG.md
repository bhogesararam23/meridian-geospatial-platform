# GEO-0013 worklog

## 2026-12-07

## 2026-12-07 part II

`6d2d57b` — disk tile spool. A partition writes each tile's features to NDJSON and encodes one tile at a time.

HTTP forward geocode against the already running local gateway (auth off, no new API key): see `benchmarks/results/http_search_geo0013.json`. 40 requests, 0 errors. Concurrency 1: 2.0 req/s, p50 398 ms, p95 846 ms. Concurrency 4: 5.8 req/s, p50 623 ms. Concurrency 8: 6.1 req/s, p50 1275 ms. This is the 51,246-document pilot through HTTP, not the older seven-region load test. No code change followed the measurement, so there is no before/after of a fix.

`python -m unittest tests.test_tile_spool tests.test_release_stream tests.test_tile_spatial`: OK.

Not done: licence gate still holds entity state; parquet/gpkg still in memory; S3 multipart not integration-tested; Delaware graph not a new generation record; pilot tiles not rebuilt for the spool (the active archive is still the previous ADR-0016 build).

`python -m unittest tests.test_release_stream tests.test_tile_spatial` — recorded with the commit.

`benchmarks/load_m9.py` was not executed in this slice. The harness can now use other ports; the previous conflict was port 8080 and `/proc`.

## 2026-12-08

Release licence checks now run in SQL (`ReleaseService._check_gates_sql`) before assertion values or WKB are loaded. Error text matches `_check_gates`. `assertions.subject_id` is text, so that comparison uses `text[]`. Quality results stay `fail` and `quarantined`.

A geojson-only build above `MERIDIAN_RELEASE_FULL_STATE_MAX` (default 2000 entities) writes features in batches of 256 and stores geometry-selection fields plus assertion counts in the manifest. Parquet and GeoPackage are refused at that size because those writers still build an in-memory table.

`python -m unittest tests.test_release_bounded tests.test_release_stream tests.test_storage.LocalStoreTest` — 14 tests, OK.

NOT RUN: `tests/test_release_db.py` and any test that truncates canonical tables. Those must not use the pilot database on 127.0.0.1:55432.

Next: hash existing local objects without `read_bytes()`, then verify S3 reuse with a checksum rather than `ContentLength` alone.

Local `put()` now hashes an existing object with `sha256_file` instead of `read_bytes()`. S3 `put` and `put_file` stream-hash an existing object before reuse. A same-size different body raises `IntegrityError` and is not overwritten. `put_file` uses 8 MiB multipart parts and at most four concurrent parts. After an upload the object is hashed again.

`python -m unittest tests.test_storage tests.test_storage_stream` — 25 tests, 20 OK, 5 skipped (no `MERIDIAN_S3_ENDPOINT`). The 48 MiB `put_file` case passed its tracemalloc bound (peak under 6 MiB). Windows corrupt-object test now resolves `file:///` through `_local_path`.

Live MinIO was not started in this step.

## 2026-12-08 storage and tile parts

`88ae67c` — a partition writes each encoded tile to its own file, then `write_tile_part` packs MERPT1 in tile-id order and `put_file` publishes the part. `tile_activate` returns without retiring the active tileset when the workflow input has `skip_activate`. `python -m unittest tests.test_tile_assemble.WriteTilePartTest tests.test_tile_assemble.SkipActivateTest tests.test_tile_spool` — OK.

S3 against the existing `adobe/s3mock` container on `127.0.0.1:59000`, bucket `meridian-test`. `python -m unittest tests.test_storage.S3StoreTest tests.test_storage.S3ChecksumContractTest` after the checksum-mode fix. The 9 MiB `put_file` completes. The first attempt failed in `CompleteMultipartUpload` because boto3 sent a CRC32 checksum the mock did not return on complete. The client now sets `request_checksum_calculation=when_required`. SHA-256 is still computed by Meridian. A failed `upload_file` aborts incomplete multipart uploads for that key.

Pilot database was started from the existing container, not recreated. `SELECT count(*) FROM entities` is 51246. Active tileset is still `rel-m5-pilot-01-adr0016-webmerc` (459 tiles). It was not rebuilt in this step.

`load_m9.py` was not run in that step. The deploy stack on port 8080 was already up and was left alone.

## 2026-12-08 spool candidate

A first `tile_build` (`7e04a341-2073-454e-b25e-b051d58f944e`) was cancelled. Nine of its ten partition keys replayed the previous ADR-0016 encodes, so the spool would not have run. `ENCODE_EPOCH` is now part of the partition idempotency key.

The second build (`18804e59-53bc-443d-8b01-d7ed20415d99`, idempotency `tile-spool-candidate-m5-z0-7-epoch1`) used `skip_activate` and tileset base `rel-m5-pilot-01-spool`. Ten partitions, zero replays, zero geometry rejections. Feature reads summed to 102,492 because each of the 51,246 entities is read in the z0–2 unit and again in its cell unit.

Candidate `rel-m5-pilot-01-spool-webmerc` is `built`, not `active`. 459 tiles, zooms 0–7, same counts as the active archive, sha256 `30c1c5cca9c2a589f60e086c3eda713b000dada845e902066d7a1f88fc1f003f`, 18,080,848 bytes. Wall clock 256.2 s, 4 workers, peak process RSS 967.4 MB. Temp volume free space fell by about 0.05 GB during the run and recovered with cleanup. Assemble was attempted 4 times because it started before the last encodes finished; the last attempt completed.

Decoded MVT matches the active archive on all 459 tiles. Compressed payloads match on none. Metadata matches. The difference is protobuf byte order after the NDJSON spool round trip. The active tileset sha256 is still `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9`.

HTTP range against the tile server: 206, `bytes 0-15/18080848`, body starts with `PMTiles` version 3. The renderer at `http://127.0.0.1:8090/public/index.html?tileset=rel-m5-pilot-01-spool-webmerc`, through the gateway on port 8800, requested that archive. Diagnostics: `zoom 4.00 tiles 12+0 decode 12`.

The candidate was not activated.

`python -m unittest tests.test_tile_spool tests.test_tile_assemble.EncodeEpochTest tests.test_tile_assemble.SkipActivateTest` — OK.

## 2026-12-08 search harness

`python benchmarks/load_m9.py --allow-non-scratch --duration 20 --levels 1,4,8 --skip-tiles --only search,autocomplete,reverse,search_direct --gateway-port 8811 --search-port 8794 --tile-port 8788 --out benchmarks/results/load_m9_geo0013.json`

The pilot database `meridian` on port 55432. The harness created an API key and revoked it at the end. Zero errors on every workload. 20 second closed-loop trials.

Forward search through the gateway: concurrency 1, 5.1 req/s, p50 118 ms, p95 642 ms, p99 1,007 ms. Concurrency 4, 15.3 req/s, p50 206 ms, p95 543 ms, p99 736 ms. Concurrency 8, 11.1 req/s, p50 574 ms, p95 1,317 ms, p99 1,602 ms.

The same queries against search directly, without the gateway or the API key: concurrency 1, 12.1 req/s, p50 61 ms. Concurrency 4, 38.4 req/s, p50 82 ms. Concurrency 8, 39.0 req/s, p50 134 ms, p95 455 ms.

Autocomplete through the gateway peaked at 17.4 req/s (concurrency 4) and fell to 14.1 req/s at concurrency 8. Reverse geocoding kept rising: 7.9, 12.3, then 17.4 req/s.

The sampler thread died on each trial because `/proc` is absent on Windows, after recording one RSS sample (search about 50 MB, gateway about 64 MB, postgres PSS 0). Host CPU counters are null. `_pg_pids` now returns an empty list when `/proc` is missing, and the Windows RSS call sets argument types so later runs keep sampling. No search SQL was changed in that commit.

## 2026-12-13 gateway connection

`017ee81` commits the rate-limit update and closes that connection before the gateway calls search. Usage is written on a second short connection. `last_used_at` is updated at most once a minute per process. `f0c4542` reports served coverage as the indexed count. Unserved features are `max(0, staged - served)` per cell.

Same harness, same ports, same 20 second levels, after those commits: `benchmarks/results/load_m9_geo0013_after.json`. Zero errors. No sampler traceback.

Gateway forward search before → after:

- Concurrency 1: 5.1 req/s, p95 642 ms, p99 1,007 ms → 6.4 req/s, p95 254 ms, p99 495 ms.
- Concurrency 4: 15.3 req/s, p50 206 ms, p99 736 ms → 14.6 req/s, p50 241 ms, p99 523 ms.
- Concurrency 8: 11.1 req/s, p50 574 ms, p95 1,317 ms, p99 1,602 ms → 15.9 req/s, p50 464 ms, p95 642 ms, p99 819 ms.

Concurrency 8 no longer falls below concurrency 4. Direct search at concurrency 1 was slower in the second run (12.1 req/s → 7.8 req/s), so the host was not identical. Autocomplete at concurrency 4 also fell (17.4 → 8.9 req/s). The gateway search tail is the comparison that matches the connection change. Peak RSS in the second run stayed about 62 MB for search and 72 MB for the gateway. Postgres PSS is 0 because Windows has no `/proc`.

`python -m unittest tests.test_gateway_touch tests.test_coverage_attribution` — 4 tests, OK. The coverage database test was not run. It truncates canonical tables.
