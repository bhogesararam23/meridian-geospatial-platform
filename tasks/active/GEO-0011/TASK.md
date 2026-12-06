# GEO-0011 — M9 Global Expansion, Production Data Plane & Platform Engineering

Turn Meridian from a developer preview into a measurable, regionalized
geospatial platform. Full mandate received 2025-12-04 (supersedes the
earlier self-derived workstream list; see BASELINE_AUDIT.md for the
starting-state classification).

**Branch:** `task/GEO-0011-m9-remaining` (continues the merged PR #2 checkpoint, main@9fbcc4d)
**Status:** in_progress — **partial M9 checkpoint (PR #3), NOT M9 completion.** See WORKLOG sessions 3–4.

## Work packages (mandate §21) and status

Legend: **done** = implemented, tested, and measured on real data in this
milestone; **partial** = some verified capability, named gaps remain;
**not started** = no work this milestone. Nothing is marked done unless the
acceptance evidence exists (see WORKLOG.md ledger and benchmarks/RESULTS_M9.md).

| Pkg | Focus | Status | Evidence / what remains |
|---|---|---|---|
| M9-A | Stabilisation: PMTiles verify, deploy bootstrap, raster concurrency | **partial** | Fixed: `migrate()` advisory-lock leak that hung CLI calls (`acd445a`), gateway coverage 500s (`d16a03d`), CI never ran provider/renderer checks on branches (`075a860`), bounded-memory archive publication (`3aca27f`). **NOT RE-RUN:** deploy clean-install (no Docker daemon in this environment), raster concurrency stress, browser E2E. |
| M9-B | Source intelligence / admissions | **partial** | **Done:** per-unit rights admission (`meridian admit`, migration 0022): a live survey of the geoBoundaries ADM1 index (198 units) showed the licence is per country, so the card's blanket CC BY 4.0 was withdrawn; 100 units admitted, 98 quarantined (80 ODbL/OSM, 13 ShareAlike, 5 unreconciled/custom); gate enforced in `acquire` and the governed pipeline; NZL-ADM1 → 17 governed entities, CHE/JPN/CAN refused live. **Open:** only ADM1 surveyed and only 1 unit ingested; Who's On First, HDX COD-AB (unverified) and other candidates not evaluated; the rule-based reading is not legal review. |
| M9-C | Global ingestion (GeoNames full, regional pilots) | **partial** | **Done for GeoNames:** 13,484,704 features + 19,255,463 alt names staged resumably (kill-9 tested, reconcile ok, independent count equal); 7 regional pilots = 114,631 governed entities. **Open:** any second dataset/format at scale, streaming-extraction audit of the other adapters, G-NaF/Overture-class sources. |
| M9-D | Spatial coverage model, APIs, explorer | **partial** | **Done:** persisted measured cell index (5.78 M staged points, 7 active layers), per-country gap attribution + "promote next", `/v1/data/coverage/cells|attribution`, CLI, SDK. **Open:** coverage explorer UI; multi-source attribution (current `min(staged,served)` join is exact only while one dataset feeds both layers). |
| M9-E | Vector scale: spatial partitioning, bounded memory | **partial** | **Done:** bounded-memory archive publish; **root cause of the "fixed ~645 s per partition" found and fixed** — a pyproj Transformer was built per feature (96 % of partition time); cached per thread → ~24–25 s per partition (≈26×), part sha256 identical (c90f7c4). **Open:** spatial subdivision of a partition, per-partition feature reads (each partition still parses the whole release), centroid fallback for oversized features (§8.1); a full z0–7 rebuild was not re-timed end-to-end. |
| M9-F | Renderer labels, geometry correctness, visual regression | **partial** | **Done:** label placement extracted to a pure module with `text-priority` (a village could suppress a city — fixed), label-cache key collision fixed, missing-glyph (tofu) detection so coverage disclosure is honest, tiles now carry validated `population` (tile build 1.1); browser visual harness (`renderer/visual/`, `npm run test:visual`, 22 checks, mutation-tested, run by the `renderer-visual` CI job): geometry pixel golden + placement invariants + script coverage; renderer node suite 52 pass. **Open:** one scene; polygon outlines in `line` layers are blocked by an accepted guard (the demo style's `-line` layers draw nothing — needs a spec decision); the pilot tiles were NOT rebuilt with `population`; no curved/line labels, no glyph-quality judgement. |
| M9-G | Search: multilingual eval, regional generations | **partial (substantial)** | **Done:** 331-query source-derived golden set (Latin, Arabic, Greek, Hebrew, Han) + evaluator; regional generations with independent activation/rollback, overlap guard, federation; ranking 1.1; autocomplete defect fixed; retrieval/reverse cost fixes. **Open:** typo robustness (hit@1 47.6 %), parallel federation, golden set is circular by construction (an independent set is needed). |
| M9-H | Routing: regions, 2+ adapters, alternatives, eval | **partial** | **Done:** real alternative routes (penalty method, per-call penalties, stretch/overlap/loop limits) in the service, offline router and API; evaluated on real TIGER (300 county pairs, 120 statewide pairs; independently validated); Delaware 3-county merged region (99.93 % connected). **Open:** only ONE lawful road adapter (TIGER; OSM stays quarantined) — a second source was not added; latency (~2 s p50 statewide with alternatives) needs preprocessing; no sparse-network evaluation; routing graph generations for DE not persisted to the pilot DB. |
| M9-I | Raster: terrain, EO indices, regional pilots, scale | **partial** | **Done:** NDVI/NDWI normalised-difference indices (block-wise, SCL cloud masking, fail-closed offset check), governed `raster_index` workflow, fixed-range NDVI colormap, real Sentinel-2C scene → published NDVI asset + tiles (eastern Switzerland); fixed two latent defects (raster workflow stage chaining; integer COG predictor). **Open:** declared-vs-actual offset conflict resolved from pixel evidence only (ESA docs not checked); one scene/date/window; no regional DEM/terrain pilot; no time series; no raster stress re-run. |
| M9-J | Freshness: monitors, change detection, rebuild triggers | **partial** | **Done:** snapshot-anchored change detection (live: both GeoNames snapshots current), rebuild plan, `refresh_snapshot` workflow (acquire→stage→reconcile), SSRF-hardened probes, API/CLI/SDK. Promotion/activation deliberately non-automated. **Open:** scheduled runs; a real upstream-change event (changed path is unit-tested only); staged-snapshot retention. |
| M9-K | Regional releases + `.mrregion` | **partial (substantial)** | **Done:** region registry + versioned region releases (migration 0021), spatially subset `.mrregion` 2.0 (PMTiles tiles copied verbatim by bounds; COG windowed copy), deep verify, independent activation/rollback per region, content-identity staleness, gateway `/v1/regions*`, CLI, TS SDK; real CH/JP/NZ packages built and activated (8527f42, c90f7c4). **Open:** release-level (not just artifact-level) regions, S3 streaming, region packages for search indexes. |
| M9-L | Public platform: OpenAPI, SDKs, docs | **partial (substantial)** | **Done:** OpenAPI snapshot; TypeScript SDK (18/18); **Python SDK** (`sdks/python`, stdlib-only, 46 tests incl. the real gateway app, redirect/key-leak and checksum tests, TS-parity and OpenAPI-coverage tests — which found `/v1/data/raster` missing from both SDKs; now added). **Open:** not published to PyPI/npm; no async client; no hosted docs site. |
| M9-M | Scale: DB/storage/worker review | **partial** | Measured, not just reviewed: WAL, per-request connection churn, Postgres-bound search, GIL-bound thread workers, unbounded prefix retrieval, whole-release reads. Findings fixed where cheap; others in BLOCKERS. No formal partitioning review (ADR-0005 still deferred). |
| M9-N | Ops: security, metrics, backup/restore, hardening | **partial** | **Done:** real backup/restore drill (15/15 fingerprints), workflow cancel, SSRF controls, migrate-lock fix; **Prometheus `/metrics` on the gateway** (admin-token gated, fail-closed; per-family/status counters + latency histograms incl. early 401/403/429 rejections; bounded label cardinality; ~1.7 µs/request) and a fix for unbounded in-process timing lists. **Open:** only the gateway exposes metrics (workers/search/tile/routing counters are not exported); TLS profile; PITR/WAL archiving (NOT configured); deploy hardening re-verification (no Docker). |
| M9-O | Benchmarks, integration tests, G1/G2/G3 reviews | **partial** | **Done:** RESULTS_M9.md (ingest, promotion, release, coverage, tile build, HTTP load p50/p95/p99 + CPU/RSS, backup drill, quality), 3 reviews with dispositions. **Open:** the reviews are self-adversarial (not independent); load test is one box, one worker/service, closed-loop. |

**M9 status: IN PROGRESS — NOT COMPLETE.** Every package is at best *partial*:
no package is marked done. Largest open items: dataset admissions beyond one
unit, a second lawful road source, regional DEM/terrain pilots, coverage
explorer UI, spatial tile partitioning + centroid fallback, TLS profile,
PITR/WAL archiving, an independent (non-author) review, and re-runs of the
Docker deploy stack, S3/MinIO tests and browser E2E (NOT RUN: no Docker daemon).

## Completed and verified in earlier sessions

- PMTiles multi-zoom assembly fix + rebuilt pilot archive (z0–8,
  1235 tiles) — verified via reader, tile server, gateway, E2E.
- Deploy compose isolation (`meridian-deploy`) + clean-install proof.
- Raster render semaphore + 120s gateway timeout; E2E 18/18.
- `/v1/data/coverage` endpoint + tile-build `manifest.bounds`.
- Terrain derivatives, `.mrregion` build/verify, bounds-based coverage grid,
  curated OpenAPI (see the earlier worklog).

## Acceptance (mandate §24–28)

See mandate document. Tracked per-package in WORKLOG.md; final PR
must separate completed / partial / blocked with evidence.

## Packet files

TASK.md (this) · BASELINE_AUDIT.md · WORKLOG.md · REVIEWS.md ·
HANDOFF.md · DECISIONS.md · BLOCKERS.md · `benchmarks/RESULTS_M9.md`.
