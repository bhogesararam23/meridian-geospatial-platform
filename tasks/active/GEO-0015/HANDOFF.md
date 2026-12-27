# GEO-0015 Handoff

**Updated:** 2026-12-27  
**Branch:** `main` @ `d8aa40043155006132e6156c6ac56d801ff5dc8d`  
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
- Active tileset `rel-nl-admin-places-bgt-20261227T000553Z-webmerc`, 44 tiles, z0–8, layers include `building` and `place`.
- Region package v5 sha256 `9bd1a6d20e34075358dd3d005d5e3887574ef63608aa06bc74c5928599f3da2d`, deep verify ok.
- Addresses unavailable. Routing graph absent.
- `independently_verified_datasets` = 0 of 3 published datasets.
- Independent eval is not global accuracy: v1 NL 11/11 hit@1; independent NL fixture recall 1.0 / hit@1 0.9692; DE/MD absent; v2 has no NL cases.
- Live coverage copy: provenance incomplete; buildings published but unnamed and not searchable; snapshot freshness unknown.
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
- GR gateway and browser journey were not run. Japan GSI remains L6-blocked as an expansion region; GeoNames `JP.zip` / `EG.zip` are declared gazetteer dumps and are not ingested yet.

## Remaining / Next Executable Actions

1. GeoNames places with admin1 `00` or null stay blank; do not invent province names.
2. Maryland ingest only after hashed dataset-scoped licence evidence and explicit owner admission. NAD and Maryland iMAP stay quarantined.
3. Nationwide BGT remains a volume decision. A Bergen-scale envelope exceeded pagination caps. BAG stays quarantined (Public Domain Mark 1.0 plus unresolved address/privacy questions) and has no dataset card in this checkout.
4. Independent human/legal review (#51, #47, L1–L12) remains owner-gated.
5. Keep independent eval separate from training and circular regression fixtures.
6. Continue non-Latin eval with declared GeoNames `JP.zip` and `EG.zip` on separate e2e DBs. Do not ingest undeclared dumps.
7. Addresses, routing, nationwide BGT, and BAG remain open.

Do not touch pilot DB `meridian` on port `55432`. Do not pytest against `meridian_nl_e2e`.
