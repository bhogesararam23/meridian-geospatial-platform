# GEO-0015 Verification Matrix

Statuses combine the 2026-12-21 packet with live NL operator evidence on 2026-12-27 (`meridian_nl_e2e` @ `127.0.0.1:55435`). GEO-0015 is not claimed complete.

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
| Data acquisition | Failure & security paths tested | **PASS** | `tests/test_ogc_features_acquire.py` (6/6: SSRF `next` link, policy gate, loop, byte cap, retries, 3-tuple pinned fetch) |
| **Canonical data** | Acquired data normalized through canonical workflow | **PASS** | Live NL e2e: PDOK BRK + GeoNames NL promoted; entities country=1, first_order_admin=12, boundary=342, place=22986 |
| Canonical data | Provenance preserved | **PASS** | Snapshot SHA-256, page hashes, attribution, and observation timestamps preserved end-to-end |
| Canonical data | Identity resolution evaluated (6 tiers, no uncertain auto-merge) | **PASS** | `meridian/match/engine.py:classify_match_tier`, `tests/test_match_tiers.py` (1/1 covering all 6 tiers) |
| Canonical data | Conflicts & uncertainty represented honestly | **PASS** | `ambiguous_match` homonym guard, `docs/data/CANONICAL_COMPLETENESS_GEO0015.md` |
| Canonical data | No unverified record silently promoted | **PASS** | `rule_admitted` refused on blanket dataset cards & expired/re-eval units (`tests/test_unit_admission.py`, 18 offline passed) |
| **Publication** | New regional release built through real release pipeline | **PASS** | Release `rel-nl-admin-places-20261226T230547Z`; region `nl` v4 package sha256 `07a4e6be80d34e7c6438098efe160a46d813b772bbdc34d5174bec007f734cb9`; deep verify ok. Tiles z0–8, 44 tiles. |
| Publication | Artifacts have verifiable checksums | **PASS** | `verify_package` + `extract_package_safe` (`tests/test_region_package_safety.py`, 4/4) |
| Publication | Source lineage & licence info available | **PASS** | `licence_summary`, `release_keys`, `dataset_inventory` in `.mrregion` + `/v1/data/datasets` transparency (`b417a06`) |
| Publication | Coverage measured (multi-dimensional) | **PASS** | `classify_coverage_dimensions` distinguishing all 6 states (`tests/test_coverage_intelligence.py`, 4/4) |
| **Product integration** | Region/dataset discoverable through API | **PASS** | `/v1/data/datasets` & `/v1/data/coverage` enriched (`b417a06`) |
| Product integration | Renderer displays coverage & limitations honestly | **PASS** | Live browser coverage: provenance incomplete, `0 of 2 published datasets independently verified`; snapshot freshness unknown. `node --test renderer/test/place.test.mjs` 9/9 |
| Product integration | SDK contracts updated | **PASS** | `sdks/typescript/src/index.ts:DatasetInfo` updated (`469e801`); live geocode/coverage fields (`7867858`) |
| Product integration | Live NL API and browser journey | **PASS** | Gateway `:8800` geocode/coverage; browser journey all PASS after z0–8 tiles; map coverage text names `...-z0-8-webmerc`, zoom 0–8, 44 tiles |
| **Quality & ops** | Independent evaluation distinguished from regression fixtures (#52) | **PASS** | v1/v2 unchanged; NL companion `fixtures/eval/independent_places_nl.json`. Live NL-only score: recall 1.0, hit@1 0.9692, negative FP 0.0. Not a global accuracy claim. |
| Quality & ops | Performance & memory measurements recorded | **PASS** | `benchmarks/bench_geo0015.py` executed (`69d44ac`) |
| Quality & ops | Security & data-governance checks pass | **PASS** | SSRF, zip-slip, decompression bomb, policy gate, `registry_check.py`, `check_docs.py` |
| Quality & ops | Independent review completed | **PARTIAL** | Adversarial self-review in `REVIEWS.md`; independent human/legal review (#51, L1–L12) remains owner-gated |
