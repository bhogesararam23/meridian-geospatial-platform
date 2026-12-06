# RESULTS — M9 (GEO-0011): measured platform capability

Everything below was **measured in this run** on one machine; nothing is
projected. Raw data: `benchmarks/results/*.json`. Tables 5 and 8 are
generated from those files by `benchmarks/render_results_m9.py`, so the
document cannot drift from the data. Anything not measured is marked
`NOT RUN`.

## 0. Environment and method

| item | value |
|---|---|
| host | cloud container, 4 vCPU, 15 GB RAM, ext4 on virtio disk, ~60 GB free at start |
| PostgreSQL | 16.15 + PostGIS 3.4.2 (Ubuntu packages), local scratch cluster on port 55432 |
| PG tuning for bulk load | `shared_buffers=2GB`, `max_wal_size=16GB` (lowered to 2GB afterwards), `checkpoint_timeout=15min`, `wal_compression=on`, `maintenance_work_mem=1GB` |
| Python | 3.13 (CI uses 3.12) in a venv from `requirements*.txt` |
| network | outbound HTTPS via the sandbox proxy; sources fetched live |
| services under load | one `uvicorn` worker per service, as in `docker-compose.deploy.yml` |
| not run | Docker/compose deploy stack (no Docker daemon in the container); S3/MinIO tests (5 skipped); browser E2E (renderer not exercised) |

**Source data (real, CC-BY-4.0 GeoNames, fetched 2026-12-04):**
`allCountries.zip` 422,584,291 B sha256 `5e8b02a0…7505`;
`alternateNamesV2.zip` 205,216,492 B sha256 `24c77d89…1d97`.
Both verified against upstream by `freshness snapshots` (sizes equal to the byte).

## 1. Resumable bulk staging (`ingest geonames`)

| quantity | value |
|---|---|
| archive acquisition | 18.7 s (allCountries), 13.3 s (alternateNamesV2), policy-gated, sha256 recorded |
| features staged | **13,484,704** rows, 0 rejected, 0 duplicate, `awk NF!=19` = 0, independent `unzip \| wc -l` = 13,484,704 |
| alt names staged | **19,255,463** rows; 6 rejected (source rows with an empty name column); 0 orphans |
| feature throughput | 18.2 k rows/s average for the resumed run (12,544,704 rows in 689.7 s); 20–30 k rows/s sustained |
| alt-name throughput | 40.4 k lines/s (19,255,469 lines in 476.5 s) |
| crash test | `kill -9` at 45 s (checkpoint: 940,000 lines = 940,000 rows = table count) → resumed from line 940,000 → completed; no duplicates |
| memory | O(batch): batch size 20,000 rows |
| reconcile | `ok: true` (6 invariants re-derived from the tables, not the checkpoint) |
| storage | `source_records` 12 GiB, `source_alt_names` 8.0 GiB; whole database 22.9 GiB (24.6 GB) after promotion, release and search builds |

Note: single resumed throughput includes the 422 MB hash verification and the
decompress-and-skip of the first 940,000 lines.

## 2. Governed regional promotion (`promote_region`)

Region-bounded: only P/A features of the pilot countries go through the
unchanged map → match → quality → propose → verify → decide stages. Entities
total **114,631** (NZ trial 3,422 + the six below); 114,631 proposals
accepted, **0 rejected, 0 failed**; 1,365,297 current assertions;
1,823,821 provenance links.

| region | entities | stage seconds (extract/map/match/quality/propose/verify/decide) |
|---|--:|---|
| CH | 16,008 | 5 / 4 / 31 / 97 / 33 / 53 / 592 |
| EG | 12,289 | 5 / 6 / 21 / 71 / 25 / 50 / 517 |
| GR | 16,128 | 6 / 5 / 32 / 100 / 34 / 52 / 596 |
| IL | 1,906 | 3 / 2 / 5 / 4 / 3 / 1 / 18 |
| JP | 55,497 | 14 / 3 / 153 / 267 / 98 / 133 / 545 |
| KE | 9,381 | 5 / 2 / 10 / 12 / 7 / 6 / 73 |
| NZ (trial) | 3,422 | 50 s total, single worker |

