# PDOK BGT CRS probe and BAG rights quarantine (GEO-0015)

**Date:** 2026-12-27  
**Worktree branch:** `task/GEO-0015-bgt-crs`  
**Status:** research + acquisition hardening. BGT was **not** ingested. BAG was **not** admitted.

This note records live HTTP observations. Prior probe notes were re-checked; they are not treated as current evidence.

## 1. Method

1. GET PDOK OGC landing, collections, `pand` collection metadata, and `items` with `limit=1` or `limit=2`.
2. Repeat BGT `pand` items with explicit `crs` values.
3. Hash selected response bodies with SHA-256. Sample GeoJSON was not committed.
4. Investigate official BAG distribution pages. Do not create an accepted BAG card while rights stay ambiguous.

HTTP `Date` headers were `Sat, 26 Dec 2026` (UTC). Local calendar date is 2026-12-27.

No connection was made to Postgres `55432` / `meridian` or `meridian_nl_e2e`.

## 2. BGT live probe

| Request | Result |
| --- | --- |
| `https://api.pdok.nl/kadaster/bgt/ogc/v1?f=json` | HTTP 200. Title `Basisregistratie Grootschalige Topografie`. `rel=license` title `CC0 1.0`, href `http://creativecommons.org/publicdomain/zero/1.0/deed.nl`. Body SHA-256 `8e9e03c5d9c4bc179ab932b179905ab23718d493f6748fe919584e28908f2f5d`. |
| `https://api.pdok.nl/kadaster/bgt/ogc/v1/collections?f=json` | HTTP 200. **49** collections, including `pand`. |
| `https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/pand?f=json` | HTTP 200. `storageCrs` = `http://www.opengis.net/def/crs/EPSG/0/28992`. Advertised `crs`: CRS84, EPSG:28992, EPSG:3857, EPSG:4258. Extent CRS is CRS84. Body SHA-256 `4b4e483f319462620933be63c7787fce575bb9def309f7d2e7dd1e1be32a4d3e`. |
| `.../collections/pand/items?f=json&limit=1` | HTTP 200. `Content-Crs: <http://www.opengis.net/def/crs/OGC/1.3/CRS84>`. First coordinates ≈ `(5.42284, 51.30479)` lon/lat. GeoJSON `crs` member absent. Feature id `896f9972-4800-5c64-a356-40fd5ff5807c`, `lokaal_id` `G0858.0000b367299f47c9b4b5235d3dd44937`, `bag_pnd` `0858100000004395`. |
| `.../items?f=json&limit=2` | HTTP 200. Two `pand` features, both CRS84 lon/lat, same property keys. |
| `.../items?...&crs=http://www.opengis.net/def/crs/OGC/1.3/CRS84` | HTTP 200. Same lon/lat sample as the default request. |
| `.../items?...&crs=CRS84` | HTTP 400. Allowed values are the full OGC/EPSG URIs only. |
| `.../items?...&crs=http://www.opengis.net/def/crs/EPSG/0/4326` | HTTP 400. EPSG:4326 is not advertised. |
| `.../items?...&crs=http://www.opengis.net/def/crs/EPSG/0/28992` | HTTP 200. `Content-Crs` EPSG:28992. First coordinates `(157485.357, 368392.382)` RD metres. GeoJSON `crs` member still absent. |
| `https://creativecommons.org/publicdomain/zero/1.0/` | HTTP 200. SHA-256 `4b4d86b412bb3ce57a35cc025ed999a2c6ee03f6ad9abdb46326cabd1e9a3295` (matches the existing BGT card hash). |
| `https://creativecommons.org/publicdomain/zero/1.0/deed.nl` | HTTP 200. SHA-256 `236411c101fdcc52b1b5eff8fc2127f29a8d1fecd2ce4a152a63c3d3220b8df4`. |
| Card landing `https://www.pdok.nl/introductie/-/article/basisregistratie-kadaster-bgt-` | HTTP **404**. Not used as current licence evidence. |

Conformance includes `http://www.opengis.net/spec/ogcapi-features-2/1.0/conf/crs`.

**CRS conclusion:** native storage is EPSG:28992, but default OGC GeoJSON items are CRS84 lon/lat. Returned coordinates **can** be projected if the request asks for EPSG:28992. Because GeoJSON extraction defaults a missing `crs` member to OGC:CRS84, acquisition must pin the CRS84 URI and refuse metre coordinates.

