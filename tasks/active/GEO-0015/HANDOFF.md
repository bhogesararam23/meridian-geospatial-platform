# GEO-0015 Handoff

**Updated:** 2026-12-28  
**Branch:** `main` @ `da7ea42cba7f5671f2e11bae1bdd796142cc80ef`  
**Tracking issue:** [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144)  
**Worktree:** `D:\meridian-geospatial-platform`

GEO-0015 is **in progress**. This handoff does not close the campaign or any GitHub issue.

## Completed since the 2026-12-21 packet

- Live NL operator stack on throwaway PostGIS `127.0.0.1:55435` / `meridian_nl_e2e`: PDOK BRK + GeoNames NL + bounded BGT pand ingest, governed promotion, release, z0–8 tiles, search, `.mrregion` v5, live API and browser journey.
- Same-release tile rebuilds with a different zoom set no longer collide (`13c5e81`).
- Matcher spatial blocking now filters entity class before geography distance (`d071594`).
- Ranking 1.2 / 1.3 (`07d9f1a`, `d0b581b`).
- SDK contracts for live geocode/coverage fields (`7867858`).
- Maryland licence-page evidence recorded; cards remain candidate (`7beaf8d`).
- `python-static-quality` repairs (`4955fea`).
- Blank GeoNames admin display names filled from acquired `admin1CodesASCII.txt` / `admin2Codes.txt` (`441c655`).
- Independent NL evaluation fixture, OGC CRS84 acquire pin, and coverage SDK/renderer contracts merged (`8be1f85`, `f251491`, `1e7de27`).
- Ranking 1.4 treats comma qualifiers as admin/locality context (`1093f6c`).
- OGC acquire binds BGT item URLs when the card also declares a bulk zip (`6652675`).
- Building quality profile no longer warns unnamed BGT footprints for a missing name (`160e5e9`).
- Coverage reports unnamed published buildings without claiming they are searchable (`8205a4d`).
- Independent eval can be scored by country without treating absent regions as misses (`4ee85f7`).
- Live `matched_name` is typed as the ranked name object (`1bacf6e`).
- Snapshot freshness reads OGC manifests (`2f8b3e5`) and retries HEAD 404 with a streamed GET-range (`d8aa400`).

## Live NL evidence (2026-12-27)

- 23421 active entities: country 1, first_order_admin 12, boundary 342, place 22986, building 80.
- Search 23341 docs, scope `nl`, generation `01a2b4d7-926d-766a-a9f1-fbe7cb762ebd`, ranking_version `1.4`. 80 unnamed buildings were skipped.
- Active tileset `rel-nl-admin-places-bgt-20261227T000553Z-b1.4-webmerc`, 44 tiles, z0–8, BUILD_VERSION 1.4, pmtiles sha256 `7e67455ee2fae976bc01b03ab84eb89dfc4e999efd75a3814a71190ec7e50211`. Previous default key `...-webmerc` is retired.
- Region package v6 sha256 `37e02103e7de8702c0d21f7bc25a9c9c7e984089d68b7787c98405c277b65912`, 9703376 bytes, deep verify ok.
- Live Playwright journey against gateway `:8800` and renderer `:8090` all PASS after `282b8a3` capped concurrent tile loads at 4 and raised search abort to 20s.
- Addresses unavailable. Routing graph absent.
- `independently_verified_datasets` = 0 of 3 published datasets.
- Independent eval is not global accuracy: v1 NL 11/11 hit@1; independent NL fixture recall 1.0 / hit@1 0.9692 under ranking 1.4 and 1.0 under 1.5 (see the ranking note below); DE/MD absent; v2 has no NL cases.
- Live coverage copy: provenance incomplete; buildings published but unnamed and not searchable; snapshot checks recorded `current` for GeoNames and PDOK BGT.
- Bounded BGT `pand` bbox ingest promoted 80 buildings. Nationwide BGT was not ingested. BAG stays unregistered.
- NL snapshot checks on `meridian_nl_e2e`: GeoNames admin1/admin2 `current` with matching sizes; PDOK BGT items URL `current` after GET fallback. Upstream BGT response had no `Content-Length` or `Last-Modified`, so size equality was not proven. `NL.zip` and BRK manifests were not in the current NL archive folder and were not probed.

