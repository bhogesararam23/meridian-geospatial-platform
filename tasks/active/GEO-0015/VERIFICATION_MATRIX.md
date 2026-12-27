# GEO-0015 Verification Matrix

Statuses combine the 2026-12-21 packet with live NL, GR, JP, and EG operator evidence on 2026-12-27 on `127.0.0.1:55435`. GEO-0015 is not claimed complete.

| Area | Criterion | Status | Evidence / Command |
|---|---|---|---|
| **Regional expansion** | Reproducible regional selection report exists | **PASS** | `docs/research/REGIONAL_EXPANSION_GEO0015.md` (`f0c56f5`) |
| Regional expansion | Additional region selected with documented evidence | **PASS** | Netherlands (`NL`, Kadaster PDOK, 33/35) primary; Maryland (`US-MD`, 30/35) Wave 2 |
| Regional expansion | Source & licensing requirements verified | **PASS** | Live `rel=license` fetched via TinyFish (`CC-BY-4.0` BRK, `CC0-1.0` BGT; USDOT NAD PD + notice); `scripts/registry_check.py` 0 errors |
| Regional expansion | Ineligible regions explicitly rejected/deferred | **PASS** | `GB`, `AU` (L5), `SG`, `JP` (L6), `BR` (L7), `ZA`/HDX (L9), `IN`, MENA/CA documented in report |
| **Data acquisition** | Meaningful new eligible dataset acquired through real pipeline | **PASS** | Live PDOK `provinciegebied` (12 NL provinces, 5.47 MB) via `acquire_ogc_collection` (`9c7df23`) |
| Data acquisition | Source snapshot & metadata preserved | **PASS** | Immutable `ArchiveStore` blob `4dbb0c3e...`, `store.verify().ok == True`, page hashes + manifest |
| Data acquisition | Acquisition is reproducible | **PASS** | Deterministic GeoJSON output + `extract_geojson` (12/12 extracted, 0 quarantined) |
| Data acquisition | Licence & attribution represented correctly | **PASS** | `pdok-bestuurlijke-gebieden.json`, `usdot-nad.json`, `#56` `rule_admitted` + observation timestamps (`69954b4`) |
| Data acquisition | Failure & security paths tested | **PASS** | `tests/test_ogc_features_acquire.py` (SSRF `next` link, policy gate, loop, byte cap, retries, 3-tuple pinned fetch). `tests/test_pipeline.py` refuses an undeclared `--url` override before network (`9dfd7aa`). |
| **Canonical data** | Acquired data normalized through canonical workflow | **PASS** | Live NL e2e: PDOK BRK + GeoNames NL + bounded BGT pand; entities country=1, first_order_admin=12, boundary=342, place=22986, building=80. Live GR e2e: GeoNames GR.zip, 37074 places. Live JP e2e: GeoNames JP.zip, 103771 places. Live EG e2e: GeoNames EG.zip, 35031 places. |
| Canonical data | Provenance preserved | **PASS** | Snapshot SHA-256, page hashes, attribution, and observation timestamps preserved end-to-end |
| Canonical data | Identity resolution evaluated (6 tiers, no uncertain auto-merge) | **PASS** | `meridian/match/engine.py:classify_match_tier`, `tests/test_match_tiers.py` (1/1 covering all 6 tiers) |
| Canonical data | Conflicts & uncertainty represented honestly | **PASS** | `ambiguous_match` homonym guard, `docs/data/CANONICAL_COMPLETENESS_GEO0015.md` |
| Canonical data | No unverified record silently promoted | **PASS** | `rule_admitted` refused on blanket dataset cards & expired/re-eval units (`tests/test_unit_admission.py`, 18 offline passed) |
| **Publication** | New regional release built through real release pipeline | **PASS** | NL release `rel-nl-admin-places-bgt-20261227T000553Z`; region `nl` v6 package sha256 `37e02103e7de8702c0d21f7bc25a9c9c7e984089d68b7787c98405c277b65912`; tileset `rel-nl-admin-places-bgt-20261227T000553Z-b1.4-webmerc`, 44 tiles z0–8. GR release `rel-gr-geonames-20261227T020131Z`; region `gr` v1. JP release `rel-jp-geonames-20261227T172436Z`; region `jp` v1 package sha256 `ec5eaf1053b68452a994734fa40f2bd7a672a25a83c7613fdb10bf12bed8970a`; tiles 223 z0–8. EG release `rel-eg-geonames-20261227T213814Z`; region `eg` v1 package sha256 `0f0c284b59fee5f20dbaaffa2f5d50a59a8ad30b47373b8cc1047797d73b19d1`; tiles 131 z0–8. |
| Publication | Artifacts have verifiable checksums | **PASS** | `verify_package` + `extract_package_safe` (`tests/test_region_package_safety.py`, 4/4) |
| Publication | Source lineage & licence info available | **PASS** | `licence_summary`, `release_keys`, `dataset_inventory` in `.mrregion` + `/v1/data/datasets` transparency (`b417a06`) |
| Publication | Coverage measured (multi-dimensional) | **PASS** | `classify_coverage_dimensions` distinguishing all 6 states; live buildings `published` 80 / search 0 (`tests/test_coverage_intelligence.py`) |
| **Product integration** | Region/dataset discoverable through API | **PASS** | `/v1/data/datasets` & `/v1/data/coverage` enriched (`b417a06`) |
| Product integration | Renderer displays coverage & limitations honestly | **PASS** | Live browser coverage: provenance incomplete, `0 of 3 published datasets independently verified`; buildings published 80 but unnamed. `node --test renderer/test/place.test.mjs` 10/10 |
| Product integration | SDK contracts updated | **PASS** | Coverage dimension `buildings` (`8205a4d`); live `matched_name` object typed on Python and TypeScript SDKs (`1bacf6e`) |
| Product integration | Live NL API and browser journey | **PASS** | Gateway `:8800` geocode/coverage re-probed 2026-12-27; Playwright journey all PASS against tileset `rel-nl-admin-places-bgt-20261227T000553Z-b1.4-webmerc`, zoom 0–8, 44 tiles. JP/GR/EG gateway and browser journeys were not run. EG HTTP search `:8795` resolved `القاهرة` and `الإسكندرية`. |
| **Quality & ops** | Independent evaluation distinguished from regression fixtures (#52) | **PASS** | v1/v2 unchanged; NL companion `fixtures/eval/independent_places_nl.json`. Live NL-only score: recall 1.0, hit@1 0.9692, negative FP 0.0. Live GR-filtered v2: 4 positives, recall 1.0, hit@1 1.0. Live JP-filtered v2: 7 positives, recall 0.7143, hit@1 0.5714; unmatched `jp-tokyo-katakana` and `addr-osaka-city-hall`; `jp-tokyo-hiragana` rank 3. Live EG-filtered v2: 2 positives, recall 1.0, hit@1 1.0, negative FP 0.0. None of these scores is global accuracy. |
| Quality & ops | Snapshot freshness probes archived sources | **PASS** | OGC manifests readable (`2f8b3e5`); HEAD 404 falls back to streamed GET-range (`d8aa400`). NL admin code tables `current`; BGT items URL `current` without size headers; NL.zip/BRK not probed because those manifests were absent from the current archive folder. |
| Quality & ops | Performance & memory measurements recorded | **PASS** | `benchmarks/bench_geo0015.py` executed (`69d44ac`) |
| Quality & ops | Security & data-governance checks pass | **PASS** | SSRF, zip-slip, decompression bomb, policy gate, `registry_check.py`, `check_docs.py` |
| Quality & ops | Independent review completed | **PARTIAL** | Adversarial self-review in `REVIEWS.md`; independent human/legal review (#51, L1–L12) remains owner-gated |
