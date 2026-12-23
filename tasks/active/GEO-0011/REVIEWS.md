# GEO-0011 — Adversarial reviews (M9 continuation run)

Three reviews, each performed by *attacking the code as shipped* (reading it
for failure modes, then reproducing with a test or a real run) rather than
re-reading intentions. Every finding lists evidence, severity, disposition and
the commit. "OPEN" means not fixed in this run.

Method note: these were written by the same agent that wrote most of the code
under review, so they are **not independent**. AGENTS.md §6 forbids treating an
agent's own assertion as independent verification; they are recorded as
self-adversarial reviews and should be repeated by a different reviewer before
M9 is declared complete.

---

## G1 — Data integrity, provenance and licence isolation
Scope: `ingest/geonames_bulk.py`, `ingest/region.py`, `promote_region`
pipeline, release compaction, `coverage.py`.

| # | Finding | Evidence | Sev | Disposition |
|---|---|---|---|---|
| G1-1 | Batches were not durable: `conn.transaction()` is only a savepoint inside psycopg's implicit outer transaction, so a mid-run failure rolled back **all** progress and a kill would lose everything. | `test_failure_midway_keeps_cursor_and_resumes` failed on first run (`lines_done` 0 ≠ 10); negative control (commit removed) fails again. | High | **Fixed** before first commit of the loader (`d630c4d`); second-connection durability assertion added. |
| G1-2 | Regional workflows shared `(dataset, snapshot, adapter, version)` so every region's match/propose/verify/decide re-processed all regions' derived records. | Live: 4 backends blocked on the same `candidate_matches` inserts for minutes (`pg_blocking_pids`). | High | **Fixed** (`0944005`): region-specific adapter id + regression test. 100,010 orphan derived rows from the cancelled run remain (immutability trigger forbids deletion); inert, documented in D7. |
| G1-3 | Derived records did not record **which alt-name snapshot** they were built from. | Test `test_record_names_its_alt_name_snapshot` failed. | Medium | **Fixed** (`c37ef89`). **Caveat:** the 114,631 pilot entities were promoted *before* this fix; their alt snapshot is recoverable from the `promote_region` workflow input (`alt_snapshot`) but not from the record. Re-promotion not done. |
| G1-4 | Refreshing the alt-names snapshot was a silent no-op: the region identity omitted it, so the dedup key kept the old names (`accepted=0`). | `test_different_alt_snapshot_is_a_different_scope_not_a_noop` failed. | Medium | **Fixed** (`c37ef89`): alt snapshot is part of the region key. |
| G1-5 | Alt names were attached irrespective of **licence domain** — names staged under another domain would be laundered into a feature's domain (AGENTS §5). | `test_alt_names_from_another_licence_domain_are_not_attached` failed. | High (latent: today both are the same `open` GeoNames dataset) | **Fixed** (`c37ef89`): attach only when domains are equal; excluded count reported. |
| G1-6 | The release manifest embedded every entity's full state in one `jsonb`; at 114,631 entities the insert failed (`jsonb … exceeds 268435455 bytes`). | Real failure on the pilot DB. | High (blocked the pipeline) | **Fixed** (`621a73c`): compact DB manifest + artifact reference above 64 MiB, explicit error beyond. |
| G1-7 | `source_records` staging for a *changed* snapshot adds another full copy of rows (new snapshot sha) and the immutability trigger forbids pruning — unbounded growth with refreshes. | Reasoning + trigger text (`reject_mutation`). The pilot DB is 23 GB after one snapshot (source_records 12 GB, source_alt_names 8 GB). | Medium | **OPEN**: needs per-snapshot partitioning + detach policy before a second refresh (BLOCKERS). |
| G1-8 | `coverage` "served" is `min(staged, served)` per (cell, country): a *different* served feature in the same cell can mask an unserved one. | Reasoning. Exact only while both layers come from the same dataset (true now; GeoNames P/A staged ⊇ served). | Medium | **Documented** (D10, `coverage.py` docstring); becomes wrong the day a second dataset feeds search. OPEN for multi-source. |
| G1-9 | `verify_hash` re-hashes the full 422 MB archive on every resume. | Code. ~2 s. | Low | Accepted (it is the integrity guarantee). |
| G1-10 | A job interrupted with `max_batches` leaves its `extraction_runs` row `running` until completion. | Code. | Low | Accepted; visible in `ingest status`. |

