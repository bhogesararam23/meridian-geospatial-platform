# GEO-0011 — M9 Global Expansion, Production Data Plane & Platform Engineering

Turn Meridian from a developer preview into a measurable, regionalized
geospatial platform. Full mandate received 2025-12-04 (supersedes the
earlier self-derived workstream list; see BASELINE_AUDIT.md for the
starting-state classification).

**Branch:** `task/GEO-0011-global-expansion` · **Base:** `main@539518b`
**Status:** in_progress (continuation run 2026-12-04 checkpointed; see WORKLOG session 3)

## Work packages (mandate §21) and status

Legend: **done** = implemented, tested, and measured on real data in this
milestone; **partial** = some verified capability, named gaps remain;
**not started** = no work this milestone. Nothing is marked done unless the
acceptance evidence exists (see WORKLOG.md ledger and benchmarks/RESULTS_M9.md).

| Pkg | Focus | Status | Evidence / what remains |
|---|---|---|---|
| M9-A | Stabilisation: PMTiles verify, deploy bootstrap, raster concurrency | **partial** | Fixed: `migrate()` advisory-lock leak that hung CLI calls (`acd445a`), gateway coverage 500s (`d16a03d`), CI never ran provider/renderer checks on branches (`075a860`), bounded-memory archive publication (`3aca27f`). **NOT RE-RUN:** deploy clean-install (no Docker daemon in this environment), raster concurrency stress, browser E2E. |
| M9-B | Source intelligence / admissions | **not started** | No new dataset was rights-verified or admitted. Only change: declared `allCountries.zip` on the existing GeoNames card. |
| M9-C | Global ingestion (GeoNames full, regional pilots) | **partial** | **Done for GeoNames:** 13,484,704 features + 19,255,463 alt names staged resumably (kill-9 tested, reconcile ok, independent count equal); 7 regional pilots = 114,631 governed entities. **Open:** any second dataset/format at scale, streaming-extraction audit of the other adapters, G-NaF/Overture-class sources. |
| M9-D | Spatial coverage model, APIs, explorer | **partial** | **Done:** persisted measured cell index (5.78 M staged points, 7 active layers), per-country gap attribution + "promote next", `/v1/data/coverage/cells|attribution`, CLI, SDK. **Open:** coverage explorer UI; multi-source attribution (current `min(staged,served)` join is exact only while one dataset feeds both layers). |
| M9-E | Vector scale: spatial partitioning, bounded memory | **partial** | **Done:** bounded-memory archive publish (`put_file`). **Open:** spatial partition subdivision (each zoom partition costs a fixed ~645 s at 114k features; z0–7 build 37 min), per-partition feature reads, centroid fallback for oversized features (§8.1). |
| M9-F | Renderer labels, geometry correctness, visual regression | **not started** | Unchanged from the prior state (E2E 18/18 was earlier; not re-run). |
| M9-G | Search: multilingual eval, regional generations | **partial (substantial)** | **Done:** 331-query source-derived golden set (Latin, Arabic, Greek, Hebrew, Han) + evaluator; regional generations with independent activation/rollback, overlap guard, federation; ranking 1.1; autocomplete defect fixed; retrieval/reverse cost fixes. **Open:** typo robustness (hit@1 47.6 %), parallel federation, golden set is circular by construction (an independent set is needed). |
| M9-H | Routing: regions, 2+ adapters, alternatives, eval | **not started** | Delaware TIGER only; alternatives still a stub. |
| M9-I | Raster: terrain, EO indices, regional pilots, scale | **not started** | Unchanged (hillshade/slope/aspect from the earlier session). |
| M9-J | Freshness: monitors, change detection, rebuild triggers | **partial** | **Done:** snapshot-anchored change detection (live: both GeoNames snapshots current), rebuild plan, `refresh_snapshot` workflow (acquire→stage→reconcile), SSRF-hardened probes, API/CLI/SDK. Promotion/activation deliberately non-automated. **Open:** scheduled runs; a real upstream-change event (changed path is unit-tested only); staged-snapshot retention. |
| M9-K | Regional releases + `.mrregion` | **partial** | Independently activatable **search** regions done. **Open:** region registry, release-level regions, spatially subsetted `.mrregion` (still ships whole artifacts), S3 streaming. |
| M9-L | Public platform: OpenAPI, SDKs, docs | **partial** | OpenAPI snapshot regenerated; TypeScript SDK covers regions/coverage/freshness (17/17). **Open:** no Python SDK exists in the repo. |
| M9-M | Scale: DB/storage/worker review | **partial** | Measured, not just reviewed: WAL, per-request connection churn, Postgres-bound search, GIL-bound thread workers, unbounded prefix retrieval, whole-release reads. Findings fixed where cheap; others in BLOCKERS. No formal partitioning review (ADR-0005 still deferred). |
| M9-N | Ops: security, metrics, backup/restore, hardening | **partial** | **Done:** real backup/restore drill (15/15 fingerprints), workflow cancel, SSRF controls, migrate-lock fix. **Open:** metrics endpoint, TLS profile, PITR/WAL archiving (NOT configured), deploy hardening re-verification. |
| M9-O | Benchmarks, integration tests, G1/G2/G3 reviews | **partial** | **Done:** RESULTS_M9.md (ingest, promotion, release, coverage, tile build, HTTP load p50/p95/p99 + CPU/RSS, backup drill, quality), 3 reviews with dispositions. **Open:** the reviews are self-adversarial (not independent); load test is one box, one worker/service, closed-loop. |

**M9 status: IN PROGRESS — NOT COMPLETE.** Required packages M9-B, M9-F, M9-H,
M9-I are not started and several others have named open items; no PR has been
opened for this reason.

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
