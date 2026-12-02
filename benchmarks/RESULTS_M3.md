# GEO-0005 (M3) benchmark results

Environment: Python 3.13, local docker `postgis/postgis:16-3.4`
(127.0.0.1:55432), Windows host. All runs against the real dev Postgres —
no mocks. Raw JSON: `benchmarks/results/m3_pipeline.json`,
`match_eval.json`, `blocking_bench.json`.

## Pipeline throughput — `benchmarks/bench_m3.py --records 3000 --propose 500 --tag r2`

Synthetic FeatureCollection: 3000 features (90% points, 10% polygons) on a
deterministic grid, GeoJSON adapter → `source_records` → in-memory mapping
→ `MatchEngine.match_run` → `QualityEngine.assess_run` → proposal submit
(bounded 500-record subset).

| stage | measurement | value |
|---|---|---|
| extraction (geojson adapter) | 3000 records | 4.44 s — **675 rec/s** |
| mapping (`apply_mapping`) | 3000 records | 0.007 s — ~431k rec/s (CPU-bound, no DB) |
| matching (`match_run`) | 3000 records | 11.47 s — ~3.8 ms/record incl. blocking queries; **0 candidates** (correct: bench class `poi` vs canonical `country` entities — feature-class incompatible) |
| quality (`assess_run`, 6 rules) | 3000 records | 28.72 s — **104.5 rec/s**, 18,002 assessments written (pass 17,702 / warning 300 / reject 0 / quarantine 0) |
| proposal submit | 500 records | 0.81 s — **616 proposals/s** |

Notes:
- Quality is the slowest stage (~9.6 assessments/record); dominated by
  per-record SQL inserts. Acceptable at pilot scale; batch inserts would
  be the first optimization if throughput matters.
- Matching wrote 0 candidates because no compatible canonical entities
  existed — it measures blocking+scoring cost honestly, not candidate
  volume. `match_eval.json` covers candidate quality.
- Extraction dedups on `(dataset_id, snapshot_sha256, source_native_id,
  adapter, adapter_version)`: rerunning the same tag yields 0 new records
  (verified — second run extracted 0). Bench uses `--tag` to get fresh
  rows; this is intended idempotency, not a bug.

## Entity-resolution golden eval — `benchmarks/eval_matching.py`

10-record golden set (8 positives, 2 negatives) against 15 seeded
entities. Raw: `benchmarks/results/match_eval.json`.

- precision 0.70, recall 0.875, candidate_reduction 0.917 (re-run after
  adversarial-review remediation — name-block normalization changed
  candidate recall marginally; strong_false_positives still 0)
- **strong_false_positives: 0** — the negative-evidence fix (same-name
  features with far-apart geometry score below the strong threshold)
- 1 false negative: a name-only match below the possible threshold —
  conservative by design; misses surface as `no_match`, never merges.

## Spatial blocking — `benchmarks/bench_blocking.py`

2,886 items (2,586 points + 300 bboxes), near-pair recall sampling.
Raw: `benchmarks/results/blocking_bench.json`. Summary:

- grid 0.25°: recall 0.945, 15,138 candidate pairs (0.45% of all pairs)
- grid 1°: recall 0.9997, 28,903 pairs (0.86%)
- grid 4°: recall ~1.0, larger candidate sets
- h3 res7/8/9 k=1 and s2 level13/15: comparable recall; H3 build faster,
  S2 (pure-Python s2sphere) slower — see ADR-0005 for the decision and
  residual unknowns (DB-side integration cost not measured; both remain
  candidates for partitioning).

## Real-source pilot (not synthetic)

`tasks/active/GEO-0005/pilot/RESULTS.md`: Natural Earth 10m admin-0
countries — real 4.9 MB zip → 258 source_records → 257 country entities
with geometry, 1 deterministic policy rejection (Egypt self-intersecting
ring). Full 8-stage workflow `b314cbfb-e33d-49af-8fcc-3aa5a627a6ef`.

## Not measured / honest gaps

- Release build throughput at scale (tested for correctness +
  reproducibility on small canonical state, not benchmarked).
- Adapter throughput for GPKG/GeoParquet/Shapefile at scale (tested for
  correctness on fixtures + real NE shapefile zip).
- Planet-scale claims: none. These are single-machine dev-DB numbers.
