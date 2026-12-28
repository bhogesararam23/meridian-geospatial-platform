# GEO-0015 Execution Queue

Status: `queued` | `active` | `done` | `blocked`.

| ID | Workstream | Unit | Status | Commit |
|---|---|---|---|---|
| C05-01 | Phase 0 / C04 Gate | Fix `.dockerignore` excluding `scripts/render_browser_config.py` + regression test | done | `774c312` |
| C05-02 | Phase 0 | Create durable `GEO-0015` packet (7 files) & tracking issue [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144) | done | `b74eae2` |
| C05-03 | Workstream E (#56) | Admission evidence correctness: `verification_status`, observation vs decision timestamps, rule version, rationale, staleness, fail-closed tests | done | `69954b4` |
| C05-04 | Workstream A | Regional expansion research across 9 global regions (primary-source verified) + ranked suitability report | done | `f0c56f5` |
| C05-05 | Workstream B | Register verified official datasets (`pdok-bestuurlijke-gebieden`, `usdot-nad`, `pdok-bgt` OGC endpoint) | done | `ac7acb2` |
| C05-06 | Workstream B | Reusable streaming OGC API Features adapter + `_fetch_bytes_pinned` fix + live PDOK NL acquisition | done | `9c7df23` |
| C05-07 | Workstream C + D | Canonical geographic completeness audit + 6-tier ER classification (no auto-merge on uncertain) | done | `14b1d2d` |
| C05-08 | Workstream D (#52) | Independent non-circular evaluation dataset (`fixtures/eval/independent_places_v1.json`) & evaluator | done | `b5d85f3`, `5e38478` |
| C05-09 | Workstream F + N | Verifiable `.mrregion` metadata (lineage, licence, coverage, temporal, compatibility) + `extract_package_safe` (zip-slip/bomb) | done | `f1e0574` |
| C05-10 | Workstream G | Multi-dimensional coverage intelligence (`exists`/`published`/`api_available`/`verified`/`incomplete`/`unavailable`) | done | `b417a06` |
| C05-11 | Workstream L + H | Public `/v1/data/datasets` transparency API enrichment (SPDX, permissions, verification, limitations, no internals) | done | `b417a06` |
| C05-12 | Workstream I + M | Renderer coverage/limitation UI (`describeCoverage`) + TypeScript SDK `DatasetInfo` transparency types | done | `469e801` |
| C05-13 | Workstream J | Freshness snapshot feature-level diff (`diff_geojson_snapshots`) + cadence staleness warnings (`evaluate_staleness`) | done | `69d44ac` |
| C05-14 | Workstream K | Repeatable multi-region benchmark harness (`benchmarks/bench_geo0015.py`) with CPU & peak heap measurements | done | `69d44ac` |
| C05-15 | Phase 7 / N | Adversarial technical & rights review (`REVIEWS.md`), ledger/handoff/status update, and CI verification | active | packet updated 2026-12-27; campaign not closed |
| C05-16 | NL pipeline | Live PDOK+GeoNames NL ingest, release, tiles, search, `.mrregion`, API and browser journey on `meridian_nl_e2e` | done | live evidence 2026-12-27; see `WORKLOG.md` |
| C05-17 | Match | Filter spatial candidates by entity class before geography distance | done | `d071594` |
| C05-18 | Search rank | Ranking 1.2 / 1.3 multi-token distinctive coverage | done | `07d9f1a`, `d0b581b` |
| C05-19 | Maryland Wave 2 | Licence-page re-fetch; keep GNIS/TIGER/NAD candidate | done | `7beaf8d`; no ingest |
| C05-20 | Static quality | Repair ruff/bandit/mypy failures on coverage SQL and tile layer discovery | done | `4955fea` |
| C05-21 | Admin names | Fill blank search admin names from GeoNames code tables | done | `441c655` |
| C05-22 | NL zooms | Rebuild NL tiles through z0–8 after same-release zoom-set collision fix | done | `13c5e81`; live 44 tiles, `.mrregion` v4 |
| C05-23 | BGT / BAG / Maryland ingest | Bounded BGT pand bbox ingested; nationwide BGT, BAG, Maryland still blocked | active | bounded 80 buildings on `meridian_nl_e2e`; BAG/Maryland not ingested |
| C05-24 | Independent NL eval | Merge NL fixture; score live NL index; keep v1/v2 hashes LF-stable | done | `8be1f85`, `dbfbfe4`; live NL recall 1.0 hit@1 0.9692 |
| C05-25 | Search rank | Ranking 1.4 comma admin/locality context | done | `1093f6c`; live Bergen/Noord-Holland and civic Den Haag queries |
| C05-26 | Coverage UI | Rebuild renderer dist; live provenance/snapshot copy | done | superseded by C05-31 live copy: 0 of 3 independently verified |
| C05-27 | OGC CRS84 | Live BRK province acquire with pinned CRS84 URI | done | 12 features; BGT not ingested |
| C05-28 | OGC binding | Bind BGT OGC URLs when the card also declares a bulk download | done | `6652675` |
| C05-29 | Quality | Apply building profile for unnamed footprints | done | `160e5e9` |
| C05-30 | BGT pipeline | Release, z0–8 tiles, search, `.mrregion` v5, live API and browser | done | 80 buildings; search skipped unnamed; journey PASS |
| C05-31 | Coverage | Report unnamed published buildings honestly | done | `8205a4d`; live buildings published 80, search docs 0 |
| C05-32 | Non-Latin eval | Ingest GeoNames `GR.zip` on `meridian_gr_e2e`; score v2 Greek cases | done | live GR recall 1.0 / hit@1 1.0 on 4 positives; not a global accuracy claim |
| C05-33 | Freshness | Read OGC archive manifests and retry HEAD 404 with streamed GET-range | done | `2f8b3e5`, `d8aa400`; NL BGT snapshot check `current` without size headers |
| C05-34 | Han/Arabic eval | Ingest declared GeoNames `JP.zip` / `EG.zip` on separate e2e DBs | done | JP recall 0.7143 / hit@1 0.5714; EG recall 1.0 / hit@1 1.0; neither is global accuracy |
| C05-38 | Cyrillic eval | Ingest declared GeoNames `UA.zip` on `meridian_ua_e2e`; score v2 UA cases | done | live UA recall 1.0 / hit@1 1.0 on 2 positives; not a global accuracy claim |
| C05-39 | Canonical writes | Batch accepted `entity_create` assertion inserts | done | `36ff27f` |
| C05-40 | Arabic eval | Ingest declared GeoNames `SA.zip` on `meridian_sa_e2e`; score v2 SA cases | done | live SA recall 1.0 / hit@1 1.0 on 1 positive; not a global accuracy claim |
| C05-41 | Hangul/Thai/Hebrew cases | Add independent v2 cases from Wikipedia infobox observations | done | `e3da63f` |
| C05-42 | Hangul eval | Ingest declared GeoNames `KR.zip` on `meridian_kr_e2e`; score v2 KR cases | done | live KR recall 1.0 / hit@1 1.0 on 3 positives; snapshot later `changed`; not a global accuracy claim |
| C05-43 | Hebrew eval | Ingest declared GeoNames `IL.zip` on `meridian_il_e2e`; score v2 IL cases | done | live IL recall 1.0 / hit@1 1.0 on 2 positives; not a global accuracy claim |
| C05-44 | Write path | Pipeline apply, batch search checkpoint writes, batch extraction staging | done | `13c6912`, `f8e5774`, `6d7becc` |
| C05-45 | Taipei/Hanoi cases | Add independent v2 cases before acquiring either dump | done | `2420feb` |
| C05-46 | Thai eval | Ingest declared GeoNames `TH.zip` on `meridian_th_e2e`; score v2 TH cases | done | live TH recall 1.0 / hit@1 1.0 on 2 positives; not a global accuracy claim |
| C05-47 | Traditional Han eval | Ingest declared GeoNames `TW.zip` on `meridian_tw_e2e`; score v2 TW cases | done | live TW recall 1.0 / hit@1 1.0 on 3 positives; not a global accuracy claim |
| C05-48 | Vietnamese eval | Ingest declared GeoNames `VN.zip` on `meridian_vn_e2e`; score v2 VN cases | done | live VN recall 1.0 on 2 positives; hit@1 0.5 at ranking 1.4, 1.0 at 1.5; not a global accuracy claim |
| C05-49 | Pipeline defects | Fail verify on a refused verdict; stop a lone tile worker waiting on itself | done | `bd8592c`, `a1eba93` |
| C05-50 | Search rank | Ranking 1.5 populous alias holders above unpopulated homonyms | done | `c95fca5`; ten indexes rescored, no regression |
| C05-51 | Quality | Warning-only `spatial_outlier` rule | done | `c3088ca`; 14 records flagged across eleven dumps |
| C05-52 | Admin names | Rebuild GR and JP search with GeoNames admin tables | done | GR 36348 and JP 98881 docs filled; region packages rebuilt as v2, deep verify ok |
| C05-53 | Map opening view | Open the map where its tile data is; show the matched name | done | `45d4a09`; JP, EG, VN browser journeys |
| C05-54 | Map labels | Stop dense views drawing deleted label textures | done | `c2056dc`; 401-label regression in the visual suite |
| C05-55 | Suggestions | List the city first when its whole name is typed | done | `247104f`; 407 of 414, up from 269; source-derived check |
| C05-56 | Map frame cost | Reuse tile geometry, skip unchanged frames, instance points | done | `6a667f1`, `52ba3fd`, `408f86d`; JP opening view 2225.3 ms per frame to 19.2 ms per pan |
| C05-59 | Browser journeys | Run the map journey for GR, UA, SA, KR, IL, TW, and TH | done | no page errors on `da7ea42` |
| C05-58 | Map start | Start without the optional raster service | done | `da7ea42`; `e2e/mock_journey.mjs` repaired, 11 of 11 |
| C05-57 | Low-zoom density | Decide whether tiles should thin places at low zooms | open | content decision; no change made |
| C05-35 | Quality writes | Batch quality assessment inserts | done | `3841b7e` |
| C05-36 | Acquire bind | Refuse undeclared `--url` overrides before network | done | `9dfd7aa` |
| C05-37 | NL 1.4 tiles | Rebuild NL tiles at BUILD_VERSION 1.4; Playwright journey | done | tileset `...-b1.4-webmerc`; region `nl` v6; journey PASS |
