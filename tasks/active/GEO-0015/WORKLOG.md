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

## 2026-12-27 — NL live pipeline, ranking, static quality, admin names

**Branch:** `main`  
**Operator DB:** `meridian_nl_e2e` on `127.0.0.1:55435`. Pilot `meridian` on `55432` was not touched. Pytest used `meridian_test` only.

### Live Netherlands publication

PDOK BRK admin ingest plus GeoNames `NL.zip` (CC BY 4.0) produced:

- entities: country 1, first_order_admin 12, boundary 342, place 22986 (total 23341)
- release `rel-nl-admin-places-20261226T230547Z`, manifest sha256 `cac288f8cbc522721c7a0df4002d7a0a6aea734e9bca96208032aabd48b27ab3`
- tileset `rel-nl-admin-places-20261226T230547Z-webmerc`, z0–6, 19 tiles, pmtiles sha256 `c8b43249bc3b38db7819a65912e1ad0da8e1a8d05a467bae5b6fedbf223ee9b1`
- live TileJSON layers `boundary`, `country`, `first_order_admin`, `place`
- search generation after admin-name rebuild: `01a2b4ab-63a0-7855-96b4-9a05a67b9e30`, 23341 docs, scope `nl`, ranking_version `1.3`
- region `nl` release version 3, package sha256 `f05e01aa60b8256ad23f690caf97b5de134b95d96052133b1ba8f7ac618e71d0`, 7217998 bytes, deep verify ok, schema 2.0 subset true

Live `/v1/geocode/forward`: `The Hague` hit@1 place; `Den Haag` hit@1 `The Hague`; `'s-Gravenhage` hit@1 BRK boundary. Independent eval v1 on this NL-only index: NL 11/11 matched, 10/11 hit@1 (`nl-fryslan-ascii-fold` rank 2); overall hit@1 0.5 because DE/MD are absent; negative FP 0.0. Eval v2 has no NL cases, so live recall 0.0 is an expected miss, not a global accuracy claim.

Browser journey `data/local/geo0015-nl/nl_browser_journey.mjs` (gitignored local evidence): all checks PASS. Coverage text: search active for 23,341 indexed places (nl); addresses unavailable.

GeoNames `NL.zip` includes 23 places outside European bbox (3.31, 50.75, 7.23, 53.56), including Zeelandia and North Sea features. Those coordinates are source records, not invented.

### GeoNames admin display names (`441c655`)

Acquired through the GeoNames card:

- `admin1CodesASCII.txt` sha256 `f8f097f17c62ce2d751a235be3cae5ca5d099c5794d8eab3afb0385f08f05813`, 149456 bytes, 3803 rows, 12 NL codes
- `admin2Codes.txt` sha256 `0540a6919d03dab1578f5ae0678a6187667076eb7d9d1044b8ca45e074db1810`, 2373498 bytes, 47804 rows, 342 NL codes

Search rebuild filled blank names only. Places: admin1 named 22782 / blank 204; admin2 named 17289. The 204 blanks are admin1 code `00` (197) or null (7). GeoNames readme: `'00'` means no specific adm1. PDOK names were not overwritten (`Amsterdam` boundary remains `Noord-Holland`; GeoNames place shows `North Holland`).

Validation actually run:

- `python -m unittest tests.test_geonames_admin tests.test_search_documents_admin -q` → 9 OK
- `python -m pytest tests/test_search_db.py tests/test_search_documents_admin.py tests/test_geonames_admin.py -q` on `meridian_test` → 25 passed
- `python scripts/registry_check.py` → 23 providers, 26 datasets, 12 eligible, 0 errors

### Static quality (`4955fea`)

CI `python-static-quality` failed on `d0b581b` (run 52023605203): ruff S608/S110/S112, bandit B608-class SQL interpolation, mypy baseline +8. Coverage SQL now binds class lists with `ANY(%s)`. Local CI-pinned checks: ruff clean; mypy 1.19.1 baseline new 0 / unresolved 164; `tests.test_coverage_intelligence` 11 OK.

### Ranking and matcher

- `d071594`: match spatial candidates filtered by entity class before geography distance
- `07d9f1a` / `a7b39f4`: ranking 1.2 short-token overlap guard
- `d0b581b`: ranking 1.3 drops partial distinctive-token hits (`Atlantis Prime`)

