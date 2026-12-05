# GEO-0011 — Handoff (M9 continuation checkpoint)

**Branch:** `task/GEO-0011-m9-remaining` (follow-on to merged PR #2). **Base:**
`main@9fbcc4d`. **Code checkpoint:** `64e39fa`; documentation commits follow it
(`git log --oneline 64e39fa..HEAD`). The next agent must verify this file
against `git status`, `git log` and a test run — do not assume it is right
(AGENTS.md §8).

**M9 is IN PROGRESS, not complete. No PR was opened.** See TASK.md for
per-package status and BLOCKERS.md for the open list.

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

freshness snapshots → rebuild plan → refresh_snapshot (acquire→stage→reconcile)
   (promotion / release / activation are NEVER automated)
```

New migrations (apply in order, immutable once applied): `0015_bulk_ingest`,
`0016_region_scan_index`, `0017_match_name_block_index`,
`0018_search_generation_scope`, `0019_coverage_cells`, `0020_snapshot_checks`.

Key decisions: DECISIONS.md D6–D13. Reviews: REVIEWS.md (G1–G3, self-adversarial).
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
python -m pytest tests -q                # 633 passed, 5 skipped (S3 endpoint) at the checkpoint
(cd sdks/typescript && npm ci && npm test)   # 17 pass
```
`docker-compose.deploy.yml` was **NOT RUN** this session. CI (GitHub Actions)
runs `registry-quality`, `documentation-quality`, `canonical-quality`
(PostGIS service, Python 3.12) and — since `075a860` — `provider-quality` on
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

API additions: `GET /v1/data/coverage/cells`, `/coverage/attribution`;
`?region=` on `/v1/search`, `/v1/geocode/*`, `/v1/autocomplete`;
`/v1/indexes/active` lists active regions. Scopes: `data:read` / `search:read`.

## 4. Known limitations and risks (verify, do not trust)

1. **Not complete:** M9-F/H/I not started, M9-B partial (per-unit admission, 1 unit ingested); see TASK.md.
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
10. **Not re-run:** Docker deploy stack, S3/MinIO tests, browser E2E, raster
    stress. The renderer was not touched.
11. Reviews G1–G3 were written by the code's author — repeat independently.
12. The "diagnose the current remote error" request could not be tied to a
    single failing command; see WORKLOG Part 1 for what was found instead.

## 5. Next actions (priority order)

1. Independent review of REVIEWS.md + a re-run of the CI at the final head.
2. M9-E: spatial tile partitioning + per-partition bounded feature reads;
   remove the fixed per-zoom cost.
3. M9-G/N: parallel/pruned federated search; gateway auth/usage off the hot path
   (connection pooling) — then re-run `load_m9.py`.
4. M9-K: region registry + spatially subsetted `.mrregion`.
5. M9-B/H/I/F: lawful dataset admissions (rights evidence first), routing regions
   and alternatives, regional raster/terrain, renderer visual regression.
6. Staged-snapshot retention/partitioning; PITR; metrics endpoint; TLS profile.
7. Open the single PR against `main` only when acceptance is genuinely met.
