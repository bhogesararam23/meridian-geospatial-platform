# Regional Expansion Research & Selection Report (GEO-0015 / Campaign 05)

**Date:** 2026-12-21  
**Baseline preserved:** Delaware, United States (`US-DE`, see `docs/product/MVP_REGION.md`).  
**Method:** Primary-source verification of official national/regional mapping agencies, open-data portals, licence texts, acquisition APIs, and legal-register gates (`docs/data/DATA_AND_LICENSING_POLICY.md` L1–L12).

## 1. Selection Rubric (Fail-Closed Legal Gate)

Each candidate region is evaluated across 7 dimensions (0–5 each, max 35) **after** passing a hard **Legal & Redistribution Gate**:

1. **Legal & Redistribution Gate (Hard Pass/Fail — overrides numeric score):**
   - Core administrative/place/geographic datasets must carry explicit, verified redistribution and commercial-use rights (`CC0`, `PD`, `CC-BY-4.0`, `OGL-UK-3.0`, `Etalab-2.0`, `DL-DE-BY-2.0`).
   - Any region whose primary authoritative layers depend on OSM (`domain:osm`, L1–L4) or unresolved legal-register items (L5–L12) **cannot** be selected as the next open-product expansion region.
2. **Dimensions (0–5 each):**
   - **D1 Admin Boundaries** (official multi-level ADM0–ADM2/3 availability & accuracy)
   - **D2 Places & Gazetteer** (official settlements, localities, multilingual/alt names)
   - **D3 Roads & Transport** (non-OSM open road network, directionality/class quality)
   - **D4 Addresses & Buildings** (lawful open address points / building footprints)
   - **D5 Hydrography, Landcover & Terrain** (water, topography, DEM)
   - **D6 Acquisition & Standards** (OGC API Features / direct bulk HTTPS, anonymous access, CRS84, update cadence)
   - **D7 Maintenance & Normalization Cost** (5 = lowest long-term maintenance burden)

## 2. Global Candidate Evaluation (All 9 Macro-Regions)

| Macro-Region | Candidate | Legal Gate | D1 Admin | D2 Places | D3 Roads | D4 Addr/Bldg | D5 Hydro/Env | D6 Acq/API | D7 Maint | Score (/35) | Disposition |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **United States** | Delaware (`US-DE`) | PASS (PD) | 5 | 4 | 4 (`oneway=unknown`) | 3 (NAD partial) | 4 (NHD) | 4 | 4 | 28 | **Baseline MVP (preserved)** |
| **Europe** | **Netherlands (`NL`)** | **PASS (CC0 / CC-BY-4.0)** | **5** | **4** | **4 (BGT/NWB)** | **5 (BAG/BGT)** | **5 (BGT)** | **5 (OGC API)** | **5** | **33** | **SELECTED (Primary Next Region)** |
| **United States** | **Maryland (`US-MD`)** | **PASS (PD + NAD restriction)** | **5** | **4** | **4 (TIGER)** | **4 (NAD)** | **4 (NHD)** | **4** | **5** | **30** | **SELECTED (Contiguous US Wave 2)** |
| **Europe** | United Kingdom (`GB`) | PASS (OGL v3) | 5 | 5 | 4 (OS Open Roads) | 2 (postcodes only) | 4 (OS Open Rivers) | 3 (bulk zip/GML) | 3 | 26 | **Deferred (Tier 1B — post-NL)** |
| **Oceania** | Australia (`AU`) | CONDITIONAL (L5 G-NAF) | 5 | 4 | 2 | 4 (G-NAF carve-out) | 4 (DEA CC-BY) | 4 | 3 | 26 | **Deferred (L5 mail-gen carve-out)** |
| **East Asia** | Japan (`JP`) | BLOCKED (L6 GSI) | 4 | 4 | 2 | 2 | 4 (GSI DEM) | 3 | 3 | 22 | **Deferred (L6 survey application)** |
| **Southeast Asia** | Singapore (`SG`) | CONDITIONAL (SG-ODL-1.0) | 4 | 4 | 2 | 3 | 3 | 4 | 4 | 24 | **Deferred (licence-text review)** |
| **India** | India (`IN`) | FAIL (SOI/Bhuvan unclear) | 2 | 3 | 2 (PMGSY rural) | 1 | 2 | 2 | 2 | 14 | **Rejected / Quarantined** |
| **South America** | Brazil (`BR`) | FAIL (L7 IBGE unclear) | 4 | 3 | 1 | 1 | 3 | 3 | 3 | 18 | **Rejected / Quarantined (L7)** |
| **Africa** | South Africa (`ZA`) / HDX | FAIL (CD:NGI / L9 IGO) | 3 | 3 | 1 | 1 | 3 (DEA Africa) | 2 | 2 | 15 | **Rejected / Quarantined (L9)** |
| **Middle East & Central Asia** | UAE / Kazakhstan | FAIL (no open NMA licence) | 1 | 2 | 0 | 0 | 2 | 1 | 1 | 7 | **Rejected (open-data gap)** |