## Live GR evidence (2026-12-27)

Separate throwaway database `meridian_gr_e2e` on `127.0.0.1:55435`. Do not mix with `meridian_nl_e2e`.

- GeoNames `GR.zip` sha256 `bcd0d9b5a0e566a2612c92795fb95f137c07679bb4d10d978c529b3e3cad168a`, 1740628 bytes, acquired `2026-12-27T00:30:15Z`, CC-BY-4.0.
- Workflow `a23e9b9b-e87a-4d88-a947-670ed993bb9c` accepted 37074 place entities. 25537 current alt-name assertions.
- Release `rel-gr-geonames-20261227T020131Z`. Search generation `01a2b53c-6199-7194-a5cd-3ec466a91941`, 37074 docs, scope `gr`, ranking 1.4. `admin_names_filled=0` because admin code tables were not set for this rebuild.
- Tileset `rel-gr-geonames-20261227T020131Z-webmerc`, 72 tiles, z0–8.
- Region `gr` v1 package sha256 `8e2b6c5935728aa7c783eec5f117f531a92849839e267b57852234d1f85ab483`, 14922014 bytes, deep verify ok.
- Region-filtered independent v2: 4 positives / 8 negatives, precision 1.0, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0784 because other countries are absent. Neither score is global accuracy.
- HTTP geocode on throwaway search `:8793`: `Αθήνα` → Athens with `matched_name` `Αθήνα` / `grek`; `Θεσσαλονίκη` → Thessaloníki with `matched_name` `Θεσσαλονίκη`. Display names stay the GeoNames primary Latin forms.
- GR.zip snapshot HEAD: `current`, size 1740628.
- GR gateway and browser journey ran on 2026-12-28 on `da7ea42`; see "Map and suggestion changes".

## Live JP evidence (2026-12-27)

Separate throwaway database `meridian_jp_e2e` on `127.0.0.1:55435`. Japan GSI remains L6-blocked as an expansion region; this is GeoNames gazetteer evaluation only.

- GeoNames `JP.zip` sha256 `62b2734ba9b527ba2c075bcff1e98a28f8d61b764fadbbfed83aa560fba3f157`, 4960248 bytes, acquired `2026-12-27T02:44:21Z`.
- Workflow `fa658227-85cf-46de-8046-4076ccc1e679` accepted 103771 place entities.
- Release `rel-jp-geonames-20261227T172436Z`. Search generation `01a2b88a-17b2-7969-a679-f3785528abbb`, 103771 docs, ranking 1.4, `admin_names_filled=0`.
- Tileset `rel-jp-geonames-20261227T172436Z-webmerc`, 223 tiles, z0–8, pmtiles sha256 `d118831a7dc5181e4c1c8928d82ca15a2ed5a60af46b008b86b35539c04e4786`.
- Region `jp` v1 package sha256 `ec5eaf1053b68452a994734fa40f2bd7a672a25a83c7613fdb10bf12bed8970a`, 39817307 bytes, deep verify ok. Bounds `[30.96933, 1.25598, 153.98133, 45.55539]` are the raw extent of the dump. The western and southern edges come from misplaced source records (`Inarizako` at 30.969, 31.362 and `Ō Taki` at 130.814, 1.256), so they do not describe Japan.
- Region-filtered independent v2: 7 positives / 7 negatives, precision 0.8333, recall 0.7143, hit@1 0.5714, hit@5 0.7143, negative FP 0.0. Unmatched: `jp-tokyo-katakana`, `addr-osaka-city-hall`. `jp-tokyo-hiragana` rank 3. Unfiltered v2 recall 0.098 is not global accuracy.
- HTTP `:8794`: `東京`→Tokyo, `大阪`→Osaka, `京都`→Kyoto, `Tokyo`→Tokyo. `とうきょう` ranked Tokyo Prefecture via `とうきょうと`. `トウキョウ` ranked Tōkyō Wan.
- `alternateNamesV2.zip` acquired sha256 `7b41ecd967a0d46a5edd69c6e45e8c90e75f2fdd1f71b44b06ae035f67a78daf`, 205243476 bytes. The dump contains no `とうきょう` or `トウキョウ` rows. Tokyo city `1850147` has Japanese `東京` / `東京都` only. Do not invent those kana aliases. The dump was not merged into the JP index.
- JP.zip snapshot check: size still 4960248, Last-Modified after acquisition, status `changed`. Content hash of a newer dump was not re-downloaded.
- JP gateway and browser journey ran on 2026-12-28 after `45d4a09`; see "Map and suggestion changes".