Maryland GNIS/TIGER/NAD remain `candidate` / `unverified`. No Maryland ingest. BGT/BAG not ingested. Owner legal L1–L12 remain gated.

| Date | SHA | Unit | Scope | Validation | Push |
|---|---|---|---|---|---|
| 2026-12-27 | `d071594` | match class filter | Spatial candidates respect entity_class before distance | match DB regression | pushed, remote SHA verified |
| 2026-12-27 | `07d9f1a` | ranking 1.2 | Short-token overlap guard | rank/retrieve tests | pushed, remote SHA verified |
| 2026-12-27 | `d0b581b` | ranking 1.3 | Drop partial distinctive-token hits | rank tests; live negative FP 0.0 | pushed, remote SHA verified |
| 2026-12-27 | `4955fea` | static quality | Coverage SQL bind + tile decode logging + mypy narrowing | ruff; mypy baseline new 0 | pushed, remote SHA verified |
| 2026-12-27 | `441c655` | admin names | Fill blank search admin names from GeoNames code tables | 9 unit + 25 pytest on `meridian_test`; live Amsterdam admin1 `North Holland` | pushed, remote SHA verified |
| 2026-12-27 | `13c5e81` | tile rebuild | Same-release zoom-set rebuild no longer collides on partition idempotency or tileset_key | `tests/test_tile_jobs_db.py` 22 passed with assemble tests; CI static+canonical green | pushed, remote SHA verified |
| 2026-12-27 | `8be1f85` / `f251491` / `1e7de27` | integrate workstreams | NL eval fixture, CRS84 acquire pin, coverage SDK/renderer | worktree tests; `1e7de27` canonical-quality failed on CRLF hashes | pushed, remote SHA verified |
| 2026-12-27 | `dbfbfe4` | eval hashes | Hash independent fixtures independently of CRLF | local unittest NL eval OK | pushed, remote SHA verified |
| 2026-12-27 | `1093f6c` | ranking 1.4 | Comma qualifiers as admin/locality context | rank/context unit tests; search DB 17 passed; live NL eval recall 1.0 | pushed, remote SHA verified |

## 2026-12-27 — NL tiles rebuilt through zoom 8

Same-release z0–8 rebuild on `meridian_nl_e2e` first failed because partition idempotency keys omitted the parent `build_key`, then because registration refused a different archive under `{release}-webmerc`. Fix `13c5e81` includes `build_key` in the partition key and publishes a distinct `{release}-z{min}-{max}` base key when the default tileset already exists with another zoom range.

Measured rebuild:

- workflow `6d23949a-8ed7-40c4-af80-aa13c554dbf8` completed in 161.863 s
- active tileset `rel-nl-admin-places-20261226T230547Z-z0-8-webmerc`, 44 tiles, z0–8, pmtiles sha256 `cc17f06fdbe5c15da3b83b26da6a4f2597a1b7ed1c9dac9f0ab7d6327015689b`
- prior z0–6 tileset retired, sha256 unchanged `c8b43249bc3b38db7819a65912e1ad0da8e1a8d05a467bae5b6fedbf223ee9b1`
- region `nl` v4 release `17385d2a-0057-4ba3-895b-43bd7b8fc4c6`, package sha256 `07a4e6be80d34e7c6438098efe160a46d813b772bbdc34d5174bec007f734cb9`, 9470920 bytes, deep verify ok, schema 2.0 subset
- live TileJSON maxzoom 8; layers `boundary`, `country`, `first_order_admin`, `place`
- live geocode Amsterdam still returns place `North Holland` and boundary `Noord-Holland`
- browser journey all PASS; coverage text names the z0–8 tileset and 44 tiles; map zoom recorded 8
- coverage bbox in the renderer includes GeoNames NL features outside the European mainland; those coordinates remain source records

`tests/test_tile_jobs_db.py` + `tests/test_tile_assemble.py` on `meridian_test`: 22 passed. `13c5e81` CI: python-static-quality, canonical-quality, documentation-quality succeeded.

Maryland iMAP county layers were re-opened. Socrata `gp5q-bbdc` records `license.name=Public Domain` and additional terms requiring metadata preservation and Maryland attribution; content dates are 2016. Current political county view `y8c4-8fr3` JSON has no licence field. Rights stay quarantined. No Maryland ingest.

## 2026-12-27 — Independent NL eval, ranking 1.4, CRS84 acquire

