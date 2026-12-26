# Maryland Wave 2 source preparation (GEO-0015)

**Date:** 2026-12-27  
**Region:** Maryland, United States (`US-MD`)  
**Status:** research and URL declaration only. Maryland is **not** ingested, published, or activated as a release.  
**Worktree branch:** `task/GEO-0015-md-evidence`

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

## 9. Licence-page evidence re-fetch (2026-12-26 UTC / 2026-12-27 local)

This pass re-fetched primary USGS, Census, and USDOT/NAD licence and copyright pages. It does **not** admit any dataset. Cards remain `candidate` / `under_evaluation` / `licence.verification.status=unverified`.

Method:

1. TinyFish `search` then `fetch_content` (`ttl=0`) to read page text.
2. Independent HTTP GET of the same URLs to record status, `Date`, and origin bytes.
3. Successful bodies stored only under gitignored `data/local/geo0015-licence-evidence/`. Nothing from that directory is committed.
4. SHA-256 is of the exact stored bytes. Origin-HTML/PDF hashes and TinyFish-extracted markdown hashes are labelled separately. An empty WAF body is **not** treated as licence evidence.

TinyFish `fetch_content` does not return an HTTP status code. HTTP status below is from the independent GET.

### 9.1 USGS

| URL | TinyFish | HTTP GET | Origin bytes | Origin SHA-256 | TinyFish extract SHA-256 | Usable PD/licence statement in retrieved text? |
| --- | --- | --- | --- | --- | --- | --- |
| `https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits` | ok | `202`, `Content-Length: 0`, `x-amzn-waf-action: challenge`, Date `Sat, 26 Dec 2026 22:29:21 GMT` | 0 | not recorded as licence evidence (empty body) | `4fc31866941bc8baf484f7bfd92e1b4258d77a489bcf0435a317899056a5fd84` (2226 UTF-8 bytes) | Yes, in TinyFish text only: “USGS-authored or produced data and information are considered to be in the U.S. Public Domain,” with a credit request. Origin GET returned no body. |
| `https://www.usgs.gov/data-management/data-licensing` | ok | `202` empty WAF challenge, same Date | 0 | not recorded as licence evidence | `c9476af38b1bad3a0c4b5a45fa08c0c157b7c3777bc105c40d4f638a957fec6a` (10120 bytes) | Yes, agency guidance: federal-employee datasets are U.S. public domain; CC0 when wholly USGS; CC BY or more restrictive when non-federal collaborator restrictions apply. Not a GNIS-specific instrument. |
| `https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map` | ok | `202` empty WAF challenge | 0 | not recorded as licence evidence | `0844737b9444b40079eaf1a376465906ff537e6fbbe57aa6a6371ca1d7ca34da` (21127 bytes) | Yes for The National Map downloads: free and public domain, credit requested. GNIS files are staged on The National Map, but this FAQ is not a GNIS product licence. |
| `https://www.usgs.gov/tools/geographic-names-information-system-gnis` | ok | `202` empty WAF challenge | 0 | not recorded as licence evidence | `7d4edf6b6b4c764e86a3812eec25e3f51045c6af166ffef24fb0f5b1227edad8` (3820 bytes) | No public-domain or licence statement in the retrieved landing-page text. |
| `https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data` | ok | `202` empty WAF challenge | 0 | not recorded as licence evidence | `a6ac6d78db573f939d8ac0bc7f6bae04a52fc93ceba6fba8bb1d40cb313fa41d` (6397 bytes) | No public-domain or licence statement in the retrieved download-page text. |

`curl.exe` retry of the copyrights-and-credits URL at `2026-12-26T22:30:13Z` again returned `HTTP/1.1 202 Accepted`, `Content-Length: 0`, `x-amzn-waf-action: challenge`.

GNIS card lineage still says names are compiled from federal, state, and local authorities. USGS data-licensing text itself says mixed non-federal inputs may need a more restrictive licence. Hashed TinyFish text is therefore incomplete dataset-scoped evidence. `usgs-gnis` stays unverified.

### 9.2 U.S. Census Bureau / TIGER