## Live EG evidence (2026-12-27)

Separate throwaway database `meridian_eg_e2e` on `127.0.0.1:55435`.

- GeoNames `EG.zip` sha256 `b1948192b00757bbd6adb5077390218c47a60142087d48fb1aeda084185616f6`, 1859303 bytes, acquired `2026-12-27T19:48:20Z`.
- Workflow `3189ab87-3b27-446e-8937-e17d255bbfaf` accepted 35031 place entities.
- Release `rel-eg-geonames-20261227T213814Z`. Search generation `01a2b971-0b8c-7e24-8125-d1f4784e2399`, 35031 docs, ranking 1.4, `admin_names_filled=34603`.
- Tileset `rel-eg-geonames-20261227T213814Z-webmerc`, 131 tiles, z0–8, pmtiles sha256 `6e81e2fd604293691f895eabe5fe54d00d9dd71ce02f9af881cf07a30fff3cf3`.
- Region `eg` v1 package sha256 `0f0c284b59fee5f20dbaaffa2f5d50a59a8ad30b47373b8cc1047797d73b19d1`, 14446975 bytes, deep verify ok.
- Region-filtered independent v2: 2 positives / 7 negatives, precision 1.0, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0392 is not global accuracy.
- HTTP `:8795`: `القاهرة` → Cairo with `matched_name` `القاهرة` / `arab`; `Cairo` → Cairo; `الإسكندرية` → Alexandria with `matched_name` `الإسكندرية`; `Alexandria` → Alexandria.
- EG.zip snapshot check `current`, size 1859303.
- EG gateway and browser journey ran on 2026-12-28 after `45d4a09`; see "Map and suggestion changes".

## Live UA evidence (2026-12-28)

Separate throwaway database `meridian_ua_e2e` on `127.0.0.1:55435`.

- GeoNames `UA.zip` sha256 `0086d3508a9b895107c68c2f39ed22de21aa709ee9962e73170fd021e0ee2552`, 2397786 bytes, acquired `2026-12-27T21:55:24Z`.
- Workflow `62e041fc-dabc-4192-b0ae-a15f682e1bdc` accepted 45759 place entities. 43620 current alt-name assertions. First-load `candidate_matches=0`.
- Release `rel-ua-geonames-20261227T235553Z`. Search generation `01a2b9ee-f0c6-7bca-97c8-746f513ed784`, 45759 docs, ranking 1.4, `admin_names_filled=45120`.
- Tileset `rel-ua-geonames-20261227T235553Z-webmerc`, 152 tiles, z0–8, pmtiles sha256 `e20f9dc41a46b48ee514123d293e8799b5a2b2a0a634b4dd3195d3c3fde4b478`.
- Region `ua` v1 package sha256 `e739ad17593026a9894f2793568db97b654ef75b549ff7749558d262386232f8`, 18550595 bytes, deep verify ok. Bounds `[22.0, 40.13333, 41.91667, 54.33333]` are the GeoNames extent.
- Region-filtered independent v2: 2 positives / 7 negatives, precision 1.0, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0392 is not global accuracy.
- HTTP `:8796`: `Київ` → Kyiv with `matched_name` `Київ` / `cyrl`; `Kyiv` → Kyiv; `Kiev` → Kyiv with `matched_name` `Kiev`. Display names stay the GeoNames primary Latin forms.
- UA.zip snapshot check `current`, size 2397786.
- UA gateway and browser journey ran on 2026-12-28 on `da7ea42`; see "Map and suggestion changes".
- `36ff27f` batches accepted `entity_create` attribute assertions. The UA ingest process had already started on the previous code.