## 3. Primary-Source Evidence for Selected & Key Candidates

### 3.1 Netherlands (`NL`) — Selected Primary Next Region
- **Authority:** Kadaster (Dutch Cadastre) via **PDOK** (`https://api.pdok.nl`), designated EU High-Value Datasets (HVD).
- **Verified live endpoints (checked 2026-12-21):**
  - **BRK Bestuurlijke Gebieden (OGC API Features):** `https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1?f=json`
    - Collections: `landgebied` (ADM0), `provinciegebied` (12 provinces, ADM1), `gemeentegebied` (municipalities, ADM2).
    - Verified live licence link: **CC BY 4.0** (`https://creativecommons.org/licenses/by/4.0/deed.nl`).
    - CRS: Native `CRS84` (lon/lat) + `EPSG:28992` + `EPSG:3857`. Updated `2026-01-28T15:21:41Z`. Anonymous (`auth_required: none`).
  - **BGT (Basisregistratie Grootschalige Topografie, OGC API Features):** `https://api.pdok.nl/kadaster/bgt/ogc/v1?f=json`
    - Layers: buildings (`gebouwen`), roads (`wegen`), water (`water`), rail (`spoorlijnen`), landcover (`terreinen`).
    - Verified live licence link: **CC0 1.0** (`http://creativecommons.org/publicdomain/zero/1.0/deed.nl`). Anonymous.
- **Database rights (L12):** EU sui generis database rights are explicitly waived under CC0 1.0 (BGT) and explicitly licensed under CC BY 4.0 (BRK Bestuurlijke Gebieden).
- **Known limitations:** Attribution mandatory for BRK (`CC-BY-4.0`); BGT contains retired/historical records (`eindRegistratie`) that must be filtered or represented bitemporally; road directionality/turn-restriction completeness for routing requires separate NWB evaluation before claiming production routing.

### 3.2 Maryland (`US-MD`) — Selected Contiguous US Wave 2
- **Authority:** US Census Bureau (TIGER/Line, US Public Domain), USGS (GNIS & NHD, US Public Domain), US DOT Bureau of Transportation Statistics (**National Address Database — NAD**, Public Domain 17 U.S.C. 105).
- **Verified restriction:** USDOT NAD carries an explicit publisher notice (*"not intended for use as a mailing list; subject to individual state statutes"*), registered as `accepted_with_restrictions`.
- **Rationale:** Directly borders Delaware (`US-DE`), reuses existing TIGER/GNIS adapters, and introduces real lawful address-point coverage (`usdot-nad`) without inventing addresses where unavailable.

### 3.3 Rejected & Deferred Regions (Honest Disposition)
- **United Kingdom (`GB`):** Legally clean under OGL v3 (Boundary-Line, OS Open Names, OS Open Roads, OS Open Rivers; bi-annual refresh), but lacks OGC API Features anonymous bulk feeds and lacks open street-address points (Code-Point Open is postcode centroids only). Deferred to follow-on wave.
- **Australia (`AU`):** Geoscape G-NAF has a mail-generation carve-out (legal register **L5**); ABS ASGS boundaries are CC BY 4.0. Deferred pending L5 counsel.
- **Japan (`JP`):** GSI Japan PDL 1.0 has fundamental-survey application ambiguity (legal register **L6**). Deferred.
- **Singapore (`SG`):** `data.gov.sg` uses Singapore Open Data Licence v1.0; requires full clause audit before admitting to `domain:open`. Deferred.
- **India (`IN`):** Survey of India / Bhuvan portals lack clear commercial redistribution licences; `data.gov.in` GODL applies unevenly per dataset. Quarantined.
- **Brazil (`BR`):** IBGE malhas territoriais lack confirmed explicit reuse terms (legal register **L7**). Quarantined.
- **Africa (`ZA` / OCHA HDX):** CD:NGI custom portal terms are unclear (quarantined); OCHA COD-AB CC-BY-3.0-IGO carries non-endorsement clauses (legal register **L9**).
- **Middle East & Central Asia:** No verified anonymous, redistributable national mapping agency open-data feed found. Rejected for open-product expansion until lawful sources exist.