| URL | TinyFish | HTTP GET | Origin bytes | Origin SHA-256 | TinyFish extract SHA-256 | Usable PD/licence statement? |
| --- | --- | --- | --- | --- | --- | --- |
| `https://www.census.gov/about/policies/quality/copyright.html` | `bot_blocked` | `404` Page not found, Date of this pass `2026-12-26T22:29:21Z` | 17142 error body | `ab7d5a38775a093f42d634bce85708fa839f80ed229230cb1afb66274e88b214` (error page, not a licence) | none | No. Copyright terms were not re-read from this URL. |
| `https://www.census.gov/about/policies.html` | ok | not independently GET-hashed in this table | — | — | not hashed | Policies index lists open government, citation, and quality pages. It does **not** list a copyright page. |
| `https://www.census.gov/about/policies/open-gov.html` | ok | `200`, Date `Sat, 26 Dec 2026 22:29:23 GMT` | 324694 | `77fffaca1f92767e24da97d8dbf3267050237403eefc6ef3ee4fb89145fbb829` | `adbe2f88c31264b7e8b532834c19533fed17b0ef04be7166b6f37b9109f94764` | Open-data reuse language only: Census publishes data “freely available for use and re-use.” Not a TIGER copyright instrument. |
| `https://www.census.gov/about/policies/open-gov/open-data.html` | ok; final URL `https://www.census.gov/topics/research/research-transparency-public-access/open-data.html` | `200`, redirected to that final URL | 334935 | `01cd6d279464164d8fe42579ecdcb45b9d92c37482bc0f5d83ec644313d5e7b2` | `e3abb7e00040d99fc35c58e5be9c43ec1449cb4832cba196716f6b07bbebd143` | Open-data policy language. Not a TIGER copyright instrument. |
| `https://www.census.gov/about/policies/citation.html` | ok | `200` | 369007 | `5d9d30e142fe9301d650852c4b9c6249da637415038d9a6179c5e4dab9f01dc1` | `4cdb45a3b844dbc33e4ab70f012bdc636783b107285e101883143fd5c6b981f3` | Citation guidance, including a TIGER/Line example. No copyright/public-domain grant. |
| `https://www.census.gov/library/reference/code-lists.html` (card `licence_url`) | ok | `200` | 337597 | `1e5cd2e29753646585e19b8260769dc19ba42091a233cf8ed2e962c78ecbc766` | `f238278f7cc128c5a0ed5dbcea180e09b8e9055ab15c6d2442600156eef806f5` | No. Code-list index only. |
| `https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html` | ok | `200` | 350528 | `ca2d0d7ffd1cfcfd24509befeb8b8d702905f7b94f0c30e69f14cc2d2df8699e` | `8d789297b96dd5bdc73a4c82f45cf1f0e8eed7b6f5d48a0539f9e205f8e64c25` | Landing page names 2026 as current vintage. Origin HTML search found no `public domain`, `copyright protection`, or `17 U.S.C` string. |
| `https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2026/TGRSHP2026_TechDoc.pdf` | ok | `200`, `application/pdf`, Date `Sat, 26 Dec 2026 22:29:34 GMT` | 4406328 | `78860d3a65531eebbc01294966b9a05754a9245ffb54c76c983d161ff1299e86` | `db2157b1e5f3240e0521bd0d929f55f7e88c4c12fd554b6938ce5fe9e82221fd` | Yes, dataset technical documentation §1.2, confirmed by local `pypdf` extract of the hashed PDF: “Copyright protection is not available for any work of the United States Government (Title 17 U.S.C., Section 105). Thus, you are free to reproduce census materials as you see fit.” Also restates the TIGER/Line trademark restriction. |

The 2026 technical documentation is the strongest TIGER-scoped statement retrieved. It is still incomplete for verification: the card `licence_url` remains a code-list page; the copyright HTML URL is 404 / bot-blocked; card lineage says some boundaries are derived from state/local sources. `census-tiger-line` stays unverified.

### 9.3 USDOT National Address Database