Independent checks performed: `unzip -p … | wc -l` = 13,484,704 equals the
table count; all rows have exactly 19 columns (`awk NF!=19` = 0); 6 rejected
alt rows were confirmed to be source rows with an empty name column;
`reconcile` re-derives counts from the tables (0 orphan alt names).

---

## G2 — Concurrency, operations and security
Scope: `db.migrate`, workflow `cancel`, worker pool, search activation and
federation, freshness probing, gateway.

| # | Finding | Evidence | Sev | Disposition |
|---|---|---|---|---|
| G2-1 | **`migrate()` leaked a session-level advisory lock**: the first long-lived CLI process (`workflow run --daemon`) held it forever; every later CLI call hung. | `pg_locks`: idle backend holding the lock; 3 CLI processes blocked > 700 s. Two regression tests failed with `LockNotAvailable` before the fix. | **High** (production hang; introduced by `3a2e1ae`) | **Fixed** (`acd445a`): transaction-scoped lock, table creation inside it, `migrate()` ends its own transaction. |
| G2-2 | `HTTPException` was never imported in `gateway/server.py`: every validation error in `/v1/data/coverage/grid` and `/gaps` was an opaque 500. | New HTTP test returned 500; `NameError` reproduced. | Medium (shipped in `872e7a2`) | **Fixed** (`d16a03d`) + guard test for grid/gaps. |
| G2-3 | Freshness probe had **no SSRF controls** (private/loopback/metadata addresses, scheme, credentials, redirect hops) unlike acquisition. | 4 of 5 new tests failed. | **High** | **Fixed** (`e6a939f`): validated URL, manual redirects re-validated per hop, capped at 5. |
| G2-4 | With several active generations, `retrieve._gen(conn, None)` silently picked one → answers from a single region. | Test failed (no exception). | Medium | **Fixed** (`fa5e995`): raises `AmbiguousGeneration`. |
| G2-5 | No way to stop a workflow; the only options were editing rows or letting it finish. | Needed it live. | Medium | **Fixed** (`0e8e8f8`): `Engine.cancel` + CLI; zombie-worker test. **Limitation:** cancel does not undo side effects already committed by a running stage and does not kill the process until its lease ends. |
| G2-6 | Worker threads in one interpreter shared a GIL: ~40 entities/s with Postgres idle. | `ps`: driver 105% CPU, backends `idle in transaction`. | Medium (perf) | **Fixed** (`4fafedd`): process pool. |
| G2-7 | Match name-blocking was an unindexed regexp scan per source record (O(N·M)). | 20.3 ms/lookup at 35k assertions; 3 workers blocked minutes. | High at scale | **Fixed** (`53bc628`): bounded-prefix expression index, 0.26 ms (79×); oracle test vs the old query. An unbounded index failed to build (`index row size 2920 exceeds…`) — also found and handled. |
| G2-8 | Federated search fans out **sequentially** over active generations. | p50 156 ms / p99 1.1 s with 7 regions (in-process). | Medium | **OPEN** (D9): parallel fan-out and pruning by query script/country. |
| G2-9 | Search activation overlap check could race. | Reasoning. | Low | Serialised with `pg_advisory_xact_lock`; DB unique index backs the per-scope rule (test). |
| G2-10 | Tile partition workers each parse the whole release GeoJSON (90 MB → ~700 MB RSS per worker). | RSS sampling during the real build. | Medium | **OPEN** (spatial partitioning not implemented). |
| G2-11 | `deploy` stack and Docker compose path were **not re-run** (no Docker daemon in this container). | `docker ps` error. | Info | Recorded `NOT RUN`; CI `provider-quality` (which builds the deploy stack checks) is green on the branch. |
| G2-12 | One full-suite run (1 of 11) showed a failure whose test name I did not capture; not reproduced in 7 later runs (2 under 6 busy-loops). | Run log filtered. | Unknown | **OPEN**, honestly unresolved. Final-head output is kept whole. |

Security notes: new endpoints (`/v1/data/coverage/cells|attribution`) inherit
the `data:read` scope from the path prefix (HTTP test: 401 without a key, 403
without scope, 400 on bad input). The attribution endpoint caps `limit` at 250.

---

## G3 — Measurement validity and product claims
Scope: golden set, evaluator, ranking change, coverage claims, benchmarks.

