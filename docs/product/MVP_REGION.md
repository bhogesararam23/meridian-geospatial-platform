# MVP region definition

**Version:** 1.2.0  
**Decision date:** 2026-12-14 (v1.0.0); v1.1.0 adds the CI fixture contract (#62); v1.2.0 adds the live nginx burst contract (#145)  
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

### CI integration fixture contract (v1.1.0, #62)

The fixture actually loaded by `live-stack` CI is `fixtures/integration/`
(`c04-integration-places-v1`, CC0-1.0 hand-authored test geometry near
Wilmington, DE — not a government extract). Measurable contract:

| Measure | Fixture value | CI assertion |
| --- | --- | --- |
| Entities | **5** places (`manifest.expected_place_count`) | `integration_load_fixture.py` output `entities == 5` |
| Entity classes | `city` ×4, `neighbourhood` ×1 (source placetype `locality` maps to canonical `city` — the DB rejects the GeoNames code `locality`) | seeded by loader; no road/raster entities |
| Zoom range | n/a — no tileset activated | `/v1/tiles` returns `tilesets: []` (honest unpublished) |
| Routing | **No graph loaded** — 0 nodes / 0 edges | `POST /v1/routing/route` must return **503** `{"detail":"no active routing graph generation"}` (service code `no_active_graph` is flattened to `detail` at the HTTP boundary), never a fabricated route; TIGER direction stays `unknown` → exploratory wherever a graph exists |
| Search | 1 active generation over the 5-entity release | `/v1/search?q=Wilmington` returns `Fixture Wilmington Center`; coverage reports `search.status=active`, `documents>0` |
| Search latency | p95 budget **< 5000 ms** over 15 fixture queries (`e2e/live_journey.mjs`) | guards pathological regressions only; not a product SLO |
| Coverage honesty | `vector_tiles=[]`, `raster_tiles=[]`, `routing=null` | `/v1/data/coverage` must report empty families, not omit or invent them |
| Auth | publishable key, scopes `map/search/geocode/routing/data:read` | unauthenticated `/v1/search` → 401 |
| Rate-limit front door | nginx `meridian_tiles` zone (100 req/s, burst 300) in front of the gateway | 200 `Range` requests on `/v1/tiles/...` issued within 2 s are all answered without 429/503; an invalid-key burst is still throttled with gateway 429 (`e2e/live_burst.mjs`, #145) |

Not covered by this fixture (explicitly out of scope for the CI journey):
vector tiles (no tileset is activated; the #145 burst probes
`/v1/tiles/...` only for rate-limit behaviour and expects the honest
404), raster/DEM, an active routing graph, turn restrictions,
direction-of-travel data, and the browser journey `e2e/run.mjs` (still
requires the pilot-scale stack). The Delaware MVP product region above
remains the *product* claim; the fixture is a *test* harness and must
never be described as coverage.