## Live SA evidence (2026-12-28)

Separate throwaway database `meridian_sa_e2e` on `127.0.0.1:55435`.

- GeoNames `SA.zip` sha256 `39c5f55ef3191aa02a03ee36c8edc5fe59c67490cd8ef467513151b439138293`, 1233147 bytes, acquired `2026-12-28T00:08:02Z`.
- Workflow `9f5da09f-261a-4dab-8852-0e14d73dc421` accepted 27732 place entities. 27069 current alt-name assertions. First-load `candidate_matches=0`.
- Release `rel-sa-geonames-20261228T003601Z`. Search generation `01a2ba13-a6f9-7192-a5ce-ce621610bfd2`, 27732 docs, ranking 1.4, `admin_names_filled=23670`.
- Tileset `rel-sa-geonames-20261228T003601Z-webmerc`, 216 tiles, z0–8, pmtiles sha256 `0342c97a28a045fc7d9f7e9e6bb6e6bbd4182c937aa43c8db2e8dd72785b6a2f`.
- Region `sa` v1 package sha256 `49bd1dd57ac6de181f4b282b0ff0edc54b8aca84cf11e73646620c335d899fa0`, 11550413 bytes, deep verify ok. Bounds `[19.29725, 16.36667, 55.51184, 50.27682]` are the GeoNames extent.
- Region-filtered independent v2: 1 positive / 7 negatives, precision 1.0, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0196 is not global accuracy.
- HTTP `:8797`: `الرياض` → Riyadh with `matched_name` `الرياض` / `arab`; `Riyadh` → Riyadh; `Riyad` → Riyadh with `matched_name` `Riyad`. Display names stay the GeoNames primary Latin form.
- SA.zip snapshot check `current`, size 1233147.
- SA gateway and browser journey ran on 2026-12-28 on `da7ea42`; see "Map and suggestion changes".

## Live KR evidence (2026-12-28)

Separate throwaway database `meridian_kr_e2e` on `127.0.0.1:55435`.

- Independent v2 Hangul/Thai/Hebrew cases landed in `e3da63f` from 2026-12-28 Wikipedia infobox observations. Fixture LF sha256 `13ad277424d9b2ed2d9507ad7b11e95fd43f6199c4c07f4046402efb081bee15`.
- GeoNames `KR.zip` sha256 `03dcbeb04646f1cdddbba6659d14391b01f96c9ac4aa69828c61407dc1483995`, 5413605 bytes, acquired `2026-12-28T00:46:53Z`.
- Workflow `849162b8-9543-430f-b4e3-9f056bf06eaf` accepted 144847 place entities. 138612 current alt-name assertions. First-load `candidate_matches=0`.
- Release `rel-kr-geonames-20261228T030300Z`. Search generation `01a2ba9a-e614-7ca2-9601-b21083b0e02d`, 144847 docs, ranking 1.4, `admin_names_filled=144535`.
- Tileset `rel-kr-geonames-20261228T030300Z-webmerc`, 43 tiles, z0–8, pmtiles sha256 `273d55748834ad0bb78f654ca450056a363239203e25add55fd6be2b603ab355`.
- Region `kr` v1 package sha256 `cce3cf9672b5d5df04f68f77a8ef3c17247245f6c91aade5e787f95058c059f3`, 53503228 bytes, deep verify ok. Bounds `[124.61222, 33.11666, 131.8671, 40.52414]` are the GeoNames extent.
- Region-filtered independent v2: 3 positives / 7 negatives, precision 1.0, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0517 is not global accuracy.
- HTTP `:8798`: `서울` → Seoul with `matched_name` `서울` / `hang`; `부산` → Busan with `matched_name` `부산` / `hang`; `Seoul` → Seoul; `Busan` → Busan. Display names stay the GeoNames primary Latin forms.
- KR.zip snapshot check `changed`: size 5413605 → 5413644, Last-Modified `Mon, 28 Dec 2026 02:50:23 GMT` after acquisition. The scored index is the acquired snapshot, not the later upstream file.
- KR gateway and browser journey ran on 2026-12-28 on `da7ea42`; see "Map and suggestion changes".

