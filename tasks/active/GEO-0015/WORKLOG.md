# GEO-0015 Work Log

## 2026-12-21 — Phases 0–7 Execution Summary

**Baseline:** `main` @ `7e1e02159f135232c966ec9bdfb387630e60c7e0` (all 5 CI workflows green).  
**Tracking issue:** [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144).  
**Local environment:** Python 3.13.5, Node v24.13.1, Windows 11 (18 CPUs). Docker daemon stopped locally → PostGIS/Docker tests marked `NOT RUN` locally and verified via GitHub Actions CI on `main`.

### Live Real-Data Acquisition Evidence (Workstream B)
- **Dataset:** `pdok-bestuurlijke-gebieden` (`provinciegebied`, Netherlands ADM1 provinces, Kadaster/PDOK, **CC BY 4.0**)
- **Endpoint:** `https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1/collections/provinciegebied/items?f=json&limit=50`
- **Observed output:** 1 page, **12 features** (all 12 Dutch provinces: Drenthe, Flevoland, Fryslân, Gelderland, Groningen, Limburg, Noord-Brabant, Noord-Holland, Overijssel, Utrecht, Zeeland, Zuid-Holland), **5,469,895 raw bytes → 5,469,222 archived bytes**, `snapshot_sha256 = 4dbb0c3e37374b2e11cb3184b0c369132f300a34de7a2bdeaa877f8510115ad6`, duration **13.083 s**, `extract_geojson` → 12 extracted / 0 quarantined, `ArchiveStore.verify().ok = true`. (Archived to temp dir; NOT committed to Git.)
- **Latent production bug caught & fixed:** `meridian/acquire/downloader.py:284` unpacked 2 values from `_open_pinned` (returns 3-tuple). Fixed in `9c7df23` with regression test.

### Benchmark Evidence (`python benchmarks/bench_geo0015.py`)
- `extract_1000_geojson`: **36.69 ms**, peak heap **1,475.3 KiB**
- `er_classify_10000_pairs`: **128.25 ms**, peak heap **1.0 KiB**
- `independent_eval_harness`: **0.85 ms**, peak heap **59.2 KiB**
- `mrregion_verify_and_extract_512kib`: **30.52 ms**, peak heap **2,139.9 KiB**

### Commit Ledger

| Date | SHA | Unit | Scope | Validation | Push |
|---|---|---|---|---|---|
| 2026-12-21 | `774c312` | C05-01 | `.dockerignore` allow `scripts/render_browser_config.py` + test | `pytest` 5 passed, 1 skipped (Docker) | pushed & verified |
| 2026-12-21 | `b74eae2` | C05-02 | `tasks/active/GEO-0015/` durable packet (7 files) | `check_docs.py` 0 errors | pushed & verified |
| 2026-12-21 | `69954b4` | C05-03 | Issue #56 admission evidence honesty (`0025` migration, `rule_admitted`, observation timestamps, staleness) | `pytest` 142 passed, 6 skipped (PostGIS); `registry_check.py` 0 errors | pushed & verified |
| 2026-12-21 | `f0c56f5` | C05-04 | 9-region expansion research report + ranked registers (`NL` primary, `US-MD` Wave 2) | `check_docs.py` 0 errors | pushed & verified |
| 2026-12-21 | `ac7acb2` | C05-05 | Register `pdok-bestuurlijke-gebieden`, `usdot-nad`, `usdot-bts`, `pdok-bgt` OGC endpoint | `registry_check.py` 0 errors (23 providers, 26 datasets, 19 eligible); `pytest` 124 passed | pushed & verified |
| 2026-12-21 | `9c7df23` | C05-06 | Streaming OGC API Features adapter + `_fetch_bytes_pinned` 3-tuple fix + live PDOK NL acquisition | `pytest` 6 passed + live PDOK 12 provinces verified | pushed & verified |
| 2026-12-21 | `14b1d2d` | C05-07 | Canonical completeness audit + 6-tier ER classification | `pytest` 1 passed; `check_docs.py` 0 errors | pushed & verified |
| 2026-12-21 | `b5d85f3`, `5e38478` | C05-08 | Issue #52 independent non-circular eval set (`independent_places_v1.json`) + harness | `pytest` 3 passed | pushed & verified |
| 2026-12-21 | `f1e0574` | C05-09 | `.mrregion` lineage/licence/coverage/temporal/compatibility metadata + `extract_package_safe` | `pytest` 4 passed | pushed & verified |
| 2026-12-21 | `b417a06` | C05-10/11 | Multi-dimensional coverage intelligence + `/v1/data/datasets` public transparency | `pytest` 4 passed | pushed & verified |
| 2026-12-21 | `469e801` | C05-12 | Renderer `describeCoverage` dimensions/gaps + TS SDK `DatasetInfo` transparency types | `node --test renderer/test/place.test.mjs` 7 passed | pushed & verified |
| 2026-12-21 | `69d44ac` | C05-13/14 | Freshness snapshot diff + staleness evaluator + `benchmarks/bench_geo0015.py` | `pytest` 2 passed + benchmark measured | pushed & verified |

## 2026-12-27 — Maryland Wave 2 licence-page evidence re-fetch

**Branch:** `task/GEO-0015-md-evidence`  
**Base:** `d071594`  
**Push:** not performed (task instruction).

Re-fetched USGS, Census TIGER, and USDOT NAD licence/copyright pages. Cards remain `candidate` / `under_evaluation` / `unverified`. No Maryland ingest. Snapshots stored only under gitignored `data/local/geo0015-licence-evidence/`.

Validation actually run:

- `python scripts/registry_check.py` → 23 providers, 26 datasets, 12 acquisition-eligible, 0 errors, 0 warnings
- `python -m unittest tests.test_maryland_wave2_geo0015 -v` → 6 tests OK
- `python scripts/check_docs.py` → 0 errors, 15 pre-existing warnings

| Date | SHA | Unit | Scope | Validation | Push |
|---|---|---|---|---|---|
| 2026-12-27 | `0fafa9d` | MD-evidence | Research note + hashed card evidence; admission unchanged | `registry_check.py` 0 errors | not pushed |
| 2026-12-27 | `15b277a` | MD-evidence | Tests refuse Maryland ingest while cards stay ineligible | 6 Maryland tests OK | not pushed |
| 2026-12-27 | `263a4c3` | MD-evidence | `docs/licensing/DATASETS.md` GNIS/TIGER/NAD rows corrected to candidate | `check_docs.py` 0 errors | not pushed |