Integrated previously reviewed workstream commits onto `main`: `8be1f85` independent NL fixture, `f251491` OGC CRS84 pin and BGT/BAG rights gate, `1e7de27` coverage SDK/renderer contracts. Remote SHA after that push: `1e7de273b9dc5a936acee98676497e21b5f59e27`.

`1e7de27` `canonical-quality` failed because `tests/test_independent_eval_nl.py` froze Windows CRLF hashes of the unchanged v1/v2 fixtures. CI hashed LF bytes. Fix `dbfbfe4` hashes newline-normalized content against the LF digests.

Live NL geocode misses on the independent fixture were reproduced: comma queries such as `Bergen, Noord-Holland` returned no hits because retrieval and ranking treated the province as name tokens. Ranking 1.4 (`1093f6c`) retrieves the place text, resolves the qualifier against indexed admin and locality names, and drops hits with no name evidence. Cross-source province codes `07` and `27` are not assumed equal; shared municipality `admin2_code` values already on the documents keep both. `Den Haag` resolves through the indexed locality alias to municipality `0518`.

Measured after restarting search on `meridian_nl_e2e`:

- `python -m unittest tests.test_search_context tests.test_search_rank tests.test_search_retrieve tests.test_independent_eval tests.test_independent_eval_nl` →  OK
- `python -m pytest tests/test_search_db.py tests/test_search_server.py` on `meridian_test` → 31 passed
- live `Bergen, Noord-Holland` → Bergen, North Holland
- live `Vredespaleis, Den Haag` → Vredespaleis, Gemeente Den Haag
- independent NL fixture, 65 positives / 9 negatives: precision 1.0, recall 1.0, MRR 0.9846, hit@1 0.9692, hit@5 1.0, negative FP 0.0. Rank 2 remains for `Den Bosch` (homonym in Gelderland) and `Friesland` (hamlet in Gelderland ranks above Provincie Friesland). PDOK `Fryslân` still has no `Friesland` alias; none was invented.
- v1 NL 11/11 hit@1; DE/MD absent; v2 recall 0.0 because the set has no NL cases. These are not global accuracy claims.
- live CRS84 acquire of PDOK `provinciegebied` with `limit=1`: requested CRS `http://www.opengis.net/def/crs/OGC/1.3/CRS84`, 12 features, 12 pages. Throwaway archive; not ingested as BGT.
- browser journey all PASS after rebuilding `renderer/dist`. Coverage text: provenance `incomplete`, `0 of 2 published datasets independently verified`; snapshot freshness `unknown`.

The live search generation still records ranking_version `1.3` because ranking is applied at query time and the generation was not rebuilt. BGT/BAG/Maryland ingest remain blocked.

## 2026-12-27 — Bounded BGT pand ingest and unnamed-building coverage

OGC binding now allows a bulk zip outside `api_endpoint` without hiding the declared OGC endpoint (`6652675`). Enumerated collection URLs under `api_endpoint` stay fail-closed. `python -m unittest tests.test_ogc_features_acquire tests.test_pdok_mapping` → 20 OK.

Live PDOK BGT `pand` acquire for bbox `4.710,52.668–4.712,52.670` pinned CRS84, returned 80 features on 1 page, snapshot sha256 `d38866f5d144779cd2a605c221219d1f93b4df752a9f92c21f7478f8c581e886`, 117993 bytes. A Bergen-scale envelope exceeded pagination caps and was not ingested. Nationwide BGT was not ingested.

Governed ingest workflow `d944d2ff-1125-4b22-a39d-da447986de03` on `meridian_nl_e2e` completed acquire→extract→map→match→quality→propose→verify→decide. 80 building entities were accepted. All 80 lack a `name` assertion. Quality `schema_completeness` warned 80 times under the default name-required profile. `160e5e9` applies a building profile (`required_attrs=[]`, `geom_required=True`) when the caller leaves `quality_profile=default`. `python -m unittest tests.test_quality_profiles` → 6 OK. The already-promoted run was not re-assessed.

Release `rel-nl-admin-places-bgt-20261227T000553Z` activated. Active tileset `rel-nl-admin-places-bgt-20261227T000553Z-webmerc`, 44 tiles, z0–8, pmtiles sha256 `07047272843706717f780095e02ac72df775e0f92dd230515b6bc0b807f2780f`. Live TileJSON layers: `boundary`, `building`, `country`, `first_order_admin`, `place`. Search generation `01a2b4d7-926d-766a-a9f1-fbe7cb762ebd` has 23341 docs, ranking_version `1.4`, `skipped_no_name_or_geom=80`. Region `nl` v5 package sha256 `9bd1a6d20e34075358dd3d005d5e3887574ef63608aa06bc74c5928599f3da2d`, deep verify ok. Canonical entities: country 1, first_order_admin 12, boundary 342, place 22986, building 80.

