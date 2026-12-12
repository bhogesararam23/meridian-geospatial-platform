# GEO-0013 handoff

**Branch:** `main`.

GeoJSON releases stream through `write_feature_collection`. The licence gate is `_check_gates_sql` and does not load assertion payloads. Scopes above 2000 entities (`MERIDIAN_RELEASE_FULL_STATE_MAX`) take `_build_bounded`: GeoJSON in batches of 256, compact manifest. Parquet and GeoPackage still build an in-memory table and are refused above that limit. Smaller releases still embed full canonical state after the SQL gate passes.

Tile partitions for zooms below the index zoom are one unit. `tile_partition_encode` prepares each feature once per bin read.

Do not point pytest at the dev database `meridian` on port 55432. That suite truncates it.

Local and S3 stores hash object bodies before reuse. Live s3mock on `127.0.0.1:59000` accepted a 9 MiB multipart upload after CRC32 auto-checksums were turned off. Tile parts are packed from per-tile files. A workflow input `skip_activate` leaves a tileset at `built`.

Candidate `rel-m5-pilot-01-spool-webmerc` is `built`. Decoded tiles match the active archive. It was not activated. Active tileset sha256 is still `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9`. Pilot entity count is 51246.

`benchmarks/results/load_m9_geo0013.json` is the before run. `benchmarks/results/load_m9_geo0013_after.json` is the same harness after the gateway stopped holding its database connection across the upstream call. Gateway search at concurrency 8 rose from 11.1 to 15.9 req/s and p99 fell from 1,602 ms to 819 ms. Direct search at concurrency 1 was slower on the second run, so the machine was not identical.

Served coverage is the indexed count. `unserved_features` is the per-cell gap `max(0, staged - served)`.

Next: persist the Delaware graph as a content-addressed artifact and exercise activation and rollback without a developer absolute path. Do not activate the spool candidate. Do not run truncating tests against the pilot database. Do not recreate the PostGIS volume.
