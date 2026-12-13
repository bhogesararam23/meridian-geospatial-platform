# MVP region definition

**Version:** 1.0.0  
**Decision date:** 2026-12-14  
**Commit baseline:** `74180af`

## Decision

**Selected MVP product region: Delaware, United States** (TIGER/Line road pilot + GNIS/search pilot lineage).

This is the first **usable regional product** scope for Campaign 04 — not a claim that Delaware is Meridian’s permanent or sole geography.

## Candidates evaluated (evidence-based)

| Candidate | Entities / assets | Roads | Directionality | Search | Tiles | Licence posture | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Delaware (US) | Local pilot lineage; DE graph **167 746** nodes / **334 879** edges (`RESULTS_M6`/`M9`) | TIGER 2025 PD, admitted_pilot | **All `unknown`** | GNIS DE slice + pilot search | Pilot WebMerc archive path exists | Public domain roads | **Select** |
| CH / JP / NZ region packages | Regional entities + `.mrregion` (M9) | No admitted national road graph | N/A | Federated regional search measured | Region-dependent | GeoNames CC-BY etc. | Search demo only |
| Full 51 246-entity pilot DB | Counted on `:55432` | DE subset of roads | unknown | Active index on pilot | Active tileset recorded | Mixed | Too large for CI; keep as operator pilot |
| Synthetic tiny fixture | Not yet | Hand-built | Asserted in fixture | Hand-built | Hand-built | Test-only | **Required for CI** (separate from product region) |

## Why Delaware

1. **Only admitted road network** with end-to-end measured routing (Wilmington→Dover, alternatives, package stats).
2. Search and place UX can be exercised on the same AOI without inventing a second road licence.
3. Limitations are **honest and documented** (unknown direction, estimated speeds, no turn restrictions in TIGER).
4. CH/JP/NZ are stronger for **search packaging demos** but would force Unavailable directions or unlawful OSM — rejected for MVP *directions*.

## Geographic coverage contract

For the Delaware MVP release label:

| Layer | Contract |
| --- | --- |
| Admin / places | Must not invent places; only indexed entities |
| Roads | TIGER-derived graph generation only; disclose exploratory routing |
| Tiles | Serve only an activated tileset; never imply spool/candidate is live |
| Raster | Optional; default Unavailable in UI |
| Freshness | Show last known generation / coverage API; no fake “live sync” |

## Explicit non-coverage

- No claim of complete US or world roads.
- No live traffic, accessibility, sidewalks, or verified turn restrictions.
- No OSM-derived geometry in the open product path.

## CI fixture vs product region

Campaign 04 CI uses a **tiny deterministic fixture** (synthetic or minimized PD extract) so every PR does not need the pilot volume. The fixture must still exercise gateway→search→tiles→routing→browser. Product marketing language refers to Delaware MVP, not the fixture.
