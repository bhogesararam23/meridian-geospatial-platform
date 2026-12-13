# User journey specification

**Version:** 1.0.0  
**Product region:** Delaware MVP (`docs/product/MVP_REGION.md`)  
**Capability matrix:** `docs/product/CAPABILITY_MATRIX.md`

A person should complete this journey **without** knowing PostGIS, generations, or tile matrices.

## Journey steps

| # | Step | Required capability status | Success signal | Failure signal (honest) |
|---|---|---|---|---|
| 1 | Open Meridian | Available | Map shell loads; no uncaught console errors | Blank page / boot timeout |
| 2 | View available map | Partial | Tiles or empty-map mode with coverage note | Silent infinite spinner |
| 3 | Search for a place | Partial | Results or explicit no-results | Opaque 5xx |
| 4 | Receive relevant results | Partial / Not verified independently | Ranked list from API | Do not claim “accurate worldwide” |
| 5 | Open a place | Available | Place card from returned fields | Fabricated description |
| 6 | Inspect geographic information | Partial | Fields + technical details | Fake hours/photos |
| 7 | Understand provenance / limits | Partial | Coverage panel + routing warnings | “Verified worldwide” copy |
| 8 | Request directions | Experimental | Route polyline + estimate labels | Hidden unknown-direction assumption |
| 9 | Explore alternatives | Experimental | Up to N alts when API returns them | Invented alts |
| 10 | Explore coverage / gaps | Partial | Coverage API families | Empty → imply global |
| 11 | Save place or route | Available | Persists in `meridian.session` | Server account required (must not) |
| 12 | Return / refresh / recover | Available | State restores; route recalculated | Lost state without message |

## Authentication (end-user vs operator)

- Browser uses a **publishable** key (`allowed_origins`) when auth is on — never an operator key in `config.js`.
- Journey tests must create keys via admin token in the integration environment.

## Verification mapping

| Environment | Journey check |
| --- | --- |
| Mock (`e2e/mock_journey.mjs`) | Regression of UI wiring only — **not** product acceptance |
| Integration compose + `e2e/run.mjs` | **Required** for Campaign 04 release gate |
| Operator pilot `:8080` | Manual smoke; never CI against `:55432` pilot DB |

## Disclosure copy (required when Experimental)

Directions must surface that road direction is unknown for TIGER-derived edges and that speeds are road-class estimates (existing renderer/routing warnings). Do not soften this in marketing docs.