| # | Finding | Evidence | Sev | Disposition |
|---|---|---|---|---|
| G3-1 | **Circularity:** the golden set is derived from the same GeoNames data the index is built from, so it measures retrieval consistency, not real-world user satisfaction. | By construction. | High (interpretation) | **Disclosed** in RESULTS_M9 and every commit message. Not an independent test set. |
| G3-2 | The first `prefix` metric was unfair (asked a random place to win a many-way tie) and made autocomplete look worse than it is… but it also hid a **real** defect. | First run: prefix hit@10 69%; manual probe showed `autocomplete("shib")` returning *Shia000…* | High | Metric redesigned (expected = most populous match); defect fixed (`6c2da32`, failing-first tests): prefix hit@10 69% → 97.6%. Both numbers are recorded in the worklog. |
| G3-3 | Ranking change tuned on the evaluation set → overfitting risk. | `5e55c9a` changed one rule. | Medium | The weight (5.0) was **already in the code and unused**; nothing was tuned; effect measured on the *unchanged* set (66.8% → 76.7% hit@1, no category/region regressed). Still same-source (G3-1). |
| G3-4 | "Same-name-equivalent" hit@1 could be used to excuse misses. | Metric design. | Medium | Reported **alongside** strict hit@1, never instead; GeoNames really does hold duplicate features per town (e.g. two "Peseux"). Headline numbers are strict. |
| G3-5 | Eval latency is measured **in-process**, not over HTTP under concurrency. | Code. | Medium | The formal load benchmark (RESULTS_M9) measures HTTP latency separately; the eval's latencies are labelled in-process. |
| G3-6 | Coverage ratio "1.98% served" depends on the promotable classes (P,A) chosen for the staged layer. | `coverage_builds.filter`. | Medium | The filter is stored with each build and printed; the all-class denominator would be 13.5M (0.85%). Both stated. |
| G3-7 | Typo robustness is weak (hit@1 47.6%) and only hit@10 (95.2%) looks healthy. | Eval. | Medium | **OPEN** — reported plainly; no fuzzy ranking work done. |
| G3-8 | Non-Latin sample sizes are small (Arabic 14, Greek 14, Han 13, Hebrew 11, kana 1). 100% hit@1 on n=11–14 is not a strong claim. | Counts. | Medium | Counts shown next to every figure. |
| G3-9 | Claims that were **not** attempted: new lawful dataset admissions, routing regions/alternatives, `.mrregion` spatial subsetting, EO indices, renderer visual regression. | — | — | Marked not started in TASK.md; M9 is **not** claimed complete. |

Net assessment: the measured platform capability gained in this run is real
(13.5M-row resumable staging, 114,631 governed entities in 7 regions, 7
independently activatable search generations, persistent measured coverage,
snapshot-anchored freshness) and several latent production defects were found
and fixed by testing. The evaluation numbers are circular-by-construction and
must not be read as external quality evidence.


---

## Pre-merge code review (high effort, `origin/main...HEAD`)

Four angles (line-by-line, removed-behaviour, cross-file, conventions); 10
findings. Four were `important`; all four were fixed before merge with tests.

