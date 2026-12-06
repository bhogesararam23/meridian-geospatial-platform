# GEO-0011 — Blockers, gaps and alternative paths

## Genuine blockers

- **No hard blocker.** Remaining scope is large, not blocked (see
  TASK.md). One environmental fact shaped the run: the cloud container had
  no Docker daemon and no PostGIS; PostGIS 3.4 was installed with apt
  (operator-approved) and a scratch cluster run locally, so the compose
  deploy path (`docker-compose.deploy.yml`) was **NOT RE-RUN** this session
  (only unit/CI-level evidence for it).
- Dataset admissions (§6.1): geoBoundaries is now admitted per unit (100 of 198
  ADM1 units, 98 quarantined — see RESULTS_M9 §6c); its blanket card claim was
  withdrawn. Who's On First, HDX COD-AB and other candidates are not yet
  evaluated; the per-unit rules are metadata-based, not legal review.

## Known gaps (not blockers — scheduled work)

- ~~**§8.4 bounded-memory archive assembly**~~ — **closed** in `3aca27f`
  (`put_file`, 48 MiB publish peak < 6 MiB). Remaining ceiling: each tile
  partition worker still parses the whole release GeoJSON (see §8.3).
- **§8.4 (historical note):** `store.put(key, data)`
  requires full `bytes` (content-addressed key embeds sha256).
  `tile_assemble` currently does `buf.getvalue()` → full archive as
  bytes → 2× memory for large archives. Proper fix needs a
  `put_file`/streaming protocol on `ObjectStore` (hash-while-write for
  local; multipart upload for S3). Deferred to M9-E; pilot archives
  (~MBs) unaffected.
- **§8.1 centroid fallback:** `_degraded_point_entry` still converts
  oversized polygons/lines to centroid points. Proper fix (clip +
  zoom-dependent simplify + diagnostic accounting) is M9-E scope;
  must not ship silently — tracked, not waived.
- **§8.3 spatial tile partitioning:** current partitions are
  (matrix, zoom); a zoom partition re-reads all release features.
  Global scale needs spatial subdivision — M9-E.
- **Full GeoNames ingest (§7.2):** ~400MB dump; feasible, scheduled
  as dedicated work package with checkpointed batches.
- **SwiftShader E2E:** software WebGL decode takes 15–45s per run;
  visual-regression suite must use tolerant waits (waitDecodeIdle
  pattern established).

## Environment notes

- Dev PG: `127.0.0.1:55432`, db `meridian` (pilot) / `meridian_test`
  (scratch — tests TRUNCATE; never point tests at `meridian`).
- Deploy PG: `127.0.0.1:55433`, project `meridian-deploy`, empty
  post-clean-install.
- Local services run via `python -m uvicorn meridian.<svc>.server:app`
  with `MERIDIAN_PG_*` env; nohup-detached processes died once —
  prefer foreground/background exec sessions for longevity.

## Added this session (measured, open)

- **Tile partitions re-read the whole release** (§8.3): the "fixed ~645 s per
  partition" was a per-feature pyproj Transformer construction — fixed
  (~24–25 s now, c90f7c4). Each partition still parses the whole release at
  ~700 MB RSS; spatial partitioning + bounded per-tile feature reads remain.
- **Federated search latency** grows with active regions (sequential fan-out).
- **Staged-snapshot retention:** each refreshed snapshot stages another full
  copy of rows (new snapshot sha); the immutability trigger prevents pruning.
  A partition-by-snapshot + detach policy is needed before the second refresh.
- **Release GeoJSON artifact** (90 MB) is still loaded whole by the tile
  engine and by `ReleaseService.build` (peak 2.7 GB RSS at 114k entities).
- ~~Unidentified intermittent test failure~~ — **closed**: two test bugs found and fixed (API-key tamper test `7bf9002`; per-thread cache test compared reused `id()`s, fixed in the PR #3 review commit). Neither was a product defect.
- **Still open (all partial, none complete):** dataset admissions beyond one geoBoundaries unit (M9-B), a second lawful road source (M9-H), regional DEM/terrain pilots (M9-I), coverage explorer UI, TLS profile, PITR, spatial tile partitioning + centroid fallback, independent review.

- **EO offset provenance (M9-I):** the NDVI pilot used `--assume-offset 0` on
  evidence from pixel statistics; confirm against ESA/Sinergise product
  documentation for each processing baseline before scaling EO products.

- **Polygon outlines (M9-F):** `line` layers skip polygon features by an accepted
  guard (GEO-0006 review #1); the demo style's `-line` layers over polygon
  classes therefore draw nothing. Decide an explicit opt-in (e.g. a
  `line-geometry: "outline"` layout key) via the style spec before changing it.
- **Label priority needs rebuilt tiles (M9-F):** tiles built before BUILD_VERSION
  1.1 lack `population`; rebuild the pilot tileset for priority-ordered labels.
- **Visual harness golden is environment-bound:** the geometry PNG depends on the Chromium/SwiftShader build; the `renderer-visual` CI job installs the pinned playwright's Chromium. If CI and local output diverge, regenerate with `node visual/run.mjs --update` and review the PNG.
- **EO/raster workflow inputs are operator-trusted:** `index_compute` opens whatever `/vsicurl/` or local paths the workflow input names; only the dataset card's eligibility is checked. Do not expose `raster_index` submission to clients without a host allowlist.