## Live IL evidence (2026-12-28)

Separate throwaway database `meridian_il_e2e` on `127.0.0.1:55435`. `IL` names the GeoNames dump. Scoring that dump is not a sovereignty finding.

- GeoNames `IL.zip` sha256 `abb02c49d63ec5b17ddd7994df47af44deacf7ebd36702a8f58a770e92e2e006`, 585755 bytes, acquired `2026-12-28T05:25:01Z`.
- Workflow `9208d87d-ff77-41d9-9dff-0c7cc5851069` accepted 10332 place entities. 9630 current alt-name assertions. First-load `candidate_matches=0`.
- Release `rel-il-geonames-20261228T053508Z`. Search generation `01a2bb25-4863-7f2f-b6a1-6d93b08fac64`, 10332 docs, ranking 1.4, `admin_names_filled=10127`.
- Tileset `rel-il-geonames-20261228T053508Z-webmerc`, 20 tiles, z0–8, pmtiles sha256 `192f73216dcbab3c727969baf20838f37a14f10c8554cf66e5d4b792f086f59f`.
- Region `il` v1 package sha256 `8ed0494e541548057742bf746702dd563fe0bb6c0d2bfc77b72ef142d8b57a7a`, 4249537 bytes, deep verify ok. Bounds `[34.28333, 29.49164, 35.88097, 33.33028]` are the GeoNames extent.
- Region-filtered independent v2: 2 positives / 7 negatives, precision 1.0, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0317 is not global accuracy.
- HTTP `:8801`: `ירושלים` → Jerusalem with `matched_name` script `hebr`; `Jerusalem` → Jerusalem; `Yerushalayim` → Jerusalem.
- IL.zip snapshot check `current` at `2026-12-28T05:41:04Z`.
- IL gateway and browser journey ran on 2026-12-28 on `da7ea42`; see "Map and suggestion changes".

## Live TW evidence (2026-12-28)

Separate throwaway database `meridian_tw_e2e` on `127.0.0.1:55435`. `TW` names the GeoNames dump. Scoring that dump is not a sovereignty finding.

- GeoNames `TW.zip` sha256 `7aad9a71da38226f5e4a537fd47afddfe7c54d45c314dc1862d1f852f0ae1928`, 2299839 bytes, acquired `2026-12-28T05:41:40Z`.
- Workflow `8350b541-781b-4a7a-b31d-02af19a96049` accepted 45572 place entities, 0 rejected, quarantined, or failed. 44557 alt-name assertions. First-load `candidate_matches=0`.
- Release `rel-tw-geonames-20261228T060614Z`. Search generation `01a2bb42-23f8-7153-8d80-ac062fdc7de5`, 45572 docs, built at ranking 1.4, `admin_names_filled=45554`.
- Tileset `rel-tw-geonames-20261228T060614Z-webmerc`, 36 tiles, z0–8, pmtiles sha256 `247976ec7b85f02848b2a5ea6b13fddd3be56530d98edb26d4c083c80a1ca894`.
- Region `tw` v1 package sha256 `239804939369ba4144598e3579b76d6456aa19794febeaf37db41ae06f6d7041`, 16765939 bytes, deep verify ok. Bounds `[116.7125, 20.66667, 125.0, 29.0]` are the GeoNames extent.
- Region-filtered independent v2: 3 positives / 7 negatives, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0476 is not global accuracy.
- HTTP `:8802`: `臺北市`, `台北市`, and `Taipei` → Taipei; `高雄市` → Kaohsiung.
- TW.zip snapshot check `current` at `2026-12-28T06:15:23Z`.
- TW gateway and browser journey ran on 2026-12-28 on `da7ea42`; see "Map and suggestion changes".

