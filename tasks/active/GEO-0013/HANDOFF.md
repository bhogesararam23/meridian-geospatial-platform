# GEO-0013 handoff

**Branch:** `main`.

GeoJSON releases stream through `write_feature_collection`. The licence gate is `_check_gates_sql` and does not load assertion payloads. Scopes above 2000 entities (`MERIDIAN_RELEASE_FULL_STATE_MAX`) take `_build_bounded`: GeoJSON in batches of 256, compact manifest. Parquet and GeoPackage still build an in-memory table and are refused above that limit. Smaller releases still embed full canonical state after the SQL gate passes.

Tile partitions for zooms below the index zoom are one unit. `tile_partition_encode` prepares each feature once per bin read.

Do not point pytest at the dev database `meridian` on port 55432. That suite truncates it.

Next: run `load_m9.py` on free ports against a scratch database, then persist the Delaware graph as a generation record without loading it only from a local file.
