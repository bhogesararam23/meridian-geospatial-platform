# GEO-0011 — Handoff (M9 continuation checkpoint)

## Session 5 (2026-12-06) — read this first

**Branch:** `main`. **Started:** `a6325dd`. **Code:** `6517874` (tile bins,
no centroid fallback, ADR-0016), `cc5d340` (search prune, key cache).
Working tree after those commits was clean of code; this documentation
commit follows them. **Do not revive** `task/GEO-0011-m9-remaining`.

M9 is still **IN PROGRESS**. The tile workflow now streams z3 NDJSON bins.
That was proved on synthetic features and unit tests. It was **not** proved
on the pilot release: PostGIS was not configured (`MERIDIAN_PG_PASSWORD`
unset) and Docker was not running.

**Next engineering task:** rebuild the real pilot tileset through
`tile_build` on the ADR-0016 path, record RSS, bytes read, feature counts,
and the archive checksum, and confirm `population` is in the tiles. Then
re-run `benchmarks/load_m9.py`.

**Historical checkpoint below** (PR #3) is still accurate for what it
measured. Where it says centroid fallback and whole-release parses are
open, session 5 closed the code path and left the pilot measurement open.

**Merged:** PR #3 → `main@95be9a2` (follow-on to merged PR #2, `9fbcc4d`). **Was branch:** `task/GEO-0011-m9-remaining`. Verify this file against `git status`, `git log` and a test run
— do not assume it is right (AGENTS.md §8). PR #3 was squash-merged into
`main` as `95be9a2` (tree identical to reviewed head `e1cf0f3`, 9/9 PR checks green). Next work
should branch from current `main`, not from `95be9a2` alone; the old task branch is superseded.

**M9 is IN PROGRESS, not complete.** This is a *partial checkpoint* (PR #3);
no package is marked done. See TASK.md for per-package status and BLOCKERS.md
for the open list.

## 1. What this checkpoint adds (architecture)

```
acquire ─► data/archive (immutable, sha256, ledger)            [existing]
            │
            ├─ ingest geonames (meridian/ingest/geonames_bulk.py)
            │    batched COPY → source_records / source_alt_names (staging tier,
            │    immutable) ; ingest_checkpoints cursor committed PER BATCH
            │    → kill -9 safe, resumable, advisory-locked, reconcile()
            │
            └─ promote_region pipeline (ingest/region.py + pipeline/stages.py)
                 derive region-scoped staged view (adapter geonames-staged:<region_key>,
                 alt names attached set-based, licence domains kept apart)
                 → map → match → quality → propose → verify → decide   [UNCHANGED governed stages]
                       │
                       ▼ entities (114,631)  → release (compact DB manifest if > 64 MiB)
                       ├─ search_index workflow, one generation PER REGION (scope, countries)
                       │     one active per scope, country-disjoint, federated queries, ?region=
                       ├─ tile_build (PMTiles, bounded-memory publish)
                       └─ coverage index (coverage_cells): staged vs served per cell+country

Added in the PR #3 checkpoint (all verified on real data, see RESULTS_M9 §6b–§15):
  region registry (0021) + spatial-subset `.mrregion` 2.0; per-unit rights
  admission (0022, `meridian admit`) gating `acquire` and `ingest_dataset`
  (`unit_key`); route alternatives (`meridian/routing/alternatives.py`);
  spectral indices + `raster_index` workflow (`meridian/raster/indices.py`);
  Python SDK (`sdks/python`); gateway `/metrics`; renderer label placement
  (`labels.js`), glyph check (`fontcheck.js`) and browser visual harness
  (`renderer/visual/`); tile BUILD_VERSION 1.1 (`population`).

freshness snapshots → rebuild plan → refresh_snapshot (acquire→stage→reconcile)
   (promotion / release / activation are NEVER automated)
```

New migrations (apply in order, immutable once applied): `0015_bulk_ingest`,
`0016_region_scan_index`, `0017_match_name_block_index`,
`0018_search_generation_scope`, `0019_coverage_cells`, `0020_snapshot_checks`,
`0021_region_registry`, `0022_unit_admissions`.

Key decisions: DECISIONS.md D6–D18. Reviews: REVIEWS.md (G1–G3, self-adversarial).
Measurements: `benchmarks/RESULTS_M9.md` + `benchmarks/results/*.json`.

## 2. Environment (this run) and how to recreate it

The cloud container had **no Docker and no PostGIS**. PostGIS was installed with
`apt-get install postgresql-16-postgis-3` (operator-approved) and a scratch
cluster was run from `/var/lib/pgscratch` (owned by `postgres`) on port 55432:
databases `meridian` (pilot state, 23 GiB) and `meridian_test` (tests TRUNCATE
it — never point tests at `meridian`). None of this survives the container; the
pilot state is **reproducible from the commands below** (≈ 20 min of staging +
≈ 25 min promotion + search builds), the raw GeoNames files from
`download.geonames.org` (sha256 in RESULTS_M9 §0).

```bash
export MERIDIAN_PG_USER=meridian MERIDIAN_PG_PASSWORD=… MERIDIAN_PG_HOST=127.0.0.1 MERIDIAN_PG_PORT=55432
export MERIDIAN_PG_DB=meridian_test      # tests
python -m pytest tests -q                # 804 passed, 5 skipped (S3 endpoint) at the checkpoint
(cd sdks/typescript && npm ci && npm test)   # 18 pass
(cd renderer && npm ci && npm test && npm run test:visual)   # 52 pass (2 skips) / 22 visual checks (needs Chromium)
```
`docker-compose.deploy.yml` was **NOT RUN** this session. CI (GitHub Actions)
runs `registry-quality`, `documentation-quality`, `canonical-quality`
(PostGIS service, Python 3.12), `provider-quality` (gateway/SDK/deployment-config)
and `renderer-quality` (unit tests + the `renderer-visual` browser job) on
task-branch pushes.

## 3. Operations — commands

```bash
# 0) database (note: migrate() no longer leaks its lock; safe beside a worker daemon)
python -m meridian db migrate

# 1) acquire real data (policy-gated, hash-verified, immutable archive)
python -m meridian acquire geonames --url https://download.geonames.org/export/dump/allCountries.zip --root data/archive
python -m meridian acquire geonames --url https://download.geonames.org/export/dump/alternateNamesV2.zip --root data/archive

# 2) resumable staging (safe to Ctrl-C / kill -9 and re-run the same command)
python -m meridian ingest geonames --features-sha <sha>
python -m meridian ingest geonames --alt-sha <sha>
python -m meridian ingest status ; python -m meridian ingest reconcile --features-sha <sha> --alt-sha <sha>

# 3) governed regional promotion (workers are PROCESSES; --run-tag bumps the idempotency key)
python scripts/promote_regions.py --features-sha <sha> --alt-sha <sha> --region JP --region CH --workers 4
python -m meridian workflow cancel <workflow_id> --reason "…"   # stops an unfinished workflow loudly

# 4) release + regional search generations
python - <<'PY'      # (no CLI wrapper yet)
from meridian.db import connect; from meridian.release.engine import ReleaseService
c=connect(); r=ReleaseService(c,actor="op"); rel=r.build({}, release_key="rel-…"); c.commit()
r.activate(rel["release_id"], reason="…"); c.commit()
PY
# per region: submit workflow "search_index" {"release_key":…, "scope":"jp", "countries":["JP"]}
# and run `python -m meridian workflow run --daemon` processes.

# 5) coverage + freshness
python -m meridian coverage build-staged --snapshot-sha256 <sha> --feature-class P --feature-class A
python -m meridian coverage build-search ; python -m meridian coverage attribution --zoom 6
python -m meridian freshness snapshots --root data/archive ; python -m meridian freshness plan

# 6) quality, load, backup
python benchmarks/build_golden_m9.py … ; python benchmarks/eval_search_m9.py --out benchmarks/results/search_m9.json
python benchmarks/load_m9.py --duration 15 --levels 1,8,32 --out benchmarks/results/load_m9.json
python scripts/backup_drill.py --src meridian --dst meridian_restore --dump-dir <empty dir> --exclude-data source_alt_names
```

New operations (checkpoint): `python -m meridian region define|release|activate|list|releases|build --subset|verify --deep`;
`python -m meridian admit survey --level ADM1 --record | acquire --unit NZL-ADM1 [--simplified] | list`;
`python scripts/ingest_unit.py --unit … --url …`; `python scripts/publish_s2_index.py --item-url … --bbox … --key … [--assume-offset 0]`;
`python benchmarks/eval_alternatives_m9.py`; `GET /metrics` (header `X-Admin-Token`).

API additions: `/v1/data/regions*`, `alternatives` in route responses, `GET /v1/data/coverage/cells`, `/coverage/attribution`;
`?region=` on `/v1/search`, `/v1/geocode/*`, `/v1/autocomplete`;
`/v1/indexes/active` lists active regions. Scopes: `data:read` / `search:read`.

## 4. Known limitations and risks (verify, do not trust)

1. **Not complete:** every package is partial (e.g. M9-B: one geoBoundaries unit ingested; M9-H: one lawful road source; M9-I: one scene, no DEM pilot); see TASK.md.
2. **Search is Postgres-CPU-bound**: ~18 req/s on 4 cores with 7 regions
   (federation is sequential: ~7× the index queries). Needs parallel/pruned
   fan-out or read replicas before real traffic.
3. **Tile builds were slow for a fixable reason:** each zoom partition cost ~645 s at
   114k features because a pyproj Transformer was built per feature; fixed in
   c90f7c4 (~24–25 s per partition, identical output). Partitions still parse the
   whole release (no spatial subdivision), so a global build still needs M9-E work.
4. **Staging grows without bound:** a refreshed snapshot stages another full
   copy (immutability trigger forbids pruning) — design snapshot partition +
   detach before the second refresh.
5. **Golden set is circular** (derived from the indexed data); the evaluation
   numbers are consistency measurements, not user-quality evidence.
6. **Pilot entities predate review-G1 fixes** (no `alt_snapshot` on derived
   records); 100,010 inert orphan derived rows exist under the old adapter id.
7. **Backups are logical only**; PITR/WAL archiving is NOT configured. The drill
   excluded the data of one leaf table (`source_alt_names`) for disk space and
   proved it from the dump stream instead.
8. **Gateway is the tile bottleneck** (per-request auth + usage DB work).
9. ~~Unidentified intermittent failure~~ — **root-caused and fixed** (test bug, not a product
   defect): the API-key test's tampered key equalled the real key 1 run in 64 (see WORKLOG).
10. **Not re-run:** Docker deploy stack and image build (no daemon; CI's `deployment-config` job covers the build), S3/MinIO tests, browser E2E (`e2e/run.mjs`), raster stress. The renderer WAS changed (labels, glyph check) and has a new visual harness; the old E2E was not re-run against it.
13. **Pilot tiles not rebuilt** with `population` (BUILD_VERSION 1.1); admission rules are metadata-based, not legal review; the NDVI offset override rests on pixel statistics only (ESA docs not checked); alternatives/latency limits are in RESULTS_M9 §12.
11. Reviews G1–G3 were written by the code's author — repeat independently.
12. The "diagnose the current remote error" request could not be tied to a
    single failing command; see WORKLOG Part 1 for what was found instead.

## 5. Next actions (priority order) — updated 2026-12-06

1. Rebuild the pilot tileset with `tile_build` on ADR-0016 (`BUILD_VERSION` 1.2) and record RSS, duration, checksum, and `population`. The code path is in; the measurement is not.
2. Re-run `benchmarks/load_m9.py` against the pruned federation and the key cache. Do not quote the old 18.6 req/s figure as the new result.
3. Independent (non-author) review. Session 5's review is self-review (REVIEWS.md).
4. M9-B/H/I: more lawful admissions, a second lawful road source, DEM/terrain, EO docs for the offset override.
5. Coverage explorer UI; polygon-outline style-spec decision; TLS; PITR/WAL; snapshot retention.
6. Docker deploy, S3/MinIO, browser E2E where a daemon exists.
7. Declare M9 complete only when acceptance is genuinely met.