| # | Finding | Sev | Outcome |
|---|---|---|---|
| 1 | Prefix LIMIT 300 (and autocomplete's 400) applied before country/type/bbox filters, so filtered queries could lose all prefix candidates | important | **Fixed** — filters moved into the candidate SQL; discriminating test fails on old code |
| 2 | Federated responses unioned per-region "no candidates matched" warnings | important | **Fixed** — intersection + recomputed low-confidence note; 3 tests |
| 3 | Load benchmark left an all-scope API key behind | important | **Fixed** — revoked in `finally`; refuses a database whose name lacks 'test' unless `--allow-non-scratch` |
| 4 | Freshness Range-fallback GET could read a whole file into memory | important | **Fixed** — streamed and closed unread; test fails on old code |
| 5 | Freshness SSRF check is not DNS-pinned (TOCTOU), unlike acquisition | nit | **Documented** — residual DNS-rebinding window recorded in `_probe` docstring; URLs are operator-controlled, only HEAD/1-byte GET sent |
| 6 | No supported way to retire a generation (global → regional migration) | nit | **Fixed** — `retire_generation` (+ service, `python -m meridian search retire`), refuses the only active generation without `--force`; 3 tests |
| 7 | `coverage build_staged` counts non-point geometries as "out of range" | nit | **Fixed** — reported as `features_non_point`; also guards `ST_X`, which raises on non-points; test |
| 8 | Backup drill deleted dump/restore on failure; unquoted identifiers | nit | **Fixed** |
| 9 | `tile_assemble` leaked a temp-file handle on the empty-matrix path | nit | **Fixed** |
| 10 | Commit types `ci`/`perf` are not in AGENTS.md §9.2's list (3 published commits) | nit | **Accepted** — history is published; only listed types used from here |

Verification after the fixes: `python -m pytest tests` → 666 passed, 5 skipped (S3 endpoint) at the final fix.

## PR #3 review (code-review pass at medium effort; same session as the author — NOT independent)

| # | Severity | Finding | Disposition |
|---|---|---|---|
| P1 | important | Pipeline `acquire` bound a unit admission only to the publisher's host, so NZL's admission could fetch CHE's quarantined file | FIXED: URL must contain `/gbOpen/<ISO>/<ADM>/` of the unit (`unit_url_matches`); regression test |
| P2 | important | `admit acquire` applied a survey-time decision to the publisher's current record | FIXED: live record is re-classified and must match the recorded boundary id and licence text |
| P3 | important | Allowlist was word-order sensitive: "Attribution 4.0 NonCommercial" was admitted | FIXED: NC/ND/research-only terms quarantine in the licence or detail; 6 licence variants tested |
| P4 | nit | `admit acquire` crashed on malformed unit / network error | FIXED: validated, JSON errors |
| P5 | nit | Alternatives searched before the primary route was validated | FIXED: computed after the legs succeed (service and offline) |
| P6 | nit | Python SDK read timeouts escaped as raw `TimeoutError` | FIXED + 2 tests (incl. no partial file) |
| P7 | nit | Visual harness not in CI; first CI run also failed because `node --test` discovered it | FIXED: moved to `renderer/visual/`, playwright pinned, `renderer-visual` job |
| P8 | found by CI | `test_cache_is_per_thread` compared `id()` of freed objects (ids reused) | FIXED: keeps the objects alive |
| P9 | accepted | `raster_index` opens operator-supplied `/vsicurl/` paths without a host allowlist | NOT FIXED: operator-only input, recorded in BLOCKERS |

## Session 5 self-review (2026-12-06) — NOT independent

The same agent that wrote `6517874` and `cc5d340` read the diff and the
tests. This is not an independent review. AGENTS.md §6 still requires one
before M9 is called complete.

| # | Finding | Evidence | Sev | Disposition |
|---|---|---|---|---|
| S5-1 | Centroid substitution published a point for a line or polygon. | `test_degraded_point_entry_for_capped_feature` expected `Point`. | High | **Fixed** (`6517874`). World polygon at z10 with `max_tiles=10` is `rejected` / `fanout_exceeded` and emits nothing. |
| S5-2 | Every partition parsed the release DOM. | `tile_partition_encode` called `_release_features`. | High | **Fixed for the workflow** (`6517874`). Finer zooms read one bin. Zooms below 3 still stream every bin. `build_tileset` still calls `_release_features`; it has no production caller. |
| S5-3 | Antimeridian union bbox bins a feature into every cell. | Reasoning on `prepare_feature` + `bounds`. | High | **Fixed.** Cells are computed per part. Test: dateline line uses fewer than 16 z3 cells. |
| S5-4 | Spatial parts of one zoom interleave tile ids, so zoom-ordered concatenation fails. | New k-way test. | High | **Fixed.** `_kway_merge_parts`. Conflicting bytes still fail. |
| S5-5 | Country filter still queried every region. | `SearchService._federate` listed every active generation. | Medium | **Fixed** for ISO alpha-2 only (`cc5d340`). Names are not pruned. |
| S5-6 | Parallel queries on the request connection would hide uncommitted rows or share one connection across threads. | psycopg connections are not thread-safe. | High | **Fixed.** Parallel only when `transaction_status` is idle, on fresh connections, max 4. |
| S5-7 | A 2s key cache can serve a revoked key. | Cache design. | Medium | **Accepted with a bound.** `revoke_key` drops the id immediately in-process. SQL revocation elsewhere waits for the TTL. Failures are not cached. Usage and rate limits are not cached. |
| S5-8 | Pilot RSS, load benchmark, and `test_tile_jobs_db.py` were not run. | No `MERIDIAN_PG_PASSWORD`, Docker daemon absent. | High (evidence) | **OPEN.** Do not treat the synthetic `tracemalloc` ratio as the pilot result. |
| S5-9 | This review is not independent. | Same author. | Process | **OPEN.** |

---

## Independent review — issue #51 (2026-12-23)

**Reviewer:** independent agent session (Devin subagent), not the author of
any code under review. **Commit reviewed:** `origin/main` @
`94f1a588c49a3025699b4d2908a9d86ec7f1a698`. **Scope per #51:**
`meridian/admission/`, `meridian/raster/indices.py` + the `--assume-offset`
override, `meridian/region/`, `meridian/acquire/ogc_features.py` (GEO-0015
Campaign 05). Method: read the code, traced the enforcement path end-to-end
(card → policy gate → stage → package), ran the targeted offline test files,
and checked the Sentinel-2 offset claim against primary documentation.

### I1 — Per-unit licence admission (`meridian/admission/units.py`, `meridian/acquire/policy.py`, `meridian/pipeline/stages.py`, `meridian/cli.py` admit)

**Verdict: substantially confirmed-good; one low-severity gap.**

Confirmed by reading + tests (`test_unit_admission*.py`, offline-runnable
subset green; PostGIS-gated tests skipped locally — `MERIDIAN_PG_OPTIONAL=1`):

- Fail-closed classification is real, not cosmetic: ODbL→`osm` domain,
  ShareAlike→quarantine, NC/ND/research-only/educational terms quarantine in
  *either* the licence text or `licenseDetail` (`units.py:71-72,100-102`),
  non-trivial detail must reconcile with the declared licence
  (`units.py:121-126`), unknown/custom licences quarantine
  (`units.py:103-107`). OSM-derived `boundarySource` is forced into the osm
  domain (`units.py:109-113`).
- Evidence honesty holds: `record_admissions` defaults `verification_status`
  to `rule_admitted`/`quarantined`, never `verified` (`units.py:266-268`);
  `observed_at`/`decided_at`/`expires_at`/`rule_version` are separate fields
  (`units.py:256-283`); `admitted_unit_card` refuses stale, expired,
  re-evaluation-flagged, URL-mismatched, and non-rule_admitted/non-verified
  admissions (`units.py:322-345`); the policy gate independently re-checks
  `rule_admitted` scope/expiry (`policy.py:57-75`). The dataset-level
  geoBoundaries card is `admission_status: candidate`,
  `licence_domain: unclassified`, `verification.status: unverified`
  (`source-manifests/datasets/geoboundaries.json:60-68`) → fail-closed; there
  is no dataset-level bypass of per-unit admission.
- P1/P2 fixes verified in code: `admission_url_matches` normalises scheme/
  host/port/path before comparison (`units.py:138-165`); `admit acquire`
  re-classifies the *live* publisher record and refuses on any drift in
  decision/boundary_id/licence_text/URL (`cli.py:791-804`); the `acquire`
  stage additionally pins host + admitted URL (`stages.py:114-124`).
- Append-only `unit_admissions` with latest-decision-wins ordering
  (`units.py:288-304`) means a later quarantine supersedes an earlier admit.

Defects / gaps:

| # | Finding | Evidence | Sev |
|---|---|---|---|
| I1-1 | `extract` stage re-checks only `decision == "admitted"` — it does **not** enforce `requires_re_evaluation` or `expires_at` staleness, unlike `admitted_unit_card`. A workflow whose `acquire` completed before expiry can still extract/propose after the admission lapses (replayed stages skip acquire). | `meridian/pipeline/stages.py:186-191` vs `units.py:327-331` | Low |
| I1-2 | OSM-source detection matches only the substring `openstreetmap` in `boundarySource`; abbreviations/other spellings ("OSM", "Open Street Map") would not be caught by that check — the ODbL licence rules still catch most such units, so impact is limited. | `units.py:109` | Low |
| I1-3 | `record_admissions` accepts a caller-supplied `verification_status` including `independently_verified`, which would produce a card claiming `verified`. No in-repo caller passes it (CLI survey omits it → `rule_admitted`), but the trust boundary is the caller, not the schema. | `units.py:246,266-268,337-339` | Low (note) |

### I2 — Sentinel-2 spectral indices + `--assume-offset` (`meridian/raster/indices.py`, `scripts/s2_index.py`, `scripts/publish_s2_index.py`, `meridian/raster/jobs.py`)

**Verdict: mechanism confirmed-good and honestly disclosed; the offset claim
is now partially verified against primary documentation — one residual gap.**

- `compute_index_cog` uses the source's declared scale/offset, masks negative
  reflectance and zero-sum pixels with counted reasons, refuses (and deletes
  the partial output) when >10 % of usable pixels go negative
  (`indices.py:162-170`), and echoes all inputs in the result
  (`indices.py:187`). Nothing is silently clipped.
- The override path is explicit and recorded end-to-end:
  `s2_index.py:63-64` emits `offset_override{declared,used}`;
  `publish_s2_index.py:46-47,53-54` stores `declared_offset` and
  `offset_override_reason` into the workflow scene metadata →
  `index_compute` → asset `extra_meta.derivative` (`jobs.py:231-239`). The
  published asset therefore carries the override disclosure; the BLOCKERS.md
  entry (lines 66-68) and RESULTS_M9 §13 disclose that ESA docs were not
  consulted at publish time.

External verification performed for this review (2026-12-23):

- **ESA primary docs confirm the physics:** Copernicus S2 PSD / SciHub
  bulletin — processing baseline ≥ 04.00 (operational 2022-01-25) adds a
  band-dependent `BOA_ADD_OFFSET` = −1000 DN so that
  `BOA = (DN + BOA_ADD_OFFSET)/QUANTIFICATION_VALUE`, i.e. STAC
  `scale=0.0001, offset=-0.1` is the correct conversion *when the COG DN
  retains the +1000 offset*.
- **The provider's own docs confirm per-item variance:** Element84 Earth
  Search `docs/collections/sentinel-2-l2a.md` — "the offset has been applied
  to *some* of the Items"; whether it was applied must be determined per
  asset/item.
- **The provider has a documented metadata defect matching this case:**
  Element84/earth-search issue #71 (open) — `raster:bands[].offset` is
  unreliable for some `sentinel-2-l2a` items; the authoritative signal is the
  item property `earthsearch:boa_offset_applied`. The Meridian scripts read
  only `raster:bands[].scale/offset` and never consult
  `earthsearch:boa_offset_applied` (`s2_index.py:43-48`,
  `publish_s2_index.py:43-47`). For the pilot scene the pixel-statistics
  evidence (85 % of red DNs < 1000, vegetation median DN 421) is exactly the
  signature of an item whose COGs already carry the offset while
  `raster:bands.offset` still declares −0.1 — consistent with issue #71 —
  so `--assume-offset 0` is *plausible and honestly recorded*, but it remains
  **an inference, not a verified fact for that item**. Cheap authoritative
  fix: read `earthsearch:boa_offset_applied` (fall back to processing
  baseline heuristic) before trusting or overriding `raster:bands.offset`.

Defects / gaps:

| # | Finding | Evidence | Sev |
|---|---|---|---|
| I2-1 | `compute_index_cog` never checks that the SCL layer's CRS matches the band CRS. `ds_scl.window()` interprets bounds in the SCL dataset's own CRS; a mismatched-CRS classification layer would silently sample the wrong geography (docstring claims "any resolution", not "any CRS"). Holds for Sentinel-2 same-tile assets in practice. | `indices.py:103,141-148` | Low-Medium (latent) |
| I2-2 | `raster_index`/`index_compute` opens operator-supplied `/vsicurl/` paths with no host allowlist — already recorded as P9 (accepted, BLOCKERS.md:77). Confirmed still open; do not expose submission to clients. | `jobs.py:198-226`, BLOCKERS.md | Accepted-risk (re-confirmed) |
| I2-3 | `--assume-offset` override verified as *consistent with* a known provider defect, but the scripts do not read the authoritative `earthsearch:boa_offset_applied` item property; per-item verification remains undone for the published asset. | `s2_index.py:43-52`; earth-search issue #71 | Medium (evidence gap, disclosed) |

### I3 — Regional packages (`meridian/region/package.py`, `subset.py`, `registry.py`)

**Verdict: one real defect found and reproduced; package/registry security
otherwise confirmed-good.**

- **Defect I3-1 (reproduced):** `subset_cog` leaks an open GDAL dataset —
  `rasterio.shutil.copy(tmp, out, ...)` returns a `DatasetReader` that is
  never closed, so on Windows `tmp.unlink(missing_ok=True)` raises
  `PermissionError` and the whole subset fails. Reproduced locally:
  `tests/test_region_subset.py::SubsetCogTest::test_window_matches_source_pixels_and_metadata`
  FAILED + teardown ERROR (WinError 32) on this Windows host; POSIX unlink of
  an open file succeeds, so Linux CI cannot see it. Every `subset_cog` call
  also leaks a dataset handle until GC on all platforms.
  Evidence: `meridian/region/subset.py:174-177`. Fix: close the returned
  dataset (`with rio_copy(...) as _:` or `.close()`). Severity: **Medium**
  (correctness on Windows; resource leak everywhere). Not fixed here —
  reported for issue filing per #51 instructions.
- Confirmed good: `_validate_arcname` rejects absolute paths, drive letters,
  backslashes and `..` (`package.py:49-59`); `load_manifest` caps manifest
  size pre- and post-decompression (`package.py:317-330`);
  `extract_package_safe` enforces member-count + total-decompression caps,
  resolves and re-checks every target against the destination
  (`package.py:426-480`); `verify_package(deep=True)` re-checks subsetting
  (tiles inside bounds, counts, raster window) (`package.py:333-423`);
  `build_release` deep-verifies before registering and `activate_release`
  re-hashes stored bytes before activation with per-region atomic retire
  (`registry.py:104-107,154-169`); staleness is content-sha based
  (`registry.py:189-228`).
- No quarantine leak path found: package contents come only from
  `status='active'` tile tilesets and `status='published'` raster assets
  (`package.py:152,181`), which are downstream of the governed release/policy
  gates; licence domains/attribution are carried into the manifest
  (`package.py:62-118`).

### I4 — OGC API Features acquisition (`meridian/acquire/ogc_features.py`, GEO-0015)

**Verdict: substantially confirmed-good; one provenance-binding gap.**

- Confirmed good: `require_eligible(card)` runs before any network I/O
  (`ogc_features.py:113`); every page and every `rel="next"` hop goes through
  `downloader.fetch_bytes` → pinned-IP SSRF validation with per-hop redirect
  revalidation (`ogc_features.py:154-161`, `downloader.py:276-307`); relative
  next links are `urljoin`-resolved then re-validated on the next fetch
  (`ogc_features.py:223-228`); per-page (16 MiB), total (128 MiB), feature
  (100k) and page (200) caps plus a `seen_urls` pagination-loop guard
  (`ogc_features.py:140-148,179-183,204-207`); streaming temp-file write —
  bounded memory; manifest records page hashes, counts, and the card's
  licence identity (`ogc_features.py:248-269`). Tests
  `test_ogc_features_acquire.py` cover SSRF next-links, loops, caps, and the
  policy gate (offline suite green in this review).
- **Defect I4-1 (low-medium):** `api_endpoint`, `collection_id` and
  `start_url` are caller-supplied and are **not bound to the dataset card** —
  the manifest stamps the card's `licence_domain`/`licence_spdx`/
  `attribution` on whatever endpoint/collection the operator names
  (`ogc_features.py:115-123,266-268`). Unlike the unit-admission path
  (`admission_url_matches`) or the pipeline `url_override` declared-URL check
  (`stages.py:138-143`), there is no provenance binding between fetched bytes
  and the licence evidence. Operator-only input today, but for a
  rights-sensitive pipeline the endpoint/collection should be required to
  appear in the card's `access` block (or an explicit override flag recorded
  in the manifest).
- Minor: the docstring advertises "cursor/checkpoint resume", but
  `checkpoint_path` is write-only in this module — nothing reads the
  checkpoint back here (`ogc_features.py:13,230-241`). Resume may live in a
  caller; if not, the claim overstates. Low.

### Net assessment

The rights-sensitive machinery is genuinely fail-closed and the evidence
fields are honest (`rule_admitted`, observation vs decision timestamps,
staleness gates) — the #56/#148 fixes are real in code, not just in docs.
One reproducible defect (I3-1, Windows handle leak in `subset_cog`), two
low-severity enforcement asymmetries (I1-1, I1-2), one provenance-binding gap
(I4-1), one latent CRS assumption (I2-1), and the Sentinel-2 offset override
is consistent with a *documented provider defect* but still lacks the
authoritative per-item check (`earthsearch:boa_offset_applied`) — recorded
honestly as inferred, not verified. This review does not certify legal
sufficiency; L1–L12 human/legal review remains required per AGENTS.md §5/§6.
