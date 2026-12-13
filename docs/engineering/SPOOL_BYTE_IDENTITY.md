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

## BUILD 1.3 candidate (2026-12-13)

Built via `benchmarks/build_spool_candidate.py` (tileset base
`rel-m5-pilot-01-spool13`, skip_activate):

| Field | Value |
| --- | --- |
| tileset_key | `rel-m5-pilot-01-spool13-webmerc` |
| status | **built** (not activated) |
| tiles | 459 (z0–7) |
| sha256 | `b33c8ed02a2275ed028fbe84ba12bd8ce84622d259d737dc6fed9d03f123432c` |
| wall | 286.9 s / peak RSS 758 MB / 4 workers |
| active unchanged | yes (`370230ba…`) |

Compare vs **pre-1.3 active** (`compare_pmtiles_archives.py --decode`):

- 459 compressed payload mismatches
- **0** decode mismatches
- Report: `benchmarks/results/spool13_vs_active_compare.json`

Interpretation: the active ADR-0016 archive was encoded before BUILD 1.3
canonical property order. Partition encode always uses `TileSpool` today,
so byte identity vs the old active archive is **not** expected. Fixture
tests already prove spool↔in-memory encode bytes match under 1.3.

## Activation criteria (still blocked)

1. ~~Rebuild spool candidate under tile build **1.3**~~ **done**
   (`rel-m5-pilot-01-spool13-webmerc`).
2. Either rebuild the serving archive under BUILD 1.3 and confirm
   compressed tile payloads match the spool13 candidate, **or** get
   explicit owner approval for a decoded-equivalent swap.
3. Confirm HTTP range + browser smoke against the candidate.
4. Explicit owner approval before retiring the active tileset.

Do not activate `rel-m5-pilot-01-spool-webmerc` (1.2) or
`rel-m5-pilot-01-spool13-webmerc` without step 2–4.
