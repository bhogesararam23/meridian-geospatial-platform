# Geographic data licensing inventory

**Purpose:** Point at the machine-readable source cards and state the rules the code enforces. This is not a new legal opinion.

**Last verified:** 2026-12-13. GNIS, TIGER, and NAD admission rows corrected 2026-12-27 to match the cards; those datasets were not re-admitted.

**Source of truth:** `source-manifests/datasets/*.json`. If this table and a card disagree, the card wins until the card is corrected.

The software licence gap in [SOFTWARE.md](SOFTWARE.md) does not apply to these datasets, and these dataset licences do not license the software.

## Rules the code enforces

`ReleaseService._check_gates_sql` refuses a release that mixes the `osm` domain with any other domain, that contains `unclassified`, or that contains `restricted` unless `allow_restricted` is set. Quarantined geometries and failed quality assessments block publication. OSM planet and Overture buildings stay in the `osm` domain and are `admission_status: quarantined` in their cards. `scripts/registry_check.py` rejects an `osm` card that does not set `evaluation_only` to true, matching `meridian/acquire/policy.py`, which never treats `osm` as acquirable.

Admission status on a card is the registry decision. It is not permission to copy the dataset into this Git repository. Bulk archives stay out of Git (`AGENTS.md`, `README.md`).

## Cards on 2026-12-13

| Dataset | Domain | Admission | Licence name on the card | SPDX on the card |
| --- | --- | --- | --- | --- |
| `geonames` | open | accepted | CC BY 4.0 | CC-BY-4.0 |
| `natural-earth-10m-cultural` | open | accepted | Public Domain | CC0-1.0 |
| `usgs-gnis` | open | candidate | Public Domain (US federal work) | CC0-1.0 |
| `os-opendata-boundary-line` | open | accepted | Open Government Licence v3.0 | OGL-UK-3.0 |
| `pdok-bgt` | open | accepted | CC0 1.0 | CC0-1.0 |
| `bkg-basemap-de` | open | accepted | dl-de/by-2.0 | none |
| `pmgsy-rural-connectivity` | open | accepted | GODL-India | LicenseRef-GODL-India |
| `sentinel-2-cogs` | open | accepted | Copernicus Sentinel legal notice | none |
| `worldpop-global2` | open | accepted | CC BY 4.0 | CC-BY-4.0 |
| `cop-dem-glo-30` | open | accepted | Copernicus DEM licence | none |
| `census-tiger-line` | open | candidate | Card says public domain, CC0-equivalent | CC0-1.0 |
| `whosonfirst-places` | open | accepted_with_restrictions | CC0 1.0 | CC0-1.0 |
| `nasadem` | open | accepted_with_restrictions | NASA/USGS LP DAAC terms | none |
| `gsi-japan-demtile` | open | accepted_with_restrictions | PDL 1.0 | none |
| `gebco-2026-grid` | open | accepted_with_restrictions | GEBCO public-domain terms | none |
| `overture-places` | open | accepted_with_restrictions | Mixed CDLA / Apache-2.0 / CC0 | none |
| `geoscape-g-naf` | open | accepted_with_restrictions | G-NAF EULA, CC BY 4.0 baseline | CC-BY-4.0 |
| `geoboundaries` | unclassified | candidate | Varies per unit | none |
| `ibge-malhas-territoriais` | unclassified | candidate | Card says terms not yet located | none |
| `usdot-nad` | open | candidate | U.S. Federal Public Domain (17 U.S.C. § 105) with publisher usage notice | CC0-1.0 |
| `hdx-cod-ab-global` | unclassified | candidate | CC BY 3.0 IGO as stated by HDX | CC-BY-3.0-IGO |
| `osm-planet` | osm | quarantined | ODbL 1.0 | ODbL-1.0 |
| `overture-buildings` | osm | quarantined | ODbL, contains OSM-derived data | ODbL-1.0 |
| `gadm-boundaries` | restricted | rejected | Academic and non-commercial only | none |
| `bhuvan-portal-data` | restricted | rejected | Bhuvan / NRSC terms | none |

## Notes that are not new permissions

- 2026-12-27 correction: `usgs-gnis`, `census-tiger-line`, and `usdot-nad` cards are `candidate` with `licence.verification.status` `unverified`. Older rows that listed GNIS as `accepted` and TIGER as `accepted_with_restrictions` did not match the cards. Cards win. This correction does not admit those datasets.
- `census-tiger-line` sets `spdx_id` to `CC0-1.0` and `licence_url` to `https://www.census.gov/library/reference/code-lists.html`. That URL is a code-list page, not a Census copyright instrument. A 2026-12-27 re-fetch found the previously cited copyright URL `https://www.census.gov/about/policies/quality/copyright.html` TinyFish `bot_blocked` and HTTP `404`. Treat the SPDX id as the registry's label.
- `ibge-malhas-territoriais` says the terms were not located. It stays `candidate` and `unclassified`. Do not publish it.
- `gadm-boundaries` and `bhuvan-portal-data` are `rejected`. Do not ingest them to fill coverage.
- `osm-planet` attribution on the card is `© OpenStreetMap contributors`. Quarantine means it is not mixed into an open-domain release.

## Local pilot data

The local database `meridian` holds a GeoNames and GNIS Delaware pilot plus Delaware TIGER roads. Those rows are derived data under the cards above. They are not a public data dump in this Git repository. The PMTiles files under `data/artifacts/` are local build products and are not the software licence's subject.