## Live VN evidence (2026-12-28)

Separate throwaway database `meridian_vn_e2e` on `127.0.0.1:55435`.

- GeoNames `VN.zip` sha256 `07e718cf6c8e1919b15433f83fcdcd8704f418e6edfff6c7e38a44676c4b2b95`, 1969237 bytes, acquired `2026-12-28T05:46:32Z`.
- Workflow `80038733-fbdf-4705-846a-f50874dd7ac3` accepted 67173 place entities, 0 rejected, quarantined, or failed. 43853 alt-name assertions. First-load `candidate_matches=0`.
- Release `rel-vn-geonames-20261228T062304Z`. Search generation `01a2bb51-e669-7769-bc34-ed5d6e5032b4`, 67173 docs, built at ranking 1.4, `admin_names_filled=65746`.
- Tileset for that release has 104 tiles, z0–8, pmtiles sha256 `645fa8aa1f38544fd3dcc11a019c1342480bf64b5240f719f6b8322e028bf56c`.
- Region `vn` v1 package sha256 `35fcadfda00638ae1970a80fdcf1214616290084fe53a905bff5488c109d693f`, 25575964 bytes, deep verify ok. Bounds `[-104.96942, 7.89184, 115.80273, 23.36667]`. The western edge comes from one source record, `Cuixmala`, which the dump codes `VN` at −104.969, 19.408.
- Region-filtered independent v2: 2 positives / 7 negatives, recall 1.0, negative FP 0.0. hit@1 was 0.5 under ranking 1.4, where `Hà Nội` returned a small homonym first and Hanoi second. It is 1.0 under ranking 1.5. That case prompted the change, so the 1.0 is not independent evidence for it. Unfiltered v2 recall 0.0317 is not global accuracy.
- HTTP `:8803` under ranking 1.5: `Hà Nội`, `Hanoi`, and `Ha Noi` → Hanoi; `Thành phố Hồ Chí Minh` → Ho Chi Minh City.
- VN.zip snapshot check `current` at `2026-12-28T06:32:57Z`.
- VN gateway and browser journey ran on 2026-12-28 after `45d4a09`; see "Map and suggestion changes".

## Live TH evidence (2026-12-28)

Separate throwaway database `meridian_th_e2e` on `127.0.0.1:55435`.

- GeoNames `TH.zip` sha256 `c945dc95df602a5845f3c39564b4d261c32877bd78b05f708185b43a1cf7b9b7`, 9811231 bytes. Workflow `bd3024e9-dc9e-49f0-a808-206397fff540` accepted 264777 places, 0 rejected, 0 quarantined.
- Release `rel-th-geonames-20261228T072417Z`, manifest sha256 `9c27bf3d1d91b65fb38da2284972daa14655d38bb4ea0cd7e51039760802d735`. Search generation `01a2bb8d-1834-73f7-bad3-0163ee544b08`, 264777 docs, ranking 1.5, 263716 with admin names filled.
- Tileset for that release has 97 tiles, z0–8, pmtiles sha256 `367f08bf69dd426b37a3230c761f83a23eb68cc35316a91ea52c94fa3db88de2`.
- Region `th` v1 package sha256 `427d60c6e9ee612ec2e8fdbe5b29e3033ecdb2fc5343554dbffccda3f0735f60`, 98930419 bytes, deep verify ok. Bounds `[95.0, 4.15, 105.63374, 20.45114]`.
- Release, index, tiles, and package took 3210.2 s on a host that was also running browser tests.
- Region-filtered independent v2: 2 positives / 7 negatives, recall 1.0, hit@1 1.0, negative FP 0.0. Unfiltered v2 recall 0.0317 is not global accuracy.
- HTTP `:8799`: `กรุงเทพมหานคร`, `กรุงเทพฯ`, `Bangkok`, and `Krung Thep` → Bangkok.
- TH.zip snapshot check `current` at `2026-12-28T08:18:43Z`.
- TH gateway and browser journey ran on `da7ea42` with no page errors.