Caveat: the six regions ran concurrently on 4 cores with workers that were
GIL-bound threads for part of the run, so per-stage seconds are **not** a
clean throughput measure; the uncontended NZ trial gave ~68 entities/s
end-to-end with `decide` ≈ 8 ms/entity.

## 3. Release and regional search generations

| step | result |
|---|---|
| release `rel-m9-regional-01` | built in **43.2 s**, peak RSS **2.7 GB**, geojson artifact 89.8 MB, activated in 1.4 s (artifact re-verified). Previously **failed** (jsonb > 256 MiB) — fixed with a compact DB manifest. |
| search generations | ch 16,008 docs / 75,126 names (47 s) · eg 12,289 / 96,159 (93 s) · gr 16,128 / 158,198 (112 s) · il 1,906 / 26,482 (18 s) · jp 55,497 / 414,971 (262 s) · ke 9,381 / 34,726 (26 s) · nz 3,422 / 12,973 (11 s). All 7 **active simultaneously**, country-disjoint. |
| total | 114,631 docs, 818,635 names |

## 4. Persistent measured coverage

`coverage build-staged` over **5,779,369** promotable (P/A) staged features:
**18.2 s**, 10,793 z8 cells, 0 out of range. `coverage build-search`: 7
layers. Measured attribution (z6; `benchmarks/results/coverage_attribution_m9.json`):

* served **114,631** of **5,779,358** attributed promotable features = **1.98 %**
  (0.85 % if all 13.5 M staged features are the denominator);
* 7 of 253 countries fully served (CH, EG, GR, IL, JP, KE, NZ: unserved = 0);
* ranked "promote next": CN 915,193 · IN 565,778 · ID 348,157 · MX 310,060 · US 249,617 unserved features.

## 5. Search quality — multilingual golden set (331 queries, source-derived)

Derived only from staged GeoNames assertions (primary names, native
alternates, English exonyms, folded forms, 1-char-deletion typos, 4-char
prefixes), deterministic and byte-reproducible
(`benchmarks/build_golden_m9.py`). **Circular by construction** (same
source as the index): it measures retrieval consistency, not external user
satisfaction (REVIEWS G3-1). Language-script sample sizes are small
(Arabic 14, Greek 14, Han 13, Hebrew 11).

| slice | n | hit@1 | hit@1 or same-name | hit@3 | hit@10 | MRR |
|---|--:|--:|--:|--:|--:|--:|
| **overall (federated)** | 331 | 0.8157 | 0.8459 | 0.9547 | 0.9879 | 0.8865 |
| overall (region-routed) | 331 | 0.8218 | 0.855 | 0.9426 | 0.9698 | 0.8837 |
| category=alt_en | 60 | 0.85 | 0.8667 | 0.9833 | 1.0 | 0.9139 |
| category=alt_native | 87 | 0.908 | 0.9195 | 1.0 | 1.0 | 0.9502 |
| category=folded | 37 | 0.7838 | 0.9189 | 0.9459 | 0.973 | 0.8671 |
| category=prefix | 42 | 0.6667 | 0.6667 | 0.9048 | 0.9762 | 0.7825 |
| category=primary | 63 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| category=typo | 42 | 0.4762 | 0.5476 | 0.8095 | 0.9524 | 0.6659 |
| script=arabic | 14 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| script=greek | 14 | 0.9286 | 1.0 | 1.0 | 1.0 | 0.9643 |
| script=han | 13 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| script=hebrew | 11 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| script=kana | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| script=latin | 278 | 0.7842 | 0.8165 | 0.946 | 0.9856 | 0.8666 |
| region=ch | 50 | 0.74 | 0.8 | 0.96 | 1.0 | 0.849 |
| region=eg | 50 | 0.86 | 0.88 | 0.94 | 1.0 | 0.9107 |
| region=gr | 50 | 0.74 | 0.78 | 0.96 | 1.0 | 0.859 |
| region=il | 50 | 0.92 | 0.92 | 0.96 | 0.98 | 0.9407 |
| region=jp | 50 | 0.76 | 0.84 | 0.88 | 0.94 | 0.8257 |
| region=ke | 38 | 0.8947 | 0.8947 | 1.0 | 1.0 | 0.943 |
| region=nz | 43 | 0.814 | 0.814 | 1.0 | 1.0 | 0.8915 |

