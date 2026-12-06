# GEO-0013 worklog

## 2026-12-07

## 2026-12-07 part II

`6d2d57b` — disk tile spool. A partition writes each tile's features to NDJSON and encodes one tile at a time.

HTTP forward geocode against the already running local gateway (auth off, no new API key): see `benchmarks/results/http_search_geo0013.json`. 40 requests, 0 errors. Concurrency 1: 2.0 req/s, p50 398 ms, p95 846 ms. Concurrency 4: 5.8 req/s, p50 623 ms. Concurrency 8: 6.1 req/s, p50 1275 ms. This is the 51,246-document pilot through HTTP, not the older seven-region load test. No code change followed the measurement, so there is no before/after of a fix.

`python -m unittest tests.test_tile_spool tests.test_release_stream tests.test_tile_spatial`: OK.

Not done: licence gate still holds entity state; parquet/gpkg still in memory; S3 multipart not integration-tested; Delaware graph not a new generation record; pilot tiles not rebuilt for the spool (the active archive is still the previous ADR-0016 build).

`python -m unittest tests.test_release_stream tests.test_tile_spatial` — recorded with the commit.

`benchmarks/load_m9.py` was not executed in this slice. The harness can now use other ports; the previous conflict was port 8080 and `/proc`.
