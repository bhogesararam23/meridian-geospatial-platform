# GEO-0015 Handoff

**Updated:** 2026-12-27  
**Branch:** `main` @ `441c655f3efadcbf83f2cc34cdbe175cd329cab5`  
**Tracking issue:** [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144)  
**Worktree:** `D:\meridian-geospatial-platform`

GEO-0015 is **in progress**. This handoff does not close the campaign or any GitHub issue.

## Completed since the 2026-12-21 packet

- Live NL operator stack on throwaway PostGIS `127.0.0.1:55435` / `meridian_nl_e2e`: PDOK BRK + GeoNames NL ingest, governed promotion, release, z0–6 tiles, search, `.mrregion` v3, live API and browser journey.
- Matcher spatial blocking now filters entity class before geography distance (`d071594`).
- Ranking 1.2 / 1.3 (`07d9f1a`, `d0b581b`).
- SDK contracts for live geocode/coverage fields (`7867858`).
- Maryland licence-page evidence recorded; cards remain candidate (`7beaf8d`).
- `python-static-quality` repairs (`4955fea`).
- Blank GeoNames admin display names filled from acquired `admin1CodesASCII.txt` / `admin2Codes.txt` (`441c655`).

## Live NL evidence (2026-12-27)

- 23341 active entities; search 23341 docs, scope `nl`.
- Active tileset `rel-nl-admin-places-20261226T230547Z-webmerc`, 19 tiles, layers include `place`.
- Region package sha256 `f05e01aa60b8256ad23f690caf97b5de134b95d96052133b1ba8f7ac618e71d0`, deep verify ok.
- Addresses unavailable. Routing graph absent. Tiles only z0–6.
- `independently_verified_datasets` = 0.
- Independent eval is not global accuracy: v1 NL 11/11 matched; DE/MD absent; v2 has no NL cases.

## Remaining / Next Executable Actions

1. Optional higher NL zooms, still measured, not claimed until built.
2. GeoNames places with admin1 `00` or null stay blank; do not invent province names.
3. Maryland ingest only after hashed dataset-scoped licence evidence and explicit owner admission. NAD stays quarantined.
4. BGT/BAG only after CRS (`EPSG:28992`) and licence verification.
5. Independent human/legal review (#51, #47, L1–L12) remains owner-gated.
6. Keep independent eval separate from training and circular regression fixtures.

Do not touch pilot DB `meridian` on port `55432`. Do not pytest against `meridian_nl_e2e`.
