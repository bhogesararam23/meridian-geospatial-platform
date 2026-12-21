# Canonical Geographic Data Completeness Audit (GEO-0015 / Workstream C)

**Date:** 2026-12-21  
**Model baseline:** `meridian/canonical/schema/entity.schema.json`, `meridian/migrations/0001_canonical_core.sql`, `meridian/canonical/geometry.py`.

## 1. Entity-Class Completeness Matrix

| Geographic Class | Canonical Model Support | Lawful Open Source Available | Legally Admissible (`domain:open`) | Normalization Reliable | Stable Identity | Bitemporal Preserved | Provenance Preserved | Search / Render / Distribute | Uncertainty Exposed |
|---|---|---|---|---|---|---|---|---|---|
| **Countries (ADM0)** | Yes (`country`) | Natural Earth, PDOK `landgebied`, geoBoundaries | Yes (PD / CC-BY-4.0 / per-unit) | Yes (CRS84 + antimeridian cut #44) | Yes (ISO-3166 + UUIDv7) | Yes (assertions + geom versions) | Yes | Search + Tiles + `.mrregion` | Disputed borders via lifecycle `disputed` |
| **States / Provinces (ADM1)** | Yes (`first_order_admin`) | TIGER, PDOK `provinciegebied`, OS Boundary-Line | Yes (PD / CC-BY-4.0 / OGL v3) | Yes | Yes (FIPS / CBS / ISO-3166-2) | Yes | Yes | Search + Tiles + `.mrregion` | Boundary vintage & source version |
| **Counties / Districts (ADM2)** | Yes (`boundary` + admin_level) | TIGER, PDOK `gemeentegebied` | Yes | Yes | Yes (FIPS / CBS `gemeentecode`) | Yes | Yes | Search + Tiles | Municipal mergers tracked via `predecessor_id`/`successor_id` |
| **Municipalities** | Yes (`city`/`town`/`boundary`) | PDOK `gemeentegebied`, TIGER places | Yes | Yes | Yes | Yes | Yes | Search + Tiles | Distinction between legal municipality & urban settlement |
| **Settlements** | Yes (`city`/`town`/`village`) | GeoNames, USGS GNIS, OS Open Names | Yes (CC-BY-4.0 / PD / OGL v3) | Yes | Partial (name+coords ER) | Yes | Yes | Search + Tiles | Population vintage & ER confidence tier |
| **Neighbourhoods / Localities** | Yes (`neighbourhood`/`place`) | GeoNames, national registers (partial) | Yes where official | Partial (fuzzy boundaries) | Low without official ID | Yes | Yes | Search (point) | Fuzzy extent explicitly noted |
| **Streets & Roads** | Yes (`road`) | TIGER (US), PDOK BGT/NWB (NL), OS Open Roads (GB) | Yes (non-OSM) | Yes | Partial (TLID / NWB ID) | Yes | Yes | Routing + Tiles | **`oneway=unknown`**, estimated speeds, no live traffic |
| **Addresses** | Partial (`place` + structured attrs; dedicated `address` class deferred until ingest at scale) | USDOT NAD (partial US), PDOK BAG (NL) | Conditional (`usdot-nad` mailing-list notice; BAG CC0) | Yes (point + street/number/postcode) | Yes (NAD UUID / BAG `nummeraanduiding`) | Yes | Yes | Search (only where ingested!) | **Never claim address search in un-ingested regions** (#112) |
| **Buildings** | Yes (`building`) | PDOK BGT/BAG (NL) | Yes (CC0) | Yes (high vertex count) | Yes (BAG `pand` ID) | Yes | Yes | Tiles (high zoom) | `eindRegistratie` retired footprints must be filtered |
| **Points of Interest (POIs)** | Yes (`poi`) | Overture Places (`places` theme permissive) | Partial (per-source audit needed) | Partial (category taxonomy) | Low (high churn) | Yes | Yes | Deferred (#114) | High staleness risk |
| **Public Facilities** | Via `poi`/`building` | Municipal open portals | Varies per municipality | Partial | Partial | Yes | Yes | Not yet indexed | Coverage sparse |
| **Water Features** | Yes (`waterbody`/`waterway`) | USGS NHD (US), PDOK BGT `water` (NL), OS Open Rivers (GB) | Yes (PD / CC0 / OGL v3) | Yes | Yes | Yes | Yes | Tiles + Search | Seasonal/intermittent hydrography |
| **Land-Use / Land-Cover** | Yes (`landuse`) | PDOK BGT `terreinen` (NL), Copernicus CORINE | Yes (CC0 / Copernicus) | Yes | Geometry-based | Yes | Yes | Tiles / Raster | Classification resolution |
| **Transport Infrastructure** | Via `road`/`poi` | National GTFS / rail registers | Varies (GTFS pending #128) | Partial | Partial | Yes | Yes | Not yet in routing | No timetable routing yet (#128) |
| **Natural Features** | Yes (`natural_feature`) | USGS GNIS, GeoNames, Natural Earth | Yes | Yes | Yes (GNIS/GeoNames ID) | Yes | Yes | Search + Tiles | Point-only for many landforms |

## 2. Key Completeness Findings & Honest Boundaries

1. **Address & street-level geography:** Lawful open address sources exist for **Netherlands (PDOK BAG, CC0)** and **participating US states (USDOT NAD, US PD with mailing-list notice)**, now registered in `source-manifests/datasets/usdot-nad.json`. Regions without an admitted address source MUST report `address_coverage: "unavailable"` in coverage APIs.
2. **Administrative hierarchy:** Parent-child relationships use `relationships` (`part_of` / `contains`) with bitemporal `valid_from`/`valid_to`, and boundary restructurings (e.g. Dutch municipal mergers) preserve historical records via `predecessor_id`/`successor_id` and `geometry_versions.superseded_at`.
3. **Geographic identity & non-silent merges:** Entity resolution (`meridian/match/engine.py`) now classifies every pair into 6 explicit tiers (`exact_identity`, `strong_match`, `probable_match`, `ambiguous_match`, `distinct`, `insufficient_evidence`) and **never auto-merges** uncertain matches.
4. **Temporal correctness:** Existing bitemporal assertion and geometry-version tables preserve historical assertions without overwriting prior observations when newer snapshots arrive.
