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

`load_m9.py` was not run. The deploy stack on port 8080 was already up and was left alone.
