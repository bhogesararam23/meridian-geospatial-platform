# GEO-0013 decisions

## D1 — Stream GeoJSON, keep canonical JSON bytes

The export is `{"features":[...],"type":"FeatureCollection"}` with sorted keys, matching `_canonical_json` of the whole document. A test compares the bytes. Parquet and GeoPackage stay in-memory because their writers need a table.

## D2 — One coarse-zoom partition

Zooms below the spatial index share one workflow unit and one geometry preparation. Output tiles are still per zoom. This does not change ADR-0016's z3 bins.