`8205a4d` adds a measured `buildings` coverage dimension. Live `/v1/data/coverage`: buildings `published`, entity_count 80, search_doc_count 0; provenance incomplete, 0 of 3 published datasets independently verified. Browser journey all PASS after rebuilding `renderer/dist`. Independent NL eval unchanged: recall 1.0, hit@1 0.9692. Rank 2 remains for `Den Bosch` (Gelderland hamlet primary name) and `Friesland` (Gelderland hamlet ranks above GeoNames `Provincie Friesland`). PDOK `Fryslân` still has no `Friesland` alias. v2 recall stays 0.0 on the NL-only index. BAG remains unregistered/quarantined. Maryland remains unadmitted.

## 2026-12-27 — Greek non-Latin eval, matched_name contract, snapshot freshness

Independent v2 cannot be scored honestly for Greek on an NL-only index. `4ee85f7` adds `evaluate_search(..., regions=...)` so absent countries are not treated as ranking misses. `python -m unittest tests.test_independent_eval_v2 tests.test_independent_eval tests.test_independent_eval_nl` → 20 OK.

GeoNames `GR.zip` was ingested on separate `meridian_gr_e2e` (not the NL e2e DB, not the 55432 pilot). Snapshot sha256 `bcd0d9b5a0e566a2612c92795fb95f137c07679bb4d10d978c529b3e3cad168a`, 1740628 bytes. Workflow `a23e9b9b-e87a-4d88-a947-670ed993bb9c` accepted 37074 places. Release `rel-gr-geonames-20261227T020131Z`, search generation `01a2b53c-6199-7194-a5cd-3ec466a91941` (37074 docs, scope `gr`), tileset 72 tiles z0–8, region `gr` v1 package sha256 `8e2b6c5935728aa7c783eec5f117f531a92849839e267b57852234d1f85ab483`, deep verify ok.

Live region-filtered v2: 4 positives / 8 negatives, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0784 on the GR-only index is not a global accuracy claim. Throwaway HTTP search on `127.0.0.1:8793` returned `Αθήνα` → Athens with `matched_name.name=Αθήνα` and script `grek`. `1bacf6e` types that object on the Python and TypeScript SDKs. `python -m unittest tests.test_python_sdk.SearchAndCoverageContract` OK; `node --test sdks/typescript/test/client.test.mjs` 37 pass. `1bacf6e` CI: documentation-quality, python-static-quality, registry-quality, provider-quality, canonical-quality, ci-gate succeeded.

OGC BGT manifests were invisible to `archived_snapshots` because they store `source_url` and `blob.sha256`. `2f8b3e5` normalizes that shape. PDOK items URLs then answered HEAD 404 and GET 200; `d8aa400` retries HEAD 404 with a streamed GET-range and does not read the body. Offline tests: `python -m unittest tests.test_freshness_ssrf tests.test_freshness_snapshots.ArchivedSnapshotsTest tests.test_freshness_snapshots.ClassifyTest` → 15 OK.

Measured NL snapshot checks after those fixes: admin1CodesASCII.txt and admin2Codes.txt `current` with matching sizes; bounded BGT items URL `current` with snapshot size 118870 and no upstream `Content-Length` / `Last-Modified`. `NL.zip` and BRK manifests were not in the current NL archive folder and were not probed. GR.zip snapshot check `current`, size 1740628. JP.zip / EG.zip remain uningested.

## 2026-12-27 — JP gazetteer eval, NL 1.4 tiles, quality batching, acquire URL bind

GeoNames `JP.zip` was ingested on `meridian_jp_e2e`. Snapshot sha256 `62b2734ba9b527ba2c075bcff1e98a28f8d61b764fadbbfed83aa560fba3f157`, 4960248 bytes. Workflow `fa658227-85cf-46de-8046-4076ccc1e679` accepted 103771 places. Release `rel-jp-geonames-20261227T172436Z`, search generation `01a2b88a-17b2-7969-a679-f3785528abbb` (103771 docs, `admin_names_filled=0`), tileset 223 tiles z0–8, region `jp` v1 package sha256 `ec5eaf1053b68452a994734fa40f2bd7a672a25a83c7613fdb10bf12bed8970a`, deep verify ok.

