# Maryland Wave 2 source preparation (GEO-0015)

**Date:** 2026-12-27  
**Region:** Maryland, United States (`US-MD`)  
**Status:** research and URL declaration only. Maryland is **not** ingested, published, or activated as a release.  
**Worktree branch:** `task/GEO-0015-maryland`

This note prepares Wave 2 coverage for `US-MD` from official US sources. It does not change admission decisions. Unknown or ambiguous rights stay quarantined.

## 1. Scope and method

Wave 2 is intended to reuse the Delaware adapters for gazetteer names and Census boundaries/roads. Street-address coverage from the USDOT National Address Database is **out of scope for admission** until hashed primary licence evidence exists and is recorded on the card.

Method:

1. Read the current dataset cards `usgs-gnis`, `census-tiger-line`, and `usdot-nad`.
2. Identify current official download URLs from USGS and Census Bureau primary pages.
3. Confirm those URLs with HTTP `HEAD` only. ZIP bodies were not downloaded into Git.
4. Record licence statements from pages actually fetched. Pages that failed to load are marked failed, not inferred.

HTTP checks ran at **2026-12-26T21:36:33Z** (local calendar date 2026-12-27). Response `Date` headers were `Sat, 26 Dec 2026`.

## 2. Current card status (observed)

Older inventory text (`docs/licensing/DATASETS.md`, `docs/research/REGIONAL_EXPANSION_GEO0015.md`) still describes GNIS as `accepted`, TIGER as `accepted_with_restrictions`, and NAD as `accepted_with_restrictions`. The machine-readable cards on this branch do **not** match that older text. Cards win.

| Card | admission_status | evaluation_status | licence.verification.status | Acquisition-eligible? |
| --- | --- | --- | --- | --- |
| `usgs-gnis` | `candidate` | `under_evaluation` | `unverified` | No |
| `census-tiger-line` | `candidate` | `under_evaluation` | `unverified` | No |
| `usdot-nad` | `candidate` | `under_evaluation` | `unverified` | No |

`scripts/registry_check.py` treats only `accepted` and `accepted_with_restrictions` as acquisition-eligible. Declaring a live Maryland URL does not admit a dataset.

Hashed licence-page evidence required for `verified` is absent on all three cards. This Wave 2 pass did **not** flip those fields.

## 3. Sources investigated

### 3.1 USGS GNIS Domestic Names (Maryland)

- Landing / download guidance: [Download GNIS Data](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data) points to The National Map Staged Products Directory, DomesticNames folder.
- USGS Domestic Names page: files are updated every other month; GNIS does **not** include roads.
- Candidate Maryland file (same naming pattern as the already-listed DE/DC/CA zips):  
  `https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_MD_Text.zip`

**HTTP HEAD result (live):**

| Field | Value |
| --- | --- |
| Status | `200` |
| Content-Length | `639366` |
| Content-Type | `binary/octet-stream` |
| Date | `Sat, 26 Dec 2026 21:36:36 GMT` |
| Last-Modified | `Mon, 02 Nov 2026 21:06:37 GMT` |
| ETag | `"754b53d3baba608d2619f41d36d8c930"` |

Control: Delaware zip on the same host also returned `HEAD 200` (`Content-Length` `135747`, Last-Modified `Mon, 02 Nov 2026 19:30:37 GMT`).

The Maryland URL is now declared on `source-manifests/datasets/usgs-gnis.json`. The ZIP was not committed.

Licence evidence on this pass:

- `https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits` returned a body stating that USGS-authored or produced data are considered U.S. Public Domain, with a credit request. That page was fetched as research text only. Its bytes were **not** hashed onto the GNIS card. The card therefore remains `unverified`.
- The card's earlier note that the declared licence URL returned an empty body on 2026-12-22 is unchanged.

### 3.2 Census TIGER/Line (current vintage 2026)

Primary pages:

