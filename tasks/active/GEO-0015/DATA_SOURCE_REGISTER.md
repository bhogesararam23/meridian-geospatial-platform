# GEO-0015 Data Source Register

Authoritative ledger of sources investigated, admitted, quarantined, or rejected during Campaign 05. Every admitted source has a schema-valid manifest in `source-manifests/` passing `python scripts/registry_check.py`.

## Campaign 05 Evaluated Sources (Verified 2026-12-21)

| Dataset ID | Publisher | Region | Licence (Verified) | Redistribution | Acquisition Mechanism | Status | Evidence / Notes |
|---|---|---|---|---|---|---|---|
| `pdok-bestuurlijke-gebieden` | Kadaster (PDOK) | `NL` | `CC-BY-4.0` | Yes (with attribution) | OGC API Features (`CRS84` GeoJSON) | **accepted_with_restrictions** | Live `rel=license` checked 2026-12-21; EU HVD (`landgebied`, `provinciegebied`, `gemeentegebied`) |
| `pdok-bgt` | Kadaster (PDOK) | `NL` | `CC0-1.0` | Yes | OGC API Features (`api_endpoint` added) | **accepted** | Live `rel=license` CC0 1.0 checked 2026-12-21. Bounded `pand` bbox ingest 2026-12-27: 80 buildings. Nationwide BGT not ingested. |
| `usdot-nad` | USDOT BTS | `US` (`DE`, `MD`, participating states) | Card SPDX `CC0-1.0`; 2026-12-27 licence pages conflicting / unverified | Not admitted | Portal bulk CSV/TXT | **candidate** | Rights remain unverified; no ingest. See `docs/research/MARYLAND_WAVE2_GEO0015.md` §9. |
| `geonames` | GeoNames | `NL` + `GR` + `JP` + `EG` + `UA` + `SA` + `KR` + `IL` country dumps + admin code tables + `alternateNamesV2.zip` | `CC-BY-4.0` | Yes (attribution) | Direct dump | **accepted** | Live `NL.zip`, `GR.zip`, `JP.zip`, `EG.zip`, `UA.zip`, `SA.zip`, `KR.zip`, and `IL.zip` ingested 2026-12-27/28. Ingested `KR.zip` later checked `changed`. `TH.zip` and `TW.zip` ingests are running and unscored; `VN.zip` is declared and not ingested. `alternateNamesV2.zip` acquired sha256 `7b41ecd967a0d46a5edd69c6e45e8c90e75f2fdd1f71b44b06ae035f67a78daf`, 205243476 bytes; not merged into the JP index. Dumps not stored in Git |
| `usgs-gnis` | USGS | `US-MD` Wave 2 | Card public domain; verification `unverified` | Not admitted | Direct download declared | **candidate** | Origin licence GET WAF 202 empty; no ingest |
| `census-tiger-line` | US Census | `US-MD` Wave 2 | Card CC0-equivalent; verification `unverified` | Not admitted | Direct download declared | **candidate** | Copyright URL 404 / bot-blocked; no ingest |
| Maryland iMAP county boundaries | MD iMAP / MDOT SHA | `US-MD` | Socrata `gp5q-bbdc` license `Public Domain` plus additional metadata/attribution terms; current political view `y8c4-8fr3` has no licence field | Not admitted | Open-data / ArcGIS FeatureServer | **quarantined** | 2026-12-27 hashed GET; mixed county/USGS/NHD lineage; vintage stale; no ingest |
| `os-opendata-boundary-line` | Ordnance Survey | `GB` | `OGL-UK-3.0` | Yes (with attribution) | Bulk download | Existing (`accepted_with_restrictions`) | Deferred to Tier 1B wave after `NL` |
| `geoscape-g-naf` | Geoscape Australia | `AU` | G-NAF EULA | Conditional (L5) | Bulk download | Existing (`accepted_with_restrictions`) | Deferred pending L5 mail-generation carve-out review |
| `ibge-malhas-territoriais` | IBGE | `BR` | Unconfirmed (L7) | Unknown | Bulk download | Existing (`quarantined`) | Remains quarantined pending L7 |
| `bhuvan-portal-data` | ISRO / NRSC | `IN` | Unclear | Unknown | Portal | Existing (`quarantined`) | Remains quarantined |