In-process latency per query (federated, 1 connection): p50 142.52 ms, p95 438.98 ms, p99 635.38 ms, mean 170.21 ms (in-process; the load table has the HTTP numbers).


History on the same data (all recorded in the worklog):
first run hit@1 66.8 % / hit@10 95.5 % → ranking prior (`5e55c9a`) 76.7 % →
autocomplete candidate fix (`6c2da32`; prefix hit@10 69 % → 97.6 %) 81.6 % /
98.8 %; the retrieval-cost bounds (`f5338ce`) left every quality figure
unchanged.

## 6. Tile build (`tile_build`, release `rel-m9-regional-01`, z0–7, webmerc)

| quantity | value |
|---|---|
| tiles / archive | 209 tiles, 39.3 MB PMTiles, active tileset `rel-m9-regional-01-webmerc` |
| partitions | 8 (one per zoom), each **642–659 s** in the original run (see correction below) |
| wall clock | **2,205 s ≈ 37 min** with 3 worker processes (8 partitions = 3 waves × ~645 s, then assembly) — *before* the transformer fix |
| memory | peak 820 MB per worker, 2.2 GB across 3 |
| bounded-memory publish | `put_file` (48 MiB file → < 6 MiB traced peak, test) |

Finding (original, **superseded**): cost per partition was a fixed ~645 s.

**Correction / root cause (M9-E, c90f7c4).** Profiling one partition showed
96 % of its time in `pyproj.Transformer.from_crs`, which `geom._to_projected`
constructed once *per feature* (≈4.2 ms × 114,631). The "fixed per-zoom cost"
was therefore not tile work. The transformer is now cached per thread per CRS
pair (pyproj transformers are not thread-safe).

| partition (real release, 114,631 features) | before | after |
|---|---|---|
| z0 | ~645 s | 25.4 s |
| z4 | ~645 s | 23.6 s |
| z7 | ~645 s | 25.1 s |

`tile_partition_encode` was run directly on the real release; every part's
sha256 is **identical** to the stored part from the slow run (output
unchanged), so the speed-up (~26×) costs no correctness. An earlier attempt to
time a rebuild through the workflow engine measured nothing: partition
idempotency keys replayed the already-completed parts (an "18 s" figure from
that run is **not** used). A full z0–7 end-to-end rebuild was not re-timed.
Each partition still parses the whole release; spatial subdivision remains
open.

## 6b. Regional packages (`region` registry + subset `.mrregion`, M9-K)

Real artifacts, pilot DB. Subsetting copies only tiles whose bounds intersect
the region (verbatim bytes) and windows the COG; low-zoom tiles carry the
whole dataset, so tile *counts* shrink far more than *bytes* (CH: 14.8 of
39.3 MB). Deep verification of a package ≈ 0.16 s. Regions ch/jp/nz have
active v1 releases (state `current`); staleness is content identity, so a
rebuild that produces identical bytes under a new tileset key does not stale
a region (test `test_identical_bytes_under_a_new_key_are_not_stale`).

## 6c. Dataset admission (`meridian admit`, M9-B)

Live survey 2026-12-05 of the geoBoundaries `gbOpen` ADM1 index (198 units,
response sha256 `2a2a91ffde18…`): the licence is declared per unit.

| decision | domain / licence | units |
|---|---|---|
| admitted | open: CC BY 2.5/3.0/4.0, CC BY 3.0 IGO, CC0, PD, DL-DE-BY-2.0, Etalab-2.0 | 100 |
| quarantined | osm (ODbL; or OSM-derived source) | 80 + 4 (OSM source, CC BY-SA) |
| quarantined | sharealike (CC BY-SA 2.0/3.0) | 9 |
| quarantined | detail does not reconcile with the declared licence (incl. CAN) | 4 |
| quarantined | custom licence, terms not given (CHE, swisstopo) | 1 |

Full decision list: `benchmarks/results/admission_geoboundaries_adm1.json`.
The former dataset-level "CC BY 4.0, verified" claim was **wrong for 98 of 198
units** and was withdrawn. Pilot: NZL-ADM1 (CC BY 4.0, NZ Stats) → 17 governed
entities (simplified geometry, display grade); CHE/JPN/CAN refused. The rules
read publisher-declared metadata; they are not legal review.

