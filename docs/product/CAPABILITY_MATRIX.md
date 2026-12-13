# Product capability matrix

**Version:** 1.0.0  
**As of:** 2026-12-14 / `main` @ `74180af`  
**Principle:** The map is the product. Experimental behaviour must not be labeled production.

Status vocabulary (use exactly these words in UI and docs):

| Status | Meaning |
| --- | --- |
| **Available** | Implemented, wired through the gateway, and verified for the MVP region against real or CI fixture evidence cited below. |
| **Partial** | Works with known gaps; UI must disclose the gap. |
| **Experimental** | Reachable in the UI or API but based on disclosed assumptions (e.g. unknown road direction). |
| **Unavailable** | Not offered for this region / release. |
| **Not verified** | Code exists; no current evidence it works on the chosen stack. |

## Capability × MVP region (Delaware product scope)

| Capability | Status | Evidence / notes |
| --- | --- | --- |
| Open map shell | Available | `renderer/`; GEO-0012 |
| Pan / zoom | Available | WebGL2 renderer |
| Basemap tiles (when tileset published) | Partial | Pilot archive ADR-0016 path exists; CI fixture must publish a tiny tileset. Spool not activated. |
| Search (forward) | Partial | Gateway `/v1/search`; pilot/regional indexes exist; journey verified mainly via mock |
| Autocomplete | Partial | Same; needs real-stack e2e |
| Place card from returned fields | Available | Renderer builds card only from API fields |
| Provenance / source disclosure on place | Partial | Coverage + technical details; full assertion provenance UI incomplete |
| Coverage summary | Partial | `/v1/data/coverage`; empty families = unpublished |
| Directions (car/bike/walk estimates) | Experimental | Delaware TIGER graph measured; **all edges `oneway=unknown`** — exploratory both-ways |
| Alternative routes | Experimental | Engine returns alts on DE pilot; same directionality caveat |
| Live traffic | Unavailable | No admitted feed |
| Worldwide navigation | Unavailable | No claim |
| Saved places / routes (browser) | Available | `meridian.session` v1; recalculated on open |
| Share links without API key | Available | Session share params only |
| Admin / key issuance | Available | `X-Admin-Token` / CLI (operator, not end-user) |
| Raster NDVI layers | Not verified | Code path exists; not part of MVP UX |
| Offline packages | Not verified | Research/opt-in |

## Capability × other published regions (CH / JP / NZ packages)

| Capability | Status | Notes |
| --- | --- | --- |
| Search / region package download | Partial | Region registry + `.mrregion` measured in M9 |
| Lawful road directions | Unavailable | No admitted non-TIGER road source for these countries |
| Tiles | Not verified | Depends on whether a tileset for that AOI is published locally |

## Non-goals for capability v1

- Accounts, billing, hosted SaaS.
- OSM roads in the open product (evaluation_only until legal gate).
- Implying independently verified search quality from source-derived goldens (#52).
