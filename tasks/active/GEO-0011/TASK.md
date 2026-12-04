# GEO-0011 — M9 Global Expansion

Expand Meridian from the single-region pilot to credible global
coverage: multi-zoom vector archives, raster coverage model, freshness,
advanced layers, scale and performance.

> Scope note: no milestone brief file exists in the repository for
> GEO-0011. This packet reconstructs scope from `docs/roadmap/ROADMAP.md`
> (M9 line), commit history on `task/GEO-0011-global-expansion`, and
> observed defects. Workstreams are self-derived and labelled; treat
> them as proposals pending owner confirmation.

## Spec sources
- `docs/roadmap/ROADMAP.md` — M9: "quality, freshness, advanced layers,
  coverage, scale, performance"
- `tasks/active/GEO-0010/TASK.md` — deferred items handed to M9
  (formal load benchmark, OpenAPI for proxied families)

## Workstreams (self-derived)
- [x] **A — PMTiles multi-zoom assembly fix.** `tile_assemble` merged
  only the last zoom partition (`tiles = _decode_part(data)` overwrite
  bug); archives silently contained one zoom. Fixed with streaming
  k-way merge over per-zoom partitions, duplicate/conflict detection,
  actual-zoom metadata. Tests: `tests/test_tile_assemble.py` (7).
- [x] **A2 — Pilot archive rebuild.** `rel-m5-pilot-01-v2-webmerc`:
  1235 tiles z0–8 (was 776 tiles z0–3 sparse), sha `74bdbc1a…`,
  verified via PMTiles reader + tile server + gateway tilejson +
  browser E2E world-view render. Old tileset retired.
- [x] **P — Deployment isolation.** Deploy compose now declares
  `name: meridian-deploy` (separate containers/networks/volumes from
  dev project); Postgres host port 55433. Verified as clean install:
  fresh pgdata → migrate → all healthy → apikey → `/v1` 200s.
- [~] **B — Coverage model.** `/v1/data/coverage` endpoint live
  (per-family zooms/counts/bounds, `data:read`); tile builds now
  persist `manifest.bounds` (finest-zoom tile-footprint union);
  pilot archive backfilled. Remaining: bounds for pre-existing
  archives generally, coverage diff/gap reporting.
- [ ] **C — Freshness.** Source-record staleness surfacing, release
  cadence docs, `last_acquired` exposure in catalogue.
- [ ] **D — Advanced layers.** Hillshade/terrain derivatives, additional
  raster pilots beyond Sentinel-2.
- [ ] **E — Scale.** Formal load benchmark (p50/p95/p99, multi-worker)
  deferred from GEO-0010; gateway + tile + search capacity numbers.
- [~] **F — Performance.** Raster cold-cache stampede FIXED: global
  render semaphore (`MERIDIAN_RASTER_MAX_RENDERS`=4) + raster tiles
  get 120s BIG_READ; E2E 18/18 green. Remaining: formal numbers (E).
- [ ] **G — Reviews/closeout.** Adversarial reviews, RESULTS_M9,
  HANDOFF, PROJECT_STATUS.

## Acceptance (self-derived)
- [x] PMTiles archives contain every zoom partition, verified by test
  and by reading the rebuilt archive directly.
- [x] World-zoom (z0–z3) vector render works through gateway; E2E
  asserts it.
- [x] Deploy compose cannot collide with dev compose; clean-install
  path verified end-to-end.
- [ ] Coverage discoverable via API.
- [ ] Load benchmark numbers recorded in `benchmarks/RESULTS_M9.md`.
- [ ] All changes committed per-commit on `task/GEO-0011-global-expansion`.

## Risks / open questions
- Original M9 brief not in repo — workstream list may diverge from
  owner intent; flagged for confirmation.
- Deploy stack raster service showed 503s/timeouts during E2E burst —
  root cause not yet isolated (cold COG cache vs. concurrency).
- Dev Postgres (port 55432, project `meridian-geospatial-platform`)
  still holds pilot data; deploy DB (55433) is intentionally empty
  post-clean-install — pilot release artifacts live on host path and
  are not preloaded into deploy.