| URL | TinyFish | HTTP GET | Origin bytes | Origin SHA-256 | TinyFish extract SHA-256 | Usable PD/licence statement? |
| --- | --- | --- | --- | --- | --- | --- |
| `https://www.transportation.gov/mission/open/gis/national-address-database/national-address-database-nad-disclaimer` | ok | `403` Access Denied (Akamai), 497-byte error body | 497 | `6fc11b2f6a70f8ba576b26305403f7ca52a746266875fb1ee22a1c0699cfded7` (error page) | `c8dad1201db53464b74a9f5960585c17eaa7689bbe0b0ec28cf6bd3916c77300` (2024 bytes) | Mixed, TinyFish text only. Page says NAD is open data, not a mailing list, subject to state mailing-list statutes, a federal work under 17 U.S.C. § 105, and “available for re-use without limitation or restriction.” Those clauses conflict with each other. Origin GET did not return the disclaimer body. |
| `https://www.transportation.gov/gis/national-address-database` | ok | `403` | 415 | `1459afca5a5ad656568d48e11ea7346c3d93928e540d560f6552990ba03d6f04` (error page) | `2b25aba3315dcdcd5733f39cf1b38a5774c070354cdb03c4037d10874b2ebe8c` | No licence grant in the retrieved landing text. |
| `https://catalog.data.gov/dataset/national-address-database-nad` | ok | `200` | 173344 | `dcc9bd5e55d0d814e7de58aa009a682ea04961840943ce552e3fae0fb866844c` | `5465d96152fb2694824fd98dc8dfa39d1eb72fd51eea54697c5b1dbabb3c3ef7` | Conflicting catalog fields: `license` = CC0 URL, `rights` = `otherRestrictions`, `accessLevel` = `non-public`. Description compiled date on this catalog record: 1 July 2026. |
| `https://catalog.data.gov/dataset/national-address-database-nad-text-file` | ok | `200` | 145133 | `e2848ad9abb753b079de82a77103ff11a693c88a5cb7f5cc990781d8e4c02787` | `08927f64d055ea85954814bae898dcd5d599939e9107cb5d654645dd0ce8e366` | `accessLevel` = `public`, `rights` = `public`. No CC0/public-domain licence sentence. Compiled 30 September 2026. |
| `https://data.transportation.gov/dataset/National-Address-Database-NAD-Text-File/fc2s-wawr` | ok; TinyFish final URL ended `/about_data` | `200`; GET final URL stayed on the requested dataset URL | 554494 | `1cf7156dec256f4e06321519a212384561561d5f4267721623bf41f46a775c23` | `bce84ec39c0a48c7693b85ea20b638ddc1dbad3557392392fba50eeebb87dd2f` | Portal metadata: `Rights` = `public`, `Restriction Status` = `Public`. Not a copyright licence. |
| `https://www.usa.gov/government-copyright` (card `licence_url`) | ok | `200` | 42279 | `13d69e17818df88c75ac89dde637444b4f5110d57880ac61de01167a15a3fbbd` | `4fbcc43373b9cd19e27c0c0fa921c7acc2998e023868450dd43a5e657c46c00c` | Generic federal-work guidance. Also states that U.S. government-work status does **not** apply to state and local works, which may be copyrighted. Not NAD-scoped. |

NAD remains quarantined as a candidate. Conflicting catalog rights, state/local compilation, mailing-list/state-statute limits, and a 403 on the official disclaimer GET block honest verification.

### 9.4 Card updates on this pass

Hashed evidence notes were appended where the schema already allows `sha256`, `observed_at`, and `notes`. `admission_status` remains `candidate`. Licence verification remains `unverified`. No card moved to `verified`.

### 9.5 Remaining quarantine reasons

- GNIS, TIGER, and NAD are not acquisition-eligible.
- USGS origin licence pages returned WAF `202` empty bodies to scripted GET; TinyFish text is not origin HTML.
- Census copyright URL `.../quality/copyright.html` is TinyFish `bot_blocked` and HTTP `404`.
- TIGER `licence_url` is still a code-list page.
- NAD disclaimer GET was `403`; catalog rights remain conflicting; mixed state/local provenance remains.
- Maryland iMAP / MDOT SHA layers were re-opened in §10 and remain quarantined.
- Owner legal decisions are out of scope.

## 10. Maryland iMAP county-layer re-fetch (2026-12-26 UTC / 2026-12-27 local)

This pass does **not** admit Maryland iMAP data.

| URL | HTTP GET | Origin bytes | Origin SHA-256 | Observed rights text |
| --- | --- | --- | --- | --- |
| `https://opendata.maryland.gov/api/views/gp5q-bbdc.json` | `200`, Date `Sat, 26 Dec 2026 23:41:10 GMT` | 5555 | `8c3825af1e9a6e9a6f58d5a43ae85d3aad9931f079d94fdac92aef01a3ee5ca8` | `license.name` = `Public Domain`. Description also says the data can be freely distributed only if metadata is not modified or deleted, and derived data must acknowledge Maryland. Content dates 2016-02-09 / 2016-06-11. Lineage: political county boundaries plus NHD. |
| `https://opendata.maryland.gov/Boundaries/MD-iMAP-Maryland-Physical-Boundaries-County-Bounda/gp5q-bbdc` | `200` | 551665 | `e2ae1f4360314bd29b7df7c3faf0d864de389648155108060492d58d97ecd314` | TinyFish text shows the same additional licence terms and a `License: Public Domain` field. |
| `https://opendata.maryland.gov/api/views/y8c4-8fr3.json` | `200`, Date `Sat, 26 Dec 2026 23:41:11 GMT` | 16511 | `d7854c1568b45a7c5f683b29c0d671c1f3a45c4819e4b0a4bbe952a00217e31f` | Current political county view. JSON has no `license` / `licenseId` field. Description says county boundaries were developed from USGS topo quads, county submissions, monument points, and Maryland Archive records; listed as 2015 data with a 2024 content date in metadata. |
| `https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits` | `202`, empty body | 0 | empty-body hash `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` is not licence evidence | USGS origin GET remains a WAF challenge. |

Quarantine reasons: conflicting or missing dataset-scoped licence fields, additional distribution conditions, mixed state/federal/local lineage, and stale published vintages. No card was created. No ingest.
