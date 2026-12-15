# GEO-0005 — Adversarial Review Dispositions

Three independent read-only review agents examined the M3 implementation
after Workstreams A–I. Findings below are grouped by review; each lists
severity, the defect, the fix, and the regression coverage. Residual
risks are stated honestly rather than papered over.

## Review 1 — Data integrity & workflow recovery

| # | Sev | Finding | Disposition |
|---|-----|---------|-------------|
| 1 | CRIT | Heartbeat thread shared the activity's DB connection — a slow query could stall heartbeats and a crashed worker could leave a lease looking alive / corrupt the activity conn | FIXED: `worker.py` uses a dedicated heartbeat connection, never the activity conn |
| 2 | CRIT | Partial-write rollback gaps: an activity that wrote some rows then failed could leave orphaned canonical effects on retry | FIXED: stage activities run inside explicit transactions; failure rolls back |
| 3 | HIGH | Lease-lost handling: worker continuing after lease expiry could double-execute | FIXED: lease-lost detected via heartbeat/claim checks; execution aborts |
| 4 | HIGH | `retry_state` machine: exhausted retries could be re-claimed incorrectly | FIXED: explicit retry_state transitions; dead-letter path tested |
| 5 | MED | `stage_attempts` audit rows could be silently dropped when operator retry reset `attempt=0` (unique collision on stage_id+attempt_no+worker_id) | FIXED: migration 0006 adds `retry_epoch` to `workflow_stages`/`stage_attempts` + new unique index |
| 6 | MED | `candidate_matches` concurrent/zombie double-insert | FIXED: unique partial index `candidate_matches_current_pair_uniq` + `ON CONFLICT DO NOTHING` in match engine |

Regression coverage: `tests/test_workflow_db.py` (crash/lease/concurrency/
idempotent-resubmit cases), `tests/test_match_db.py`.

## Review 2 — Geographic & identity correctness

| # | Sev | Finding | Disposition |
|---|-----|---------|-------------|
| 1 | HIGH | MatchEngine name-only signal renormalized to ~1.0 → `strong` for same-name records with no geometry ("Springfield" trap) | FIXED: `match/engine.py` requires minimum scored-signal mass for `strong`; golden eval `strong_false_positives` = 0 |
| 2 | HIGH | Shapefile DBF decoded as utf-8 strict — cp1252 files crashed whole extraction | FIXED: `extract/shapefile.py` falls back to cp1252+replace with warning; regression test `test_cp1252_dbf_falls_back_instead_of_crashing` |
| 3 | HIGH | `axis_order` accepted arbitrary strings; matcher and geometry boundary interpreted 4326 oppositely | FIXED: closed `_VALID_AXIS_ORDERS` vocabulary in `canonical/geometry.py`; unknown axis → quarantine; matcher scores geometry only on explicit lon/lat evidence |
| 4 | MED | Antimeridian detection only fired on >350° bbox span — typical 170°→−170° edges missed | FIXED: `_has_antimeridian_edge` detects >180° vertex jumps in any part; still recorded-not-cut (consumers must `cut_antimeridian`) |
| 5 | MED | M-ordinate geometries silently corrupted by axis swap (M read as Z) | FIXED: XYM geometries quarantined before swap |
| 6 | MED | Release export ignored geometry valid-time — picked first 'valid' row regardless of window | FIXED: `release/engine.py` selects the valid geometry version covering today, falls back to newest valid |
| 7 | LOW | GeoParquet hardcoded `axis_order: lon_lat` for all CRSs; missing `crs` → None | FIXED: `extract/geoparquet.py` derives axis from CRS label (only unambiguous lon/lat labels → `lon_lat`, else `unknown`); absent crs → `OGC:CRS84` per spec |
| 8 | LOW | GeoPackage similar axis/CRS label issues | FIXED: `extract/gpkg.py` uses blob-level srs when present, `_LONLAT_CRS_LABELS` whitelist for axis |
| 9 | LOW | Name-block recall: LIKE prefix on raw names missed normalized forms ("St. Paul's") | FIXED: SQL-side normalization mirrors `normalize_name` before prefix match |
| 10 | LOW | `_bbox_cells` dead code; quality `_KNOWN_CRS` treated EPSG:4326 as clean pass without axis evidence | FIXED: dead code removed; quality `_r_crs` quarantines `axis_order='unknown'` |

Residual risk: `cut_antimeridian` is still not invoked in the ingest path —
antimeridian geometries are stored verbatim with warnings (documented;
consumers must cut). Polar geometry (>90° handling) relies on the same
verbatim+warning policy.

## Review 3 — Licensing & publication integrity

| # | Sev | Finding | Disposition |
|---|-----|---------|-------------|
| 1 | HIGH | Extract stage's `licence_domain` was caller-controlled workflow input — licence laundering path | FIXED: `pipeline/stages.py` loads the dataset card and derives the domain from it; mismatched input is rejected |
| 2 | HIGH | Release artifacts used fixed filenames (`release.geojson`) — cross-release overwrite; `activate()` never re-hashed | FIXED: content-addressed filenames `{kind}-{sha256[:16]}.{ext}`; `_verify_artifacts` re-hashes every artifact + manifest at activate/rollback; regression tests added |
| 3 | HIGH | `_check_gates` ignored child licence domains (assertions/geometry/source records) and quality outcomes | FIXED: gates now union child domains, reject in-scope source records with fail/quarantined quality assessments, and require per-entity source-record lineage |
| 4 | HIGH | `rollback()` could reactivate a never-activated 'built' release, bypassing gates | FIXED: rollback restricted to 'retired' releases + same manifest gates + artifact verification; regression test added |
| 5 | MED | `_check_domain_evidence` only rejected fully-disjoint domains — partial over-claim passed | FIXED: proposals may not claim substantive domains unsupported by evidence; under-claim remains safe (apply unions). Regression test `test_overclaimed_domain_quarantined` |
| 6 | MED | Non-'valid' geometries shipped as `geometry:null` with no manifest signal | PARTIAL: export still omits invalid geometry (correct), but gate already rejects quarantined geometry versions; non-valid-but-not-quarantined cases remain a known gap — recorded as residual risk |
| 7 | LOW | `releases.version` racy, no UNIQUE | FIXED: migration 0007 adds `UNIQUE(version)` |
| 8 | LOW | GeoParquet export wrote no `geo` metadata — output wasn't readable as GeoParquet | FIXED: `_export_parquet` writes WKB geometry column + GeoParquet 1.0.0 metadata (`OGC:CRS84`) |

Residual risks (honest):
- `_next_key`/`_next_version` remain read-then-insert; the UNIQUE
  constraints now make collisions fail loudly rather than corrupt, but a
  retry wrapper would be nicer (acceptable for single-operator use).
- Release artifact `locator` stores absolute paths — portable manifest
  replay requires the artifact directory; checksums are the integrity
  anchor.
- `DOMAIN_COMPAT` in `canonical/policy.py` is currently unused (apply-time
  union is the enforcement); left in place as documentation of intent.

## Verification

- Full suite after remediation: `254 passed` (DB-backed, real PostGIS at
  127.0.0.1:55432) plus new regression tests — see WORKLOG for the final
  count.
- Migration 0006 (workflow audit epoch + match dedup index) and 0007
  (release version unique) applied to the dev database.
