# GEO-0013 handoff

**Branch:** `main`.

GeoJSON releases stream through `write_feature_collection`. Parquet and GeoPackage still build an in-memory table. The release manifest still holds canonical state for the gate; that is separate from the GeoJSON text.

Tile partitions for zooms below the index zoom are one unit. `tile_partition_encode` prepares each feature once per bin read.

Do not point pytest at the dev database `meridian` on port 55432. That suite truncates it.

Next: run `load_m9.py` on free ports against a scratch database, then persist the Delaware graph as a generation record without loading it only from a local file.
