# Tile spool MVT byte identity

**Status:** Fix landed in `BUILD_VERSION=1.3`. Existing spool candidate
**not** activated.

## Root cause (2026-12-13)

`TileSpool` writes NDJSON with `json.dumps(..., sort_keys=True)`. Direct
encode iterated in-memory property dicts (insertion order).
`mapbox_vector_tile` packs layer tag dictionaries in property iteration
order, so the same logical features produced different protobuf bytes
with identical decoded geometry/properties.

Probe: `benchmarks/spool_mvt_byte_diff_probe.py` — after
`_canonical_mvt_feature`, `bytes_equal: true` on the fixture.

## Baseline (1.2 candidate vs active)

Tool: `benchmarks/compare_pmtiles_archives.py`

Measured on 2026-12-13 against
`rel-m5-pilot-01-adr0016-webmerc` vs `rel-m5-pilot-01-spool-webmerc`:

- 459 / 459 tiles present on both sides
- **459** compressed payload mismatches
- **0** decode mismatches (`--decode`)
- Report: `benchmarks/results/spool12_vs_active_compare.json`

## Activation criteria (still blocked)

1. Rebuild spool candidate under tile build **1.3** using a **new**
   tileset key (`rel-m5-pilot-01-spool13-webmerc` via
   `benchmarks/build_spool_candidate.py`) — do not overwrite the 1.2
   candidate key.
2. Compare candidate archive SHA / per-tile compressed payloads to a
   fresh direct (non-spool) build of the same release+matrix, or to
   the active archive when a direct rebuild is not required.
3. Confirm HTTP range + browser smoke.
4. Explicit owner approval before retiring the active tileset.

Do not activate `rel-m5-pilot-01-spool-webmerc` built under 1.2.
