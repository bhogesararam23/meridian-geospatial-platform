# Map-match QC helpers — research note

**Status:** research helpers (`meridian.routing.map_match_qc`).  
**Does not** replace production `/v1/routing/map-match`.

## Purpose

Summarize matcher output: match fraction, snap-distance percentiles,
unmatched gap runs. Labels are descriptive of the algorithm response —
not GPS device accuracy or ground truth.

## Non-goals

- Inventing emission sigma or road-class transition priors.
- Claiming cross-track Rust kernels are production snap (planar snap stays).
- Shipping QC metrics as correctness certificates.

## Next

1. Differential greedy vs HMM on DE traces with admitted GPS samples.
2. Optional geodesic cross-track side-channel for high-lat QC only.
