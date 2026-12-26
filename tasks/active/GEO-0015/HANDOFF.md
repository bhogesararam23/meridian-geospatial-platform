# GEO-0015 Handoff

**Updated:** 2026-12-27  
**Branch:** `main` @ `1093f6c0b3d2cf0a3a901849f0533fe84d4306e9`  
**Tracking issue:** [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144)  
**Worktree:** `D:\meridian-geospatial-platform`

GEO-0015 is **in progress**. This handoff does not close the campaign or any GitHub issue.

## Completed since the 2026-12-21 packet

- Live NL operator stack on throwaway PostGIS `127.0.0.1:55435` / `meridian_nl_e2e`: PDOK BRK + GeoNames NL ingest, governed promotion, release, z0–8 tiles, search, `.mrregion` v4, live API and browser journey.
- Same-release tile rebuilds with a different zoom set no longer collide (`13c5e81`).
- Matcher spatial blocking now filters entity class before geography distance (`d071594`).
- Ranking 1.2 / 1.3 (`07d9f1a`, `d0b581b`).
- SDK contracts for live geocode/coverage fields (`7867858`).
- Maryland licence-page evidence recorded; cards remain candidate (`7beaf8d`).
- `python-static-quality` repairs (`4955fea`).
- Blank GeoNames admin display names filled from acquired `admin1CodesASCII.txt` / `admin2Codes.txt` (`441c655`).
- Independent NL evaluation fixture, OGC CRS84 acquire pin, and coverage SDK/renderer contracts merged (`8be1f85`, `f251491`, `1e7de27`).
- Ranking 1.4 treats comma qualifiers as admin/locality context (`1093f6c`).

## Live NL evidence (2026-12-27)

- 23341 active entities; search 23341 docs, scope `nl`.
- Active tileset `rel-nl-admin-places-20261226T230547Z-z0-8-webmerc`, 44 tiles, z0–8, layers include `place`. Prior z0–6 tileset is retired.
- Region package v4 sha256 `07a4e6be80d34e7c6438098efe160a46d813b772bbdc34d5174bec007f734cb9`, deep verify ok.
- Addresses unavailable. Routing graph absent.
- `independently_verified_datasets` = 0.
- Independent eval is not global accuracy: v1 NL 11/11 hit@1; independent NL fixture recall 1.0 / hit@1 0.9692; DE/MD absent; v2 has no NL cases.
- Live coverage copy: provenance incomplete, 0 of 2 independently verified; snapshot freshness unknown.
- Live PDOK province acquire pinned CRS84 and returned 12 features. BGT was not ingested.

## Remaining / Next Executable Actions

1. GeoNames places with admin1 `00` or null stay blank; do not invent province names.
2. Maryland ingest only after hashed dataset-scoped licence evidence and explicit owner admission. NAD and Maryland iMAP stay quarantined.
3. BGT ingest only after a mapping/volume decision. Live BRK acquire now pins CRS84. BAG stays quarantined (Public Domain Mark 1.0 plus unresolved address/privacy questions).
5. Independent human/legal review (#51, #47, L1–L12) remains owner-gated.
6. Keep independent eval separate from training and circular regression fixtures.

Do not touch pilot DB `meridian` on port `55432`. Do not pytest against `meridian_nl_e2e`.
