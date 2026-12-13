# MVT deterministic parity — design (PROPOSED)

**Status:** PROPOSED. Throughput evidence exists; byte identity does not.
Structural ring/property parity holds after y-convention normalization.

## Evidence

| Impl | encodes/s (200 features × 200) | mean bytes |
| --- | --- | --- |
| Python `mapbox_vector_tile` | 11.7 | 8250 |
| Rust `mvt` 0.10 | 2662.5 | 7826 |

Source: `benchmarks/results/mvt_encode_*_2026-12-13.json`.

5-feature golden (`benchmarks/mvt_golden_compare.py`, 2026-12-13):

| Check | Result |
| --- | --- |
| Feature count | 5 == 5 (earlier “4” was `len(FeatureCollection dict)`) |
| Properties / ids | match |
| Rings after `y' = extent - y` | match |
| Raw protobuf bytes | **not** equal (176 vs 184) |

## Why bytes differ

Confirmed / remaining:

1. **Y convention:** Rust `mvt` 0.10 uses y-down tile space; Python
   `mapbox_vector_tile` defaults to y-up on decode. Rings are equal after flip.
2. Feature/tag ordering and key dictionary packing (likely residual of byte gap).
3. Geometry command packing / close-path deltas.
4. Layer extent / version defaults (both use 4096 / v2 in the demo).

## Path to parity

1. ~~Capture golden MVT~~ — done (`benchmarks/results/mvt_golden_*_5feat.mvt`).
2. ~~Decode both~~ — structural compare in `mvt_golden_compare.py`.
3. Compare rings/properties — **pass** with y-flip.
4. ~~Dual-run multi-layer partition~~ — `benchmarks/mvt_partition_dual_run.py`
   (roads/places/water). Structural parity **pass** for both
   default-Python+y-flip vs Rust and Python `y_coord_down=True` vs Rust
   (no flip). Bytes still diverge (~249 / 248 / 251).
5. Raw bytes — still diverge; constrain Rust packing only if a renderer
   requires bit-identical tiles. For Meridian, structural parity may be
   sufficient once tile workers consume a documented coordinate convention.

## Convention decision

Rust tile path: **y-down** (native MVT). See DECISION_LOG 2026-12-13.
Python workers remain unchanged until a migration explicitly dual-runs.

## Related: Python spool path

Within Python, TileSpool NDJSON used to reshuffle property key order and
change protobuf bytes without changing decoded tiles. Fixed in BUILD 1.3 —
see `SPOOL_BYTE_IDENTITY.md`. Cross-language (Python vs Rust) bytes remain
non-identical by design.

## Non-goal

Replacing production tile encode in this research slice. Partition workers stay
Python until a golden fixture is accepted as the production contract.
