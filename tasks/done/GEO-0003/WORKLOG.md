# Work log — GEO-0003

## 2026-12-02 — Baseline verified, task started

- `main` @ `4088dd8` = remote; clean tree. GEO-0002 state confirmed (13 providers, 14 datasets, validator, 24 tests, CI green).
- Plan: schema enforcement → seed expansion → acquisition/archive/profiler/CLI → tests/benchmarks → reviews → docs/status.

## 2026-12-02 — Schema enforcement, registry expansion, pipeline implemented

- `06a39f4` — jsonschema 4.23.0 enforced in registry_check (Draft 2020-12 + meta-validation); fixed provider-evidence `notes` drift; pyproject/requirements added; 31 tests.
- `3e865f9` — registry 13→22 providers, 14→23 datasets. New: worldpop-global2 (CC BY 4.0, accepted), gebco-2026-grid (public domain + no-nav restriction, accepted_with_restrictions), whosonfirst-places (CC0, accepted), nasadem (US Gov PD, accepted), bkg-basemap-de (dl-de/by-2.0, accepted), gsi-japan-demtile (PDL 1.0, accepted_with_restrictions), gadm-boundaries (rejected — non-commercial), osm-planet (quarantined — ODbL osm domain), ibge-malhas-territoriais (candidate — licence unconfirmed). Coverage report generator `scripts/coverage_report.py` → `docs/data/REGISTRY_COVERAGE.md`.
- `51b5681` — acquisition engine (`meridian/acquire/`: policy, urlsafety/SSRF, streaming downloader, engine), immutable archive (`meridian/archive/store.py`: content-addressed, atomic, dedup, hash-chained ledger, tamper-evident verify), profiler (`meridian/profiler/`: magic-byte detection), CLI (`python -m meridian`). 95 tests, all offline.
- Benchmarks run: `benchmarks/bench_pipeline.py` → RESULTS.md (64 MiB ingest ~270 MiB/s; profiler ~1–5 ms/file @256 KiB).
- Docs: `docs/architecture/ACQUISITION_ARCHIVE_PROFILING.md`.
- Pending: adversarial reviews ×2, status/handoff/report A–N.

## 2026-12-02 — Adversarial reviews dispositioned, task complete

- `f68b11d` — Review 1 (registry/licensing) BLOCK findings fixed: GSI Japanese text restored + L6 Survey-Act gate; NASADEM → accepted_with_restrictions (ASTER GDEM v2 upstream pending); WOF → accepted_with_restrictions (per-kind OSM lineage); worldpop coverage.type region; registry_check domain rules aligned with acquire policy ({open,sharealike}); CI installs requirements.txt.
- `f699117` — Review 2 (code) BLOCK findings fixed: pinned-IP transport (DNS resolved once, TLS SNI/Host preserved, no proxies, no urllib redirect handler — every hop re-validated); fec0::/10 + IPv4-mapped IPv6 denied; file:// opt-in path; dedup re-hash; ledger file lock + malformed-line tolerant verify; manifest read traversal; temp cleanup; policy licence-evidence checks; engine dataset_id validation + api/portal mechanism gating; profiler shapefile/gpkg/JSON/BOM/UTF-16 fixes; registry_check type-confusion guards + conflicting-override false positive + URI coverage; CLI error exits. +27 regression tests → 122 total, all offline.
- Residual known limitations documented in docs/architecture/ACQUISITION_ARCHIVE_PROFILING.md (ledger O(n) tail read, no resume, no auth, header-level profiling, local FS backend per ADR-0006 proposed).
- Final state: 22 providers / 23 datasets; admission 10 accepted / 7 accepted_with_restrictions / 2 candidate / 2 quarantined / 2 rejected; 17 acquisition-eligible; validator 0 errors; check_docs 0 errors (12 pre-existing marker warnings); 122 tests pass.
