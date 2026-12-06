# GEO-0013 — Scalable data plane

**Status:** in progress. Started from `65f645e`.

## This slice

- GeoJSON release export is written as a stream and stays byte-identical to canonical JSON.
- Coarse tile zooms z0–z2 share one partition and the bins are prepared once, not once per zoom.
- `benchmarks/load_m9.py` takes `--gateway-port`, `--search-port`, and `--tile-port`, and does not crash when `/proc` is absent. Windows process RSS uses the process working set when available.

## Not done in this slice

HTTP load run, routing generation persistence, DEM, TLS, PITR, a second road source, and an independent review. The 51,246-entity rebuild was not repeated.
