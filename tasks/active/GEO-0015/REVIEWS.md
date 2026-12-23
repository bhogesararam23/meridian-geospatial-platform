# GEO-0015 Adversarial Technical & Rights Review

**Date:** 2026-12-21  
**Reviewer status:** Adversarial self-review by Campaign 05 engineering agent. **Independent human / specialist legal review remains required for material publication & licensing boundaries (L1–L12, `AGENTS.md` §6, [#51](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/51)).**

## 1. Rights & Provenance Audit

| Item | Finding | Disposition |
|---|---|---|
| `pdok-bestuurlijke-gebieden` (`NL`) | Live `rel=license` link inspected 2026-12-21 confirms **CC BY 4.0** (not CC0 as some third-party OpenAPI mirrors suggest). | Admitted as `accepted_with_restrictions` with mandatory Kadaster/PDOK attribution restriction; EU sui generis database right explicitly considered (`sui_generis_considered`). |
| `pdok-bgt` (`NL`) | Live `rel=license` link inspected 2026-12-21 confirms **CC0 1.0**. | `api_endpoint` added; remains `accepted` (`open` domain). |
| `usdot-nad` (`US`) | Public domain (17 U.S.C. § 105), but publisher states *"not intended for use as a mailing list and is subject to individual state statutes"*, and nationwide participation is partial. | Admitted as `accepted_with_restrictions` with explicit restrictions and partial-coverage warning. |
| `#56` Unit admission evidence | Prior `admitted_unit_card()` labeled rule-based matches `"verified"` and stamped `time.gmtime()` at card-use time. | Fixed in `69954b4` (`0025_unit_admissions_evidence.sql`): `rule_admitted` status, `rule_version`, `observed_at` vs `decided_at`, `expires_at` staleness refusal, and policy gate refusing blanket `rule_admitted` cards. |
| OSM isolation (ADR-0008) | Verified no OSM data introduced into `domain:open`; `OgcFeaturesAcquireTest.test_policy_gate_blocks_quarantined_and_osm_before_network` asserts fail-closed refusal before any network call. | Pass. |

## 2. Technical & Security Audit

| Area | Finding | Status |
|---|---|---|
| `downloader._fetch_bytes_pinned` | Live PDOK acquisition caught a latent `ValueError: too many values to unpack` (`_open_pinned` returns 3-tuple). | Fixed in `9c7df23` with regression test. |
| OGC API Features pagination SSRF | Malicious `rel="next"` links pointing to private/loopback IPs or infinite pagination loops. | Blocked via `downloader.fetch_bytes` (`UrlSafetyError`) and `seen_urls` loop guard (`OgcAcquisitionError`); tested in `tests/test_ogc_features_acquire.py`. |
| `.mrregion` archive security | `verify_package` did not reject path-traversal member names or oversized `manifest.json`; no safe extraction helper existed. | Fixed in `f1e0574` (`extract_package_safe` with zip-slip & streaming decompression-bomb defenses; tested in `tests/test_region_package_safety.py`). |
| Circular search metrics (#52) | Legacy M5/M9 golden sets were source-derived from GeoNames. | Addressed in `b5d85f3`/`5e38478`: independent hand-authored 24-query multi-region set (`fixtures/eval/independent_places_v1.json`) + `independent_eval.py` that refuses `dataset_kind != "independent"`. |
| Local Docker / PostGIS | Local Docker daemon was stopped during this session; PostGIS-backed tests (`AdmissionGateTest` etc.) were skipped locally and delegated to GitHub Actions `canonical-quality` / `provider-quality` on `main`. | Verified via GitHub Actions CI run on `main` (see `VERIFICATION_MATRIX.md`). |

## 3. Unresolved Items & Next Actions

> **Independent review (2026-12-23, #51):** an independent agent session
> reviewed `meridian/acquire/ogc_features.py` together with the M9
> rights-sensitive paths; findings I4-1 (endpoint/collection not bound to
> the dataset card) and the overall verdicts are recorded in
> `tasks/active/GEO-0011/REVIEWS.md` §"Independent review — issue #51".

1. **Full PostGIS multi-region release build on a live operator stack (NL + DE):** Local Docker was unavailable; run `acquire_ogc_collection` → canonical ingest → `build_release` → `build_region` against a throwaway PostGIS instance or CI integration stack.
2. **Independent human review (#51) & legal register L1–L12 (#47):** Requires owner/counsel; not automatable.
3. **Non-Latin script independent evaluation v2:** Expand `fixtures/eval/independent_places_v1.json` beyond Latin scripts in a follow-on pass.
