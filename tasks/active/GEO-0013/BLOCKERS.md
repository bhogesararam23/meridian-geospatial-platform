# GEO-0013 blockers

- HTTP search benchmark not run this slice.
- `ReleaseService.build` still keeps entity state in memory for the licence gate. Only the GeoJSON bytes are streamed.
- Coarse-zoom partitions still hold every prepared feature for z0–z2 because those zooms cover the release. They no longer re-read the bins per zoom.
- Delaware routing is still the existing graph, not a new generation workflow.
- No second road source admitted.
- No DEM, TLS, or PITR work in this slice.