The BGT card `coverage.crs` / `crs_axis_order` notes were updated to record OGC default CRS84 lon/lat and native `storageCrs` EPSG:28992. `evaluation_status` remains `verified` on the existing CC0 evidence plus the live `rel=license` re-check. BGT remains un-ingested.

Live `pand` property keys observed: `bag_pnd`, `bronhouder`, `creation_date`, `eind_registratie`, `in_onderzoek`, `in_onderzoek_leeg`, `lokaal_id`, `lv_publicatiedatum`, `plus_status`, `plus_status_codespace`, `plus_status_leeg`, `relatieve_hoogteligging`, `status`, `status_codespace`, `status_leeg`, `termination_date`, `termination_date_leeg`, `tijdstip_registratie`, `version`. A draft mapping is in `mappings/pdok-bgt-pand.mapping.json`. It is not wired into ingest and does not promote entities. Nationwide BGT volume is out of scope.

## 3. BAG investigation — quarantined, not admitted

Official live endpoints and pages:

| Source | Observation |
| --- | --- |
| `https://api.pdok.nl/kadaster/bag/ogc/v2?f=json` | HTTP 200. Title `Basisregistratie Adressen en Gebouwen`. `rel=license` title **Public Domain Mark 1.0**, href `https://creativecommons.org/publicdomain/mark/1.0/deed.nl`. Body SHA-256 `51e2c4115fb22d236511dcad01aef7d2e3a51152745edefacf6497dfa2ecb4fe`. Publisher field on the HTML API page: Kadaster (LV-BAG). |
| `https://api.pdok.nl/kadaster/bag/ogc/v2/collections?f=json` | HTTP 200. Collections: `adres`, `ligplaats`, `pand`, `standplaats`, `verblijfsobject`, `woonplaats`. `adres` `storageCrs` EPSG:28992; advertised CRS includes CRS84. |
| `https://api.pdok.nl/kadaster/bag/ogc/v2/collections/pand?f=json` | `storageCrs` EPSG:28992. SHA-256 `ca8c39bd00885a48dabb3cfcb72825cd87ddf5b9a9db7e47174fdca6de34ab5e`. |
| `.../collections/pand/items?f=json&limit=1` | HTTP 200. `Content-Crs` CRS84. First coordinate ≈ `(6.87372, 53.31879)`. Not ingested. |
| `https://www.kadaster.nl/zakelijk/producten/adressen-en-gebouwen/bag-ogc-api-s` | HTTP 200. Page states BAG data are open data and that use is under **Creative Commons Public Domain Mark v1.0**. SHA-256 `66c5f183e946de12d01b487935adfb769422e16c8ee0966cb2a9973edcb2afeb`. The HTML body is not stored in Git. |
| `https://creativecommons.org/publicdomain/mark/1.0/deed.nl` | HTTP 200. SHA-256 `045e0307aa7ed2c1442a5a38d6c6b97f2ff2310d1dd2518e7cd41de4738fd84c`. |
| `https://creativecommons.org/publicdomain/mark/1.0/` | HTTP 200. SHA-256 `fbab8e7adc39b5786deae5d6b8550f57bada3edf0e2253bbd1a1d36e80dba4cd`. |
| `https://api.pdok.nl/kadaster/bag/ogc/v1?f=json` | HTTP 404. |
| `https://api.pdok.nl/lv/bag/ogc/v1?f=json` | HTTP 404. |

PDM 1.0 is a public-domain **mark**, not a CC0 waiver. The PDM deed states that the work may not be free of copyright restrictions in every jurisdiction and that privacy or other rights may still apply. BAG includes address data. EU sui generis database-right status (policy L12) is not expressly waived on the pages read. Some Meridian prose previously described BAG as CC0; that claim is **not** supported by the live PDOK `rel=license` link or the Kadaster BAG OGC API page.

**Disposition:** BAG redistribution rights are ambiguous for an independently licensed product. No BAG dataset card was created. No BAG ingest.

## 4. What remains blocked

- BGT ingest, mapping promotion, and nationwide extract.
- BAG admission until a rights review classifies PDM 1.0 + database/privacy questions.
- Card landing-page URL for BGT is stale (404); OGC landing remains live.
- Independent legal review L1–L12 is unchanged.
