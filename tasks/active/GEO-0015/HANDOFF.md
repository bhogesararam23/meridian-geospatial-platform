# GEO-0015 Handoff

**Updated:** 2026-12-27  
**Branch:** `main` @ `8205a4df6344dc31358742455e2a28d56190a5da`  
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

## Remaining / Next Executable Actions

1. GeoNames places with admin1 `00` or null stay blank; do not invent province names.
2. Maryland ingest only after hashed dataset-scoped licence evidence and explicit owner admission. NAD and Maryland iMAP stay quarantined.
3. Nationwide BGT remains a volume decision. A Bergen-scale envelope exceeded pagination caps. BAG stays quarantined (Public Domain Mark 1.0 plus unresolved address/privacy questions) and has no dataset card in this checkout.
4. Independent human/legal review (#51, #47, L1–L12) remains owner-gated.
5. Keep independent eval separate from training and circular regression fixtures.
6. Non-Latin independent eval still needs a live index that actually contains those scripts. GeoNames `GR.zip` / `JP.zip` are declared on the accepted GeoNames card and are not yet ingested on this NL stack.

Do not touch pilot DB `meridian` on port `55432`. Do not pytest against `meridian_nl_e2e`.