## 7. Backup / restore drill (`scripts/backup_drill.py`)

| quantity | value |
|---|---|
| source | 24.6 GB database |
| `pg_dump -Fd -j4 -Z3` | **56.6 s**, 1.81 GB |
| `pg_restore -j4` | **195 s**, 13 GB (everything except `source_alt_names` DATA, excluded only to fit the 22 GB free disk) |
| content fingerprints | **15 / 15 identical** (counts + checksums: entities, assertions, proposals, provenance, 13.5 M source records, releases, artifacts, tilesets, search generations/docs/names, coverage, workflows, migrations) |
| excluded table | 19,255,463 rows in the dump; md5 of the dump COPY stream **equals** md5 of `COPY … TO STDOUT` from the source |
| functional check | search evaluation against the restored DB: hit@1 0.8157, MRR 0.8865 — identical |
| PITR | **NOT CONFIGURED** (logical backups only; recovery point = dump time) |

Two defects in the drill itself were found by running it and fixed
(`pg_restore` has no `--exclude-table-data`; the first version continued
after a failed restore).

## 8. HTTP load benchmark (`benchmarks/load_m9.py`)

15 s per level, closed loop (no coordinated-omission correction), real
services (search, tile, gateway; routing/raster stubbed off), PMTiles client
doing 1–3 Range requests per tile, all workloads through the public gateway
unless `search_direct`. "req/s before" is the first run, before the retrieval
bounds and reverse-geocoding prefilter (`f5338ce`, `21ce0ca`).

| workload | c | req/s | p50 ms | p95 ms | p99 ms | max ms | errors | machine CPU % | PG+other CPU-s | search/tile/gateway CPU-s | req/s before |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|--:|
| search | 1 | 4.8 | 188.48 | 392.04 | 492.02 | 620.8 | 0 | 29.5 | 15.06 | 1.38/0.03/0.33 | 3.6 |
| search | 8 | 18.6 | 393.09 | 763.54 | 910.12 | 1323.9 | 0 | 94.1 | 50.97 | 4.24/0.01/1.0 | 13.1 |
| search | 32 | 17.8 | 1714.32 | 2731.71 | 3084.58 | 3254.8 | 0 | 95.2 | 55.9 | 4.85/0.01/1.28 | 12.2 |
| autocomplete | 1 | 24.3 | 35.4 | 78.91 | 102.07 | 139.9 | 0 | 31.2 | 14.02 | 1.8/0.02/1.54 | 25.4 |
| autocomplete | 8 | 75.9 | 97.43 | 172.31 | 208.2 | 252.6 | 0 | 73.9 | 34.39 | 4.53/0.02/3.87 | 70.7 |
| autocomplete | 32 | 70.6 | 346.62 | 1127.7 | 1880.86 | 3249.4 | 0 | 72.0 | 32.78 | 4.35/0.02/4.63 | 70.0 |
| reverse | 1 | 17.3 | 56.09 | 84.71 | 90.63 | 107.9 | 0 | 37.7 | 19.45 | 1.08/0.01/1.01 | 3.8 |
| reverse | 8 | 47.8 | 160.69 | 253.33 | 307.14 | 363.1 | 0 | 92.4 | 49.26 | 2.76/0.02/2.35 | 8.3 |
| reverse | 32 | 44.8 | 629.11 | 1582.69 | 2243.82 | 3750.2 | 0 | 89.1 | 47.79 | 2.71/0.01/3.15 | 9.8 |
| search_direct | 1 | 5.0 | 181.53 | 394.54 | 433.33 | 602.8 | 0 | 29.3 | 15.39 | 1.38/0.02/0.02 | 3.7 |
| search_direct | 8 | 19.4 | 367.07 | 765.96 | 965.41 | 1307.8 | 0 | 94.5 | 52.72 | 4.41/0.02/0.01 | 12.2 |
| search_direct | 32 | 18.9 | 1576.75 | 2439.0 | 2922.8 | 3055.2 | 0 | 95.0 | 54.34 | 4.86/0.01/0.01 | 11.3 |
| tiles | 1 | 29.0 | 33.79 | 39.3 | 43.75 | 62.6 | 0 | 32.5 | 11.96 | 0.01/1.68/4.07 | 24.9 |
| tiles | 8 | 37.8 | 194.79 | 356.45 | 448.82 | 605.1 | 0 | 44.1 | 16.11 | 0.02/2.19/6.0 | 33.5 |
| tiles | 32 | 34.0 | 851.73 | 1721.17 | 2123.71 | 2539.1 | 0 | 42.7 | 15.17 | 0.01/1.97/6.3 | 31.5 |