Live JP-filtered v2: 7 positives / 7 negatives, recall 0.7143, hit@1 0.5714, negative FP 0.0. Unmatched `jp-tokyo-katakana` and `addr-osaka-city-hall`. `jp-tokyo-hiragana` rank 3. HTTP `:8794` re-probed the same Han/Latin hits. This is not global accuracy.

NL tiles were rebuilt at BUILD_VERSION 1.4 under `rel-nl-admin-places-bgt-20261227T000553Z-b1.4-webmerc` after same-release key collision (`e7d7531`). Region `nl` v6 package sha256 `37e02103e7de8702c0d21f7bc25a9c9c7e984089d68b7787c98405c277b65912`. `282b8a3` caps renderer tile loads at 4 and search abort at 20s. Playwright journey re-run this continuation: all checks PASS. Gateway Amsterdam geocode 200.

`3841b7e` batches quality assessment inserts at 500. `python -m pytest tests/test_quality_batch.py tests/test_pipeline_e2e.py` on `meridian_test` → 3 passed. `9dfd7aa` refuses undeclared acquire `--url` overrides. `python -m unittest tests.test_pipeline.EngineTest` → 9 OK. `9dfd7aa` CI including `canonical-quality` succeeded.

`alternateNamesV2.zip` acquired sha256 `7b41ecd967a0d46a5edd69c6e45e8c90e75f2fdd1f71b44b06ae035f67a78daf`, 205243476 bytes, acquired `2026-12-27T20:42:43Z`. Scan found zero `とうきょう` and zero `トウキョウ` rows. Tokyo city `1850147` Japanese names are `東京` and `東京都`. The dump was not merged. The fixture was not weakened.

EG.zip ingest workflow `3189ab87-3b27-446e-8937-e17d255bbfaf` completed on `meridian_eg_e2e`. Snapshot sha256 `b1948192b00757bbd6adb5077390218c47a60142087d48fb1aeda084185616f6`, 1859303 bytes. 35031 places accepted. Release `rel-eg-geonames-20261227T213814Z`, search generation `01a2b971-0b8c-7e24-8125-d1f4784e2399` (35031 docs, `admin_names_filled=34603`), tileset 131 tiles z0–8, region `eg` v1 package sha256 `0f0c284b59fee5f20dbaaffa2f5d50a59a8ad30b47373b8cc1047797d73b19d1`, deep verify ok. Live EG-filtered v2: 2 positives / 7 negatives, recall 1.0, hit@1 1.0. HTTP `:8795` resolved `القاهرة` and `الإسكندرية`. EG.zip snapshot check `current`. Maryland remains unadmitted.

## 2026-12-28 — UA Cyrillic eval and entity_create assertion batching

`36ff27f` batches accepted `entity_create` attribute assertions and `accepted_via` provenance links. `python -m unittest tests.test_assertion_batch.AssertionBatchOfflineTest` → 2 OK. `python -m pytest tests/test_assertion_batch.py tests/test_proposals_db.py tests/test_canonical_db.py` on `meridian_test` → 35 passed. `36ff27f` CI including `canonical-quality` succeeded.

GeoNames `UA.zip` was ingested on `meridian_ua_e2e`. Snapshot sha256 `0086d3508a9b895107c68c2f39ed22de21aa709ee9962e73170fd021e0ee2552`, 2397786 bytes, acquired `2026-12-27T21:55:24Z`. Workflow `62e041fc-dabc-4192-b0ae-a15f682e1bdc` accepted 45759 places. The ingest process started before `36ff27f`, so that run still wrote assertions one at a time. Release `rel-ua-geonames-20261227T235553Z`, search generation `01a2b9ee-f0c6-7bca-97c8-746f513ed784` (45759 docs, `admin_names_filled=45120`), tileset 152 tiles z0–8, region `ua` v1 package sha256 `e739ad17593026a9894f2793568db97b654ef75b549ff7749558d262386232f8`, deep verify ok. Live UA-filtered v2: 2 positives / 7 negatives, recall 1.0, hit@1 1.0. HTTP `:8796` resolved `Київ`, `Kyiv`, and `Kiev` to Kyiv. UA.zip snapshot check `current`. This is not global accuracy. UA gateway and browser journey were not run.

