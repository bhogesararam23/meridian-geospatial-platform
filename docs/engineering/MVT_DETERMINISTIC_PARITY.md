# MVT deterministic parity — design (PROPOSED)

**Status:** PROPOSED. Throughput evidence exists; byte identity does not.

## Evidence

| Impl | encodes/s (200 features × 200) | mean bytes |
| --- | --- | --- |
| Python `mapbox_vector_tile` | 11.7 | 8250 |
| Rust `mvt` 0.10 | 2662.5 | 7826 |

Source: `benchmarks/results/mvt_encode_*_2026-12-13.json`.

## Why bytes differ

Likely causes (to verify):

1. Feature/tag ordering and key dictionary packing.
2. Geometry command encoding (close-path, delta zig-zag).
3. Layer extent / version defaults.
4. Property type encoding (string vs int for `id`).

## Path to parity

1. Capture a golden MVT from Python for a fixed synthetic feature set (committed fixture, small).
2. Decode both with a shared decoder (e.g. Python `mapbox_vector_tile.decode` or Rust reader).
3. Compare: layer names, feature count, geometry rings (tolerance 0), property maps.
4. Only then compare raw protobuf bytes; if rings/properties match but bytes differ, document encoder variance as acceptable for Meridian if the tile renderer is insensitive — **or** constrain the Rust encoder to match Python’s packing.

## Non-goal

Replacing production tile encode in this research slice. Partition workers stay Python until a golden fixture passes.