Reading the table:

* **Search is PostgreSQL-CPU-bound.** At c=8 the machine is 94 % busy with
  ~51 CPU-s in PostgreSQL vs ~6 CPU-s in the Python services; throughput is
  flat from c=8 to c=32 (≈18 req/s) while latency queues. Each federated
  search costs ~7 generations × several index queries. The gateway adds
  ≈0 (search ≈ search_direct).
* Reverse geocoding went 8.3 → 47.8 req/s (c=8) after the antimeridian-safe
  index prefilter (the old query scanned whole generations).
* **Tiles are gateway-bound, not tile-server-bound:** gateway CPU (auth +
  usage accounting per request) exceeds tile-server CPU ~3×, and the machine
  is only ~43 % busy — one gateway worker is the cap.
* One error occurred in a first reverse c=32 run (1 of ~660 requests; cause
  not captured then). Three 20 s repeats at the same load: **0 errors**
  (~2,700 requests); the harness now records error kinds.
* PostgreSQL memory (PSS, shared buffers counted once) ≈ 2.2–2.6 GB; services
  66–265 MB RSS. (The first run's 7.8 GB "RSS" double-counted shared pages.)

## 9. Freshness

`freshness snapshots` against live upstream: allCountries.zip **current**
(422,584,291 = 422,584,291 B; upstream last-modified 2026-12-04 02:54 UTC,
before acquisition 14:42), alternateNamesV2.zip **current**
(205,216,492 = 205,216,492 B). The `changed` path is covered by unit tests
only — no real upstream change occurred during the run.

## 10. Tests

Local, real PostGIS 16 / 3.4 at the PR #3 head: **804 passed, 5 skipped**
(S3/MinIO endpoint; `unittest discover` runs 809, OK), 40 subtests. TypeScript
SDK 18/18; renderer node suite 52 pass (2 pre-existing skips); renderer
browser visual harness 22/22; registry check 0 errors; docs check 0 errors;
`docker compose config` valid. NOT RUN: Docker image build / deploy stack (no
daemon), S3/MinIO tests, browser E2E. GitHub Actions: see the PR #3 checks and
PROJECT_STATUS for the final head. (At the earlier checkpoint: 633 passed,
TS SDK 17/17.)

## 11. Reproduce

```bash
# env: MERIDIAN_PG_* pointing at a PostGIS database (never a shared one)
python -m meridian db migrate
python -m meridian acquire geonames --url https://download.geonames.org/export/dump/allCountries.zip --root data/archive
python -m meridian acquire geonames --url https://download.geonames.org/export/dump/alternateNamesV2.zip --root data/archive
python -m meridian ingest geonames --features-sha <sha> ; python -m meridian ingest geonames --alt-sha <sha>
python -m meridian ingest reconcile --features-sha <sha> --alt-sha <sha>
python scripts/promote_regions.py --features-sha <sha> --alt-sha <sha> --region JP --region CH --workers 4
# release + search generations: see HANDOFF.md §Commands
python -m meridian coverage build-staged --snapshot-sha256 <sha> --feature-class P --feature-class A
python -m meridian coverage build-search && python -m meridian coverage attribution --zoom 6
python benchmarks/build_golden_m9.py --features-sha <sha> --alt-sha <sha> --out benchmarks/golden/search_m9.jsonl
python benchmarks/eval_search_m9.py --out benchmarks/results/search_m9.json
python benchmarks/load_m9.py --duration 15 --levels 1,8,32 --out benchmarks/results/load_m9.json
python scripts/backup_drill.py --src <db> --dst <db>_restore --dump-dir <empty dir> --exclude-data source_alt_names
python benchmarks/render_results_m9.py   # regenerates tables 5 and 8
```

## 12. Routing alternatives (M9-H) — `benchmarks/eval_alternatives_m9.py`

Penalty-method alternatives (`meridian/routing/alternatives.py`): re-route
with ×1.6 per-call edge penalties on every route found; accept a candidate
only if true cost ≤ 1.5× best, no edge repeated, and ≤ 70 % of its length
shared with any accepted route. The shared graph is never mutated.

Real network: Census TIGER 2025 roads (public domain), policy-gated acquisition
(archive sha256 in the result JSON). Seeded random edge-midpoint pairs
(seed 9), 2 alternatives requested.

| region | graph | pairs | with ≥1 alt | with 2 alt | stretch p50 / p90 / max | shared p50 / p90 / max | latency p50 / p95 (best only → with alts) |
|---|---|---|---|---|---|---|---|
| New Castle Co. (10003) | 44,257 nodes / 81,874 edges | 300 (3–20 km) | 300 | 299 | 1.08 / 1.18 / 1.48 | 0.11 / 0.42 / 0.70 | 89 / 231 ms → 310 / 774 ms |
| Delaware, 3 counties merged | 167,746 nodes / 334,879 edges, 99.93 % in the largest component | 120 (20–120 km) | 120 | 120 | 1.03 / 1.07 / 1.13 | 0.07 / 0.32 / 0.57 | 651 / 1,308 ms → 1,948 / 4,059 ms |

Independent validation (60 pairs, separate code path): every best and
alternative path is connected node-to-node, starts/ends on the requested
edges, and its cost recomputed from raw edges equals the engine's; no
problems found. Some alternatives have stretch exactly 1.0 (equal-cost,
distinct routes).

Honest limits: (1) these are dense road grids in which near-equal parallel
streets exist — results say nothing about sparse networks (rural/mountain);
(2) TIGER has no direction data, so edges are routed both ways under the
documented exploratory assumption, which inflates the alternative count;
(3) costs are road-class speed estimates, no traffic; (4) alternatives are not
checked for local optimality; (5) latency is pure-Python A*: a statewide
query with alternatives takes ~2 s p50, which is too slow for interactive use
without goal-directed preprocessing (CH/ALT). Only two-waypoint requests get
alternatives (multi-waypoint is disclosed in `warnings`). This is ONE lawful
road adapter (TIGER) with Delaware as three merged county regions; a second
lawful road source was not added.

## 13. Raster / EO: NDVI from a real Sentinel-2 scene (M9-I)

`scripts/publish_s2_index.py` → governed `raster_index` workflow
(`index_compute` → COG ingest → tileset → activate), pilot DB.

| quantity | value |
|---|---|
| scene | `S2C_32TNT_20260930_0_L2A` (Sentinel-2C, L2A, baseline 05.13, scene cloud cover 0.06 %) via Earth Search STAC; licence: Copernicus free & open (card verified, policy-gated) |
| window | lon 9.0–9.3, lat 46.87–47.1 (eastern Switzerland), 2,286 × 2,560 px at 10 m = 5,852,160 px |
| read | windowed range reads of B04/B08/SCL COGs, no scene download; compute + COG write ≈ 6 s |
| result | 4,386,335 valid px (75.0 %); masked: 928,657 by SCL (shadow/cloud/snow classes), 537,168 nodata/other, 0 negative reflectance |
| NDVI | mean 0.665, std 0.220, range [−0.93, 1.00] |
| published | asset `eo/ndvi/S2C_32TNT_20260930/ch-east/v1` (published), tileset active, provenance (scene id, band URLs, scale/offset, masks, quality) in asset metadata |
| tiles | z10/z12/z13 → 200 in 67–170 ms, 256×256 PNG, masked pixels transparent, fixed colour range (−0.2…0.9) so a value has the same colour in every tile; outside the asset → 404 |

**Finding — declared metadata contradicted the pixels.** STAC declares
`scale 0.0001, offset −0.1` (the +1000 DN offset of baseline ≥ 04.00), but in
this scene 85 % of red DNs are < 1000 and vegetation red has a median DN of
421: the pixels carry **no** offset. Applying the declared one first produced
NDVI values up to 1,927 (impossible), then, after masking negative
reflectance, left only 11.8 % of pixels. The module now raises
`OffsetInconsistent` when > 10 % of usable pixels go negative (84.2 % here);
the declared-offset workflow run FAILED permanently, and the published run
used an explicit `--assume-offset 0` recorded in the asset metadata. This
override rests on pixel statistics only — **ESA's product documentation was
not consulted**, and the provider's metadata may be right for other scenes.

Independent plausibility check (SCL class, a different algorithm over the same
scene, read by separate code): vegetation (n = 3.81 M) mean NDVI 0.727
(p10/p90 0.52/0.89); not-vegetated (n = 0.56 M) 0.253; water (n = 7.8 k) 0.105
with a wide spread (−0.32…0.67 — shoreline/turbid pixels; water is the weakest
class); unclassified 0.08.

Honest limits: one scene, one date, one window; no ground-truth validation;
SCL shares the scene's processing so it is a consistency check, not
independent truth; topographic shadow (SCL 2) removes 15 % of this alpine
window; no time series, no EVI/SWIR indices; **regional DEM/terrain pilots
were not done**.

**Two latent defects found by this first real run, fixed:** (1) the raster
workflows' later stages read the previous stage's output from `ctx.input`,
which the engine never provides — `raster_register`/`raster_activate` (and the
derivative pipelines) could not complete in a real workflow run; they had only
been unit-tested per stage. (2) COG conversion hard-coded `predictor=3`
(float-only), so every integer raster (e.g. uint16 Sentinel bands) failed.

## 14. Metrics (M9-N)

Gateway `GET /metrics` (Prometheus text 0.0.4; `X-Admin-Token` required and
the token must be configured — otherwise 403): `meridian_gateway_requests_total{family,status}`
and `meridian_gateway_request_seconds` (histogram, 12 buckets 5 ms–30 s, measured to
response headers) from an outermost middleware, so 401/403/429 rejections
returned early by auth/rate limiting are counted; all existing
`incr`/`timed` counters are exported. Labels are the route *family*, never
the path (60 bogus paths created no new series; tested). Cost: 1.7 µs per
request for one labelled counter + one histogram; a render is 0.16 ms.

Defects found while building it: `TIMINGS` stored one float per observation
for the life of the process (unbounded growth in a gateway/worker) — now fixed-size histograms;
a hostile metric *name* could inject a forged `# TYPE` line through the HELP text
(found by a strict parser test) — HELP no longer embeds caller-supplied names.

Limits: only the gateway process exposes the endpoint; worker, search, tile
and routing processes keep their own counters un-exported. Stock Prometheus
needs `http_headers` (v2.55+) or a sidecar to send `X-Admin-Token`. No
alerting rules or dashboards were written.

## 15. Renderer labels and visual regression (M9-F)

`renderer/test/visual/run.mjs` — real Chromium + SwiftShader, real engine,
fixture `scene.pmtiles` (37 real-coordinate places in 8 scripts, 3 polygons, 1
road; byte-deterministic). **22/22 checks pass**; two deliberate mutations
(inverting label priority; widening the road 2.5→4 px) each make it fail.

Alps view (z6, 1000×600): 26 candidate labels → 14 placed, 0 overlapping pairs,
every dropped label is blocked by a placed label of ≥ priority; Zürich (402k)
displaces the neighbouring Dübendorf (28k); Milano (1.37M) placed. World view
with overlap allowed: all 37 places labelled; scripts with real glyphs in this
environment: arabic, armenian, cjk, cyrillic, georgian, greek, hebrew, indic,
latin, thai. Layer pixel contribution (Alps): regions-fill 111,331, road 375,
points 858, region outline 0 (see below).

Defects found and fixed: (1) label collisions within a layer were resolved by
tile feature order, so a hamlet could suppress a city — now `text-priority`
(higher wins; the demo style uses population) and tiles carry a validated
`population` property (`BUILD_VERSION` 1.1 so partitions regenerate);
(2) the label-texture cache key concatenated fields without separators
(("X",11) and ("X1",1) collided); (3) `textCoverage()` counted scripts whose
glyphs were absent (tofu boxes) as rendered — missing glyphs are now detected
(canvas comparison against .notdef) and reported via `textMissing()`.

Found, NOT changed: a `line` layer over polygon features draws nothing. That is
the deliberate guard from the GEO-0006 review (finding #1), so I left it and
pinned it with a test; but the demo style (`renderer/src/main.js`) adds
`-line` layers over polygon classes expecting outlines, so those layers are
inert. Needs a spec decision (explicit polygon-outline opt-in).

Limits: not in CI; geometry golden bound to this Chromium/SwiftShader; pilot
tiles not rebuilt with `population`; no glyph-quality/shaping judgement.

## 16. Tile-read memory, synthetic only (2026-12-06, `6517874`)

Not a re-run of the pilot. No PostGIS and no release artifact were available.
`tracemalloc` on a generated FeatureCollection of 20,000 points:

| parse | bytes | peak bytes |
|---|---:|---:|
| `json.loads` of the whole document | 3,533,385 | 22,296,587 |
| `iter_geojson_features` (one feature retained) | 3,533,385 | 199,336 |

Ratio about 112× on this input. It measures the parser, not tile-worker RSS,
not database reads, and not the ~90 MB pilot GeoJSON. The historical ~700 MB
RSS and ~645 s / ~24 s partition times in the earlier sections are unchanged
by that synthetic run.

## 17. Local M5 pilot tile rebuild (2026-12-06, ADR-0016)

This is the database on the development PostGIS container
(`meridian-geospatial-platform-postgis-1`, PostgreSQL 16.4, PostGIS 3.4),
not the 114,631-entity seven-region release from the earlier cloud run.
That larger release is not in this database.

| item | value |
|---|---|
| release | `rel-m5-pilot-01` (stayed active) |
| entities / search docs | 51,246 / 51,246, one global generation |
| input GeoJSON | 33,286,543 bytes, sha256 `50cee812c3291c08edab510c86976736b47c3e23319a629386fec0dd96c06ab7` |
| workflow | `5f596b0a-fd99-4858-8e1d-e1a0f8cfddd8` |
| bins | 9 |
| zooms | 0–7 (z8 was not requested) |
| tiles | 459 (1, 2, 3, 9, 18, 45, 106, 275) |
| archive | 18,172,567 bytes |
| sha256 | `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9` |
| tileset | `rel-m5-pilot-01-adr0016-webmerc`, status active |
| previous active | `rel-m5-pilot-01-v2-webmerc` retired, file kept (1,235 tiles, z0–8) |
| wall clock | 415 s from workflow start to finish |
| sampled peak Python RSS | 255 MB (20 s samples of the worker process; not a continuous profiler) |
| geometry rejections | 0 |
| feature reads across partitions | 204,984 (coarse zooms each read the whole release; finer zooms read one bin) |

Search coverage index built from the active generation at zoom 6:
51,246 points, 0 out of range, 106 cells reported by the build
(119 rows once country splits are counted). The largest country slices
are about 3,000 features each (NP, TH, JP, FR, GE, GR, EG, UA). That is
the bounded M5 pilot, not worldwide coverage.

In-process search on this machine (18 logical CPUs, 24 requests, one
global generation, not HTTP, not the old 4-vCPU seven-region load test):
concurrency 1 → 6.9 req/s, p50 62 ms, p95 252 ms; concurrency 4 → 36 req/s,
p50 71 ms, p95 100 ms. `benchmarks/load_m9.py` was **NOT RUN** because it
binds the gateway to port 8080, which the deploy web container already uses,
and its CPU sampler reads `/proc`.

Live gateway on 127.0.0.1:8800 (auth off for this local process only, not
committed): TileJSON 200 for zoom 0–7; HTTP Range 206 of the archive;
forward search for Tokyo returned Tokyo and Tokyo Prefecture; coverage
cells in bbox 135,34,141,37 returned 2 served cells and 1,539 features.
A browser on http://127.0.0.1:8090 rendered the tileset (zoom 4, 12 tiles
ready) and, after choosing Tokyo, zoomed to 8 with the place card showing
population 9,733,276 and coordinates 35.6895, 139.6917. Routing through
the same gateway, after the routing service was started, returned a
Delaware car route of 80,577 m and 5,932 s with 1 alternative. That graph
is one region, not worldwide coverage. pytest was not run against this
database because the suite truncates tables.