## 2026-12-28 — SA Arabic eval

`0ce35b8` recorded UA evidence. CI including `ci-gate` succeeded.

GeoNames `SA.zip` was ingested on `meridian_sa_e2e`. Snapshot sha256 `39c5f55ef3191aa02a03ee36c8edc5fe59c67490cd8ef467513151b439138293`, 1233147 bytes, acquired `2026-12-28T00:08:02Z`. Workflow `9f5da09f-261a-4dab-8852-0e14d73dc421` accepted 27732 places. Release `rel-sa-geonames-20261228T003601Z`, search generation `01a2ba13-a6f9-7192-a5ce-ce621610bfd2` (27732 docs, `admin_names_filled=23670`), tileset 216 tiles z0–8, region `sa` v1 package sha256 `49bd1dd57ac6de181f4b282b0ff0edc54b8aca84cf11e73646620c335d899fa0`, deep verify ok. Live SA-filtered v2: 1 positive / 7 negatives, recall 1.0, hit@1 1.0. HTTP `:8797` resolved `الرياض`, `Riyadh`, and `Riyad` to Riyadh. SA.zip snapshot check `current`. This is not global accuracy. SA gateway and browser journey were not run. Independent v2 still has no Hangul, Thai, or Hebrew cases. `KR.zip`, `TH.zip`, and `IL.zip` remain declared and uningested.

## 2026-12-28 — Hangul eval cases and KR ingest

`e3da63f` added independent Hangul, Thai, and Hebrew v2 cases from 2026-12-28 Wikipedia infobox observations. `python -m unittest tests.test_independent_eval_v2 tests.test_independent_eval_nl.IndependentEvalNlTest.test_v2_fixture_unchanged` → 10 OK. `e3da63f` CI including `ci-gate` succeeded.

GeoNames `KR.zip` was ingested on `meridian_kr_e2e`. Snapshot sha256 `03dcbeb04646f1cdddbba6659d14391b01f96c9ac4aa69828c61407dc1483995`, 5413605 bytes, acquired `2026-12-28T00:46:53Z`. Workflow `849162b8-9543-430f-b4e3-9f056bf06eaf` accepted 144847 places. Release `rel-kr-geonames-20261228T030300Z`, search generation `01a2ba9a-e614-7ca2-9601-b21083b0e02d` (144847 docs, `admin_names_filled=144535`), tileset 43 tiles z0–8, region `kr` v1 package sha256 `cce3cf9672b5d5df04f68f77a8ef3c17247245f6c91aade5e787f95058c059f3`, deep verify ok. Live KR-filtered v2: 3 positives / 7 negatives, recall 1.0, hit@1 1.0. HTTP `:8798` resolved `서울`, `부산`, `Seoul`, and `Busan`. KR.zip snapshot check `changed` after acquisition (5413605 → 5413644). This is not global accuracy. KR gateway and browser journey were not run. `TH.zip` and `IL.zip` remain declared and uningested.

## 2026-12-28 — IL Hebrew eval, write-path pipelining and batching

GeoNames `IL.zip` was ingested on `meridian_il_e2e`: 585755 bytes, workflow `9208d87d-ff77-41d9-9dff-0c7cc5851069`, 10332 places accepted, 0 rejected. Release `rel-il-geonames-20261228T053508Z`, region `il` v1, deep verify ok. Live IL-filtered v2: 2 positives / 7 negatives, recall 1.0, hit@1 1.0. HTTP `:8801` resolved `ירושלים`, `Jerusalem`, and `Yerushalayim`. Full identifiers are in `HANDOFF.md`. This is not global accuracy, and scoring the dump is not a sovereignty finding. IL gateway and browser journey were not run.

| SHA | Scope | Validation | Push |
|---|---|---|---|
| `13c6912` | Pipeline `entity_create` apply | write-path suites 65 passed on `meridian_test`; `canonical-quality` cancelled on this SHA, succeeded on `2420feb` | remote verified |
| `2420feb` | Taipei and Hanoi v2 cases, fixture sha256 `04b23097c063…` | eval suites 16 OK; CI including `ci-gate` succeeded | remote verified |
| `f8e5774` | Search source and prefix writes per checkpoint | search, region, server, release and coverage suites 115 passed; CI including `ci-gate` succeeded | remote verified |
| `6d7becc` | Extraction staging batches, per-record isolation | 9 extraction and pipeline test files, 92 passed on `meridian_test`; mypy ratchet 0 new; CI not yet observed | remote verified |