- [2026 TIGER/Line Shapefiles](https://www.census.gov/geographies/mapping-files/2026/geo/tiger-line-file.html): legal boundaries and names as of 1 January 2026; released 14 October 2026.
- Time-series landing page lists **2026** as the current year.
- Directory: `https://www2.census.gov/geo/tiger/TIGER2026/`

The `census-tiger-line` card still records `current_release.version` as `2025 (annual)` and lists Delaware **TIGER2025** county road zips. Those card fields were left unchanged in this pass. Wave 2 Maryland work should use the **2026** files below unless a later card update records a vintage change.

Maryland FIPS state code is `24`. Census publishes state and county layers as national files, place/county-subdivision as state files, and all-roads as county files.

**National (filter to Maryland after acquisition):**

| Layer | URL | HEAD | Content-Length | Last-Modified | Date |
| --- | --- | --- | --- | --- | --- |
| State | `https://www2.census.gov/geo/tiger/TIGER2026/STATE/tl_2026_us_state.zip` | 200 | 9957057 | Wed, 07 Oct 2026 01:45:57 GMT | Sat, 26 Dec 2026 21:36:37 GMT |
| County | `https://www2.census.gov/geo/tiger/TIGER2026/COUNTY/tl_2026_us_county.zip` | 200 | 83378454 | Wed, 07 Oct 2026 01:45:57 GMT | Sat, 26 Dec 2026 21:36:39 GMT |

**Maryland state-based:**

| Layer | URL | HEAD | Content-Length | Last-Modified | Date |
| --- | --- | --- | --- | --- | --- |
| Place | `https://www2.census.gov/geo/tiger/TIGER2026/PLACE/tl_2026_24_place.zip` | 200 | 2743995 | Tue, 06 Oct 2026 23:34:23 GMT | Sat, 26 Dec 2026 21:36:40 GMT |
| County subdivision | `https://www2.census.gov/geo/tiger/TIGER2026/COUSUB/tl_2026_24_cousub.zip` | 200 | 3179531 | Tue, 06 Oct 2026 23:31:37 GMT | Sat, 26 Dec 2026 21:36:41 GMT |

County subdivision is recorded because Census lists it as a Maryland state file; Wave 2 ingest still needs an explicit extract plan.

**Maryland all-roads (county FIPS). Directory listing of `/TIGER2026/ROADS/` included every file below; each returned HEAD 200, Content-Type `application/zip`, Last-Modified `Tue, 06 Oct 2026 23:34:36 GMT`:**

| County FIPS | URL | Content-Length |
| --- | --- | --- |
| 24001 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24001_roads.zip` | 1714549 |
| 24003 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24003_roads.zip` | 3233198 |
| 24005 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24005_roads.zip` | 4513296 |
| 24009 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24009_roads.zip` | 1487885 |
| 24011 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24011_roads.zip` | 416286 |
| 24013 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24013_roads.zip` | 2134640 |
| 24015 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24015_roads.zip` | 1596815 |
| 24017 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24017_roads.zip` | 2304066 |
| 24019 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24019_roads.zip` | 909356 |
| 24021 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24021_roads.zip` | 2429819 |
| 24023 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24023_roads.zip` | 1430864 |
| 24025 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24025_roads.zip` | 2034542 |
| 24027 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24027_roads.zip` | 2086200 |
| 24029 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24029_roads.zip` | 626655 |
| 24031 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24031_roads.zip` | 2327128 |
| 24033 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24033_roads.zip` | 4606946 |
| 24035 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24035_roads.zip` | 873245 |
| 24037 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24037_roads.zip` | 1296845 |
| 24039 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24039_roads.zip` | 716467 |
| 24041 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24041_roads.zip` | 1065817 |
| 24043 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24043_roads.zip` | 1484332 |
| 24045 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24045_roads.zip` | 1501254 |
| 24047 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24047_roads.zip` | 1233439 |
| 24510 | `https://www2.census.gov/geo/tiger/TIGER2026/ROADS/tl_2026_24510_roads.zip` | 1504929 |

Response `Date` for the road files was `Sat, 26 Dec 2026 21:36:43 GMT` through `21:37:09 GMT`. No statewide shapefile was stored in Git.

Licence evidence on this pass:

- [Open Government at the Census Bureau](https://www.census.gov/about/policies/open-gov.html) states that Census publishes data as open data, freely available for use and re-use. That page is not a dataset-scoped TIGER licence instrument, and it was not hashed onto the card.
- `https://www.census.gov/about/policies/quality/copyright.html` was `bot_blocked` on this fetch. Copyright terms were **not** independently re-read.
- The card remains `unverified`. The declared `licence_url` is still a code-list page.

### 3.3 USDOT National Address Database (quarantined / candidate)

Card `usdot-nad` stays `candidate` / `under_evaluation` / `unverified`.

Live catalog page fetched 2026-12-27: [catalog.data.gov NAD](https://catalog.data.gov/dataset/national-address-database-nad)

Observed metadata:

- `accessLevel`: **`non-public`**
- `rights`: `otherRestrictions`
- `license` field: `https://creativecommons.org/publicdomain/zero/1.0/`
- Catalog description compiled date: 1 July 2026 (`modified` 2026-07-01)

The official NAD disclaimer page ([USDOT NAD Disclaimer](https://www.transportation.gov/mission/open/gis/national-address-database/national-address-database-nad-disclaimer), page text “Last updated: Friday, January 9, 2026”) states both:

- NAD is a federal work not subject to copyright under 17 U.S.C. § 105 and “available for re-use without limitation or restriction”;
- NAD is not intended as a mailing list and is subject to individual state statutes that prohibit mailing-list use;
- NAD is aggregated from state, local, and tribal data; coverage is incomplete.

Those statements conflict with the catalog `accessLevel=non-public` and `rights=otherRestrictions`. Mixed federal/state provenance also blocks treating a generic federal-work claim as hashed dataset-scoped redistribution evidence. No licence-page bytes were hashed onto the NAD card. **Do not admit NAD.**

### 3.4 Maryland state GIS (unclear rights — quarantine)

Maryland iMAP (`https://imap.maryland.gov/`, `https://data.imap.maryland.gov/`) publishes MDOT SHA roadway and related layers. Fetch of both portal home pages returned empty content on 2026-12-27. No hashed, dataset-scoped redistribution licence was obtained. Unknown rights mean quarantine. These layers are not Wave 2 ingest sources.

### 3.5 OSM

OSM-derived data stays in the isolated `osm` domain (ADR-0008; legal review outstanding). This Wave 2 plan does not use OSM for Maryland names, boundaries, roads, or addresses.

## 4. What can be prepared now vs later ingest

**Declared and live, not ingested:**

- GNIS Maryland Domestic Names zip (URL now on the GNIS card).
- TIGER/Line 2026 national state/county files and Maryland place, county-subdivision, and 24 county road zips (URLs verified live; not added to the TIGER card in this pass).

**Not acquisition-eligible today:** GNIS, TIGER, and NAD cards are all `candidate` with unverified licences. Fail-closed acquisition must refuse them until hashed primary licence evidence is recorded and admission is an explicit later decision.

**This pass did not:** download source ZIPs into Git, extract records, write PostGIS rows, build a Maryland search generation, build a Maryland routing graph, or publish a Maryland release.

## 5. Quarantine list

| Item | Why |
| --- | --- |
| `usdot-nad` | Card remains candidate/unverified. Catalog `accessLevel=non-public`. Rights field `otherRestrictions`. Disclaimer mixes 17 U.S.C. § 105 with mailing-list/state-statute limits. No hashed primary licence evidence on the card. |
| Maryland iMAP / MDOT SHA layers | Portal pages did not yield licence text. Redistribution rights unknown. |
| OSM | Separate lineage domain; legal review outstanding. |
| GNIS and TIGER **publication** | Cards remain unverified candidates. Live URLs are not admission. |

## 6. Known limitations

- Maryland is not published or ingested.
- No OSM coverage in this Wave 2 plan.
- NAD is not admitted; Maryland address points are not available from an admitted source.
- TIGER/Line carries no reliable one-way / turn-restriction completeness. Delaware routing already treats direction as `unknown`. The same limitation applies to Maryland TIGER roads.
- GNIS is a name authority, not a road or address source, and not survey-grade for every feature class.
- TIGER geometry is generalized; some boundaries originate from state/local sources.
- Card vintage for TIGER is still recorded as 2025 while Census current shapefiles are 2026.
- USGS copyright page text was observed in this research fetch but not hashed onto the GNIS card.
- Census copyright URL was bot-blocked on this fetch.
- Independent legal review of US federal public-domain claims for these three cards is still outstanding relative to the hashed-evidence rule.

## 7. Next actions (not done here)

1. Hash primary USGS and Census licence pages, record `sha256` on the cards, and only then consider re-admission.
2. After admission, acquire GNIS MD and TIGER 2026 MD extracts into the immutable archive with checksums. Do not commit bulk ZIPs.
3. Keep NAD quarantined until hashed dataset-scoped evidence resolves `non-public` / `otherRestrictions` / state-statute limits.
4. Evaluate Maryland iMAP only after a dataset-scoped licence is fetched and hashed.
5. If a routing graph is later built from TIGER MD, disclose unknown direction; do not claim production turn-by-turn.

## 8. Verification commands (this pass)

```text
python scripts/registry_check.py
python -m unittest tests.test_maryland_wave2_geo0015 -v
python scripts/check_docs.py
```

Record actual results in the task completion report. Do not treat this document as ingest evidence.