## Write-path, ranking, and evaluation changes (2026-12-28)

- `13c6912` pipelines the `entity_create` apply statements. Each proposal still commits on its own. `benchmarks/bench_decide.py` (synthetic, n=500): 33.3–38.1 ms → 19.4–21.6 ms per proposal.
- `f8e5774` writes search sources and prefixes once per checkpoint, before the checkpoint commits. Synthetic 2500-doc build: 5.07–5.51 → 2.82–2.96 ms per doc.
- `6d7becc` stages extraction records in batches of 500. It also fixes a defect: a value only Postgres can refuse, such as U+0000 in `jsonb`, used to fail the whole run and now rejects that one record. Synthetic staging: 0.877 → 0.048 ms per record.
- `2420feb` adds five independent Taipei and Hanoi v2 cases, written before any TW or VN acquisition. Fixture LF sha256 at that commit was `04b23097c063b5ee16c364399092c9cb16fddd6e7c9baccf8e2cfbbc2a80e4b7`.
- `bd8592c` writes proposal verdicts in batches of 500 and fixes a defect: when Postgres refused the last verdict, the stage rolled back and still reported passes. It now raises a retryable error.
- `a1eba93` fixes tile assembly for a single worker. The stage waited in place for partitions that only that worker could run; it now waits only while another worker holds a live lease. On IL about 92 of 119 s of assembly had been idle waiting.
- `c95fca5` is ranking 1.5. A place with at least 100,000 recorded residents that holds an exact alias now ranks above same-country homonyms with no recorded population. Ten indexes were rescored with no regression. NL through the gateway went from hit@1 0.9692 to 1.0 on 65 positives, two of which prompted the rule. JP stayed at recall 0.7143, hit@1 0.5714. Across the indexes the first result changed for 273 of 674 collision names and 0 of 1500 sampled names. Known costs: `Leidschenveen` → Gemeente Den Haag, `Fukase` → Matsumoto, `Anazawa` → Inazawa, `Hollandia` → The Netherlands.
- Both v2 and the NL fixture now carry a `known_biases` note naming the cases that prompted ranking 1.5. v2 LF sha256 is now `0e44889cf095148440fc4061ab787698df938e5887c11f0088d28d53f1db53d8`; the cases themselves did not change.
- `c3088ca` adds the warning-only `spatial_outlier` quality rule (`RULES_VERSION` 1.1). A read-only run over eleven dumps flagged 14 records: JP 4, EG 4, NL 2, SA 2, VN 2, and none in GR, UA, KR, IL, TW, or TH. Some may be legitimate remote places. Existing ingests were not re-assessed and no coordinate was changed.
- GR and JP search were rebuilt with the GeoNames admin tables. GR generation `01a2bb4b-5709-7fd9-96ce-214ea6e77fd4` filled 36348 of 37074 docs; JP generation `01a2bb4d-f3ba-74b0-8444-1dd6f89589e9` filled 98881 of 103771. Scores did not change. The region packages were then rebuilt as v2 and deep verify is ok: `gr` sha256 `892092a26f69215dfd1f5428713e46fbabcb82771d8c8c3684d2fb492bf81333`, 14922016 bytes; `jp` sha256 `e5a1d3f8f5baa0c8058c0761fc033d66e9ab21704d6ceb17b6cd3487be2acf35`, 39817311 bytes.
- The JP, EG, UA, SA, KR, IL, TW, and VN search servers were restarted on ranking 1.5 and re-probed. Every probe returned HTTP 200, and the only first result that changed was `Hà Nội`.
- On the same loaded host, decide ran at 41.8 proposals/s for TW and 39.4 for VN on the pipelined code, against about 22.4 for TH on the older code.

## Map and suggestion changes (2026-12-28)

