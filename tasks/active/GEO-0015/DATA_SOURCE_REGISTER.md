# GEO-0015 Data Source Register

Authoritative ledger of sources investigated, admitted, quarantined, or rejected during Campaign 05. Every admitted source has a schema-valid manifest in `source-manifests/` passing `python scripts/registry_check.py`.

## Campaign 05 Evaluated Sources (Verified 2026-12-21)

| Dataset ID | Publisher | Region | Licence (Verified) | Redistribution | Acquisition Mechanism | Status | Evidence / Notes |
|---|---|---|---|---|---|---|---|
| `pdok-bestuurlijke-gebieden` | Kadaster (PDOK) | `NL` | `CC-BY-4.0` | Yes (with attribution) | OGC API Features (`CRS84` GeoJSON) | **accepted_with_restrictions** | Live `rel=license` checked 2026-12-21; EU HVD (`landgebied`, `provinciegebied`, `gemeentegebied`) |
| `pdok-bgt` | Kadaster (PDOK) | `NL` | `CC0-1.0` | Yes | OGC API Features (`api_endpoint` added) | **accepted** | Live `rel=license` CC0 1.0 checked 2026-12-21 (`https://api.pdok.nl/kadaster/bgt/ogc/v1`) |
| `usdot-nad` | USDOT BTS | `US` (`DE`, `MD`, participating states) | US Public Domain (`17 U.S.C. § 105` / `CC0-1.0`) | Yes (non-mailing-list notice) | Portal bulk CSV/TXT | **accepted_with_restrictions** | Verified via `catalog.data.gov`; partial state participation; mailing-list restriction recorded |
| `os-opendata-boundary-line` | Ordnance Survey | `GB` | `OGL-UK-3.0` | Yes (with attribution) | Bulk download | Existing (`accepted_with_restrictions`) | Deferred to Tier 1B wave after `NL` |
| `geoscape-g-naf` | Geoscape Australia | `AU` | G-NAF EULA | Conditional (L5) | Bulk download | Existing (`accepted_with_restrictions`) | Deferred pending L5 mail-generation carve-out review |
| `ibge-malhas-territoriais` | IBGE | `BR` | Unconfirmed (L7) | Unknown | Bulk download | Existing (`quarantined`) | Remains quarantined pending L7 |
| `bhuvan-portal-data` | ISRO / NRSC | `IN` | Unclear | Unknown | Portal | Existing (`quarantined`) | Remains quarantined |
