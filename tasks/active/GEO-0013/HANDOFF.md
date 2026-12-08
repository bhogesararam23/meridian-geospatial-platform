# GEO-0013 handoff

**Branch:** `main`.

GeoJSON releases stream through `write_feature_collection`. The licence gate is `_check_gates_sql` and does not load assertion payloads. Scopes above 2000 entities (`MERIDIAN_RELEASE_FULL_STATE_MAX`) take `_build_bounded`: GeoJSON in batches of 256, compact manifest. Parquet and GeoPackage still build an in-memory table and are refused above that limit. Smaller releases still embed full canonical state after the SQL gate passes.

Tile partitions for zooms below the index zoom are one unit. `tile_partition_encode` prepares each feature once per bin read.

Do not point pytest at the dev database `meridian` on port 55432. That suite truncates it.

Local and S3 stores hash object bodies before reuse. Live s3mock on `127.0.0.1:59000` accepted a 9 MiB multipart upload after CRC32 auto-checksums were turned off. Tile parts are packed from per-tile files. A workflow input `skip_activate` leaves a tileset at `built`.

The active tileset is still `rel-m5-pilot-01-adr0016-webmerc`. Pilot entity count is 51246. Do not activate a candidate until it has been read back.

Next: build a candidate with `skip_activate` and a new tileset key. Then run `load_m9.py` on free ports. Do not run truncating tests against the pilot database. Do not recreate the PostGIS volume.