`6d7becc` began as a throughput change. A new test showed that a server-side refusal (U+0000 in `jsonb`) left the transaction aborted, so every later record failed and the run was recorded `failed`. It failed before the change with `InFailedSqlTransaction` and passes after it.

Benchmarks above are synthetic and ran on a host that was also ingesting; they show relative cost only.

TH decide is running on `meridian_th_e2e` with the code from before `13c6912`: 132643 of 264777 accepted at the last poll. TW ingest is running on `meridian_tw_e2e` with 45572 records extracted and 0 entities promoted at the last poll. Neither has a release or a score yet.

## 2026-12-28 — TW and VN evals, ranking 1.5, pipeline defects, outlier rule

GeoNames `TW.zip` (45572 places) and `VN.zip` (67173 places) were ingested, released, tiled, indexed, packaged, scored, and probed on separate e2e databases. Full identifiers are in `HANDOFF.md`. TW and VN gateway and browser journeys were not run.

| SHA | Scope | Validation | Push |
|---|---|---|---|
| `92edc23` | IL evidence and write-path docs | `check_docs.py` 0 errors | remote verified |
| `bd8592c` | Verify fails when Postgres refuses a verdict; verdict batching | verify and write-path suites 68 passed on `meridian_test`; listed CI runs succeeded | remote verified |
| `a1eba93` | Lone tile worker no longer waits on itself | tile suites 118 passed; listed CI runs succeeded | remote verified |
| `c95fca5` | Ranking 1.5 | search suites 399 passed; ten live indexes rescored; listed CI runs succeeded | remote verified |
| `c3088ca` | `spatial_outlier` warning rule | quality, pipeline, and release suites 141 passed; mypy ratchet 0 new; `canonical-quality` still running when written | remote verified |

Process note: `c95fca5` was pushed straight after a pytest call that reported 46 errors. The shell still pointed at `meridian_nl_e2e` and the test guard refused it. The affected 71 tests were then run on `meridian_test` and passed.

Correction: earlier records said the JP bounds include remote islands. The western and southern edges come from misplaced GeoNames records. The EG, SA, and VN extents are stretched the same way. The coordinates are kept as published.

TH decide is still running on `meridian_th_e2e` with the older code: 231237 of 264777 at 06:55 UTC. It has no release or score yet.

## 2026-12-28 — Map journeys for JP, EG, and VN, and the defects they exposed

| SHA | Scope | Validation | Push |
|---|---|---|---|
| `c6c72b7` | TW and VN evidence docs | `check_docs.py` 0 errors | remote verified |
| `45d4a09` | Opening view from tile data; matched name in results | tile and gateway suites 206 passed; listed CI runs succeeded | remote verified |
| `c2056dc` | Label textures survive the frame that uses them | renderer 93 passed, visual 25/25; listed CI runs succeeded | remote verified |
| `247104f` | Whole-name city suggestions | search, eval, gateway, and SDK suites 301 passed; listed CI runs succeeded | remote verified |
| `6a667f1` | Reuse tile geometry; skip unchanged frames | renderer 93 passed, visual 32/32; pixel-identical on live EG and JP; listed CI runs succeeded | remote verified |
| `52ba3fd` | Points as instances of one circle | renderer 93 passed, visual 32/32; pixel-identical on live EG, JP, and VN; CI still running when written | remote verified |
| `408f86d` | Key cached geometry by zoom and density | the new check failed before the fix; renderer 93 passed, visual 33/33; pixel-identical on live EG, JP, and VN | remote verified |
| `da7ea42` | Map start without a raster service | the new check failed on the old page; mocked journey 11/11; live EG started in 8.3 s with the raster request hung, and not within 20 s before | remote verified |

An early reading of the frame-cost comparison was wrong: the old engine still had 4 tiles pending after 20 s, so the two JP zoom 5 pictures differed. Repeated after both had settled, they were identical.

`da7ea42`: `canonical-quality` was cancelled by the next push; every other listed run succeeded, including `integration-stack`.

The TH release, index, tiles, and package finished at 08:17 UTC and were scored and probed. The map journey then ran for GR, UA, SA, KR, IL, TW, and TH. Identifiers are in `HANDOFF.md`.