- `45d4a09`: the JP, EG, and VN maps opened on empty ocean at 0°, 0° because their published bounds are stretched by misplaced source records. TileJSON `center` now follows where the tile data is, read from the PMTiles directory. `bounds` stays the recorded extent, so the coverage text still shows the stretched numbers. Search results now show which name matched.
- `c2056dc`: once more than 256 labels were visible, a frame drew with textures it had already deleted, and most labels showed the wrong place name. EG was the clearest case. Evicting label textures now waits until the frame is drawn.
- `247104f`: typing a city's whole name lists that city first in 407 of 414 cases across ten live indexes, up from 269. Typing the first three letters is unchanged at 309 of 328. The cases are derived from the same source data, so this is regression evidence and not independent evaluation.
- `6a667f1` and `52ba3fd`: the map rebuilt all geometry and measured every label on every frame, even when idle. Geometry is now reused, an unchanged view is not redrawn, and points are instances of one circle. Pixels are identical to `247104f` on live EG, VN, and JP at zoom 8, checked again on the code of `408f86d`. JP at zoom 5 was compared at `6a667f1` only and was identical.
- `408f86d`: the first version keyed cached geometry by pixels per world unit, which is the same at half the pixel density one zoom closer. Geometry styled for another zoom could then be reused after moving a window between screens. It is now keyed by zoom and density. Label sizes stay on the label, and the sorted list is not sorted again each frame.
- `da7ea42`: the optional raster request had no time limit, so a raster service that never answered kept the map from starting. It now runs alongside the first request and gives up after 8 seconds. `e2e/mock_journey.mjs` read a removed import map and could not start; it runs again, 11 of 11, and covers this case. It is not part of CI.
- One measurement run found the JP map not started after 20 s. Seven later starts worked, and the cause was not established.
- Measured with software rendering while the TH build shared the host (before at `247104f`, after at `408f86d`; readings varied by about a factor of two with host load):

| View | Frame before | Pan after | Zoom step after |
| --- | --- | --- | --- |
| EG zoom 8 | 383.9 ms | 23.1 ms | 339.8 ms |
| JP zoom 8 | 597.2 ms | 49.3 ms | 559.1 ms |
| JP zoom 5 (opening view) | 2225.3 ms | 19.2 ms | 341.6 ms |

- The JP opening view finished loading its tiles in 7.5 s, against 42.2 s before.
- Browser journeys for JP, EG, VN, and NL at `52ba3fd`: search, suggestions, place card, and labels worked, with no page errors and no dead label textures. The only failed request was `503 /v1/raster/tilesets`, because no raster service runs in these stacks. EG was also checked at 390×844.
- The same journey then ran for GR, UA, SA, KR, IL, TW, and TH on `da7ea42`. Each map opened on its own data, each native city name was the first suggestion and opened the right place, and there were no page errors or dead label textures. The raster request again returned 503.
- All nine search servers then running were restarted on `52ba3fd` and return the city as the first suggestion for its native name.
- Open: tiles carry every place at every zoom, which also makes packages large (TH is 98.9 MB for 264777 places). Thinning low zooms would change map content and needs a decision.

## Remaining / Next Executable Actions

1. GeoNames places with admin1 `00` or null stay blank; do not invent province names.
2. Maryland ingest only after hashed dataset-scoped licence evidence and explicit owner admission. NAD and Maryland iMAP stay quarantined.
3. Nationwide BGT remains a volume decision. A Bergen-scale envelope exceeded pagination caps. BAG stays quarantined (Public Domain Mark 1.0 plus unresolved address/privacy questions) and has no dataset card in this checkout.
4. Independent human/legal review (#51, #47, L1–L12) remains owner-gated.
5. Keep independent eval separate from training and circular regression fixtures.
6. Decide whether tiles should thin places at low zooms (C05-57). Do not ingest undeclared dumps. Do not weaken the JP kana fixture. The ingested `KR.zip` snapshot later checked `changed`; do not silently replace it.
7. Addresses, routing, nationwide BGT, and BAG remain open.

Do not touch pilot DB `meridian` on port `55432`. Do not pytest against `meridian_nl_e2e`.
