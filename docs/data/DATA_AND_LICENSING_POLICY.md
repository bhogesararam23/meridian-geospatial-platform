# Data Acquisition, Provenance, and Licensing Policy

**Status:** Proposed baseline (GEO-0001). This document is an engineering policy, **not legal advice**. Every publication boundary marked ⚖ requires specialist legal review before production redistribution.
**Research basis:** source/licensing memo (research track D), access date 2026-12-02; primary sources cited per section.

## 1. Source classes

`official` · `independent_gis` · `research` · `community` · `derived` · `remote_sensing`. Each source carries a class plus creator identity — class is descriptive, not a licence shortcut.

## 2. Licence landscape (verified summary)

| Licence | Derivative DB | Redistribution | Commercial | Share-alike | Attribution | Meridian posture |
|---|---|---|---|---|---|---|
| ODbL 1.0 (OSM) | Permitted | Conditional (offer derivative DB, machine-readable alterations) | Yes | Database layer only | Required | **Isolated domain** (§6) |
| CC BY 4.0 (GeoNames, Esri Community Maps, Google Open Buildings, DEA Map; other products need per-product verification) | Permitted | Permitted | Yes | None | Required | Preferred ingest class |
| CC0 / public domain (US federal §105, Natural Earth, TIGER/Line data, PDOK BGT/DTB, Zenodo CC0 deposits where chosen) | Permitted | Permitted | Yes | None | Not required (credit requested for USGS/US) | Cleanest inputs; verify upstream rights |
| CC BY-SA (PDOK non-CC0 sets, OSM docs/pre-2012 data) | Permitted | Permitted | Yes | Yes (adaptations) | Required | Isolate in `domain:sharealike` ⚖ |
| OGL v3 / Licence Ouverte / dl-de/by-2-0 / GODL-India | Permitted | Permitted | Yes | None | Required | Acceptable; store licence text snapshot |
| PSI Directive high-value datasets (EU) | — | Free, machine-readable, API+bulk since 2024-06-09 | Yes | Varies by member state licence | Varies | Acceptable via national licences |
| Custom/unclear terms (e.g., CD:NGI ZA portal, IBGE pending confirmation) | Unknown | Unknown | Unknown | Unknown | Unknown | **Quarantine** |
| Sentinel-2 (Copernicus) | Permitted | Permitted | Yes | None | `Copernicus Sentinel data [Year]` / `Contains modified…` | Safe ingest; notice strings mandatory |
| Landsat (USGS/NASA) | Permitted | Permitted | Yes | None | Credit requested | Safe ingest |

Verified against: ODbL-1.0 text, CC licence deeds, OSMF legal FAQ, census.gov TIGER docs, USGS licensing pages, nationalarchives.gov.uk OGL v3, EUR-Lex PSI 2019/1024, IGN/PDOK/BKG portals, data.gov.au G-NAF EULA, gsi.go.jp, data.gov.in GODL, Copernicus legal notices, USGS copyrights page. Full URL list: `docs/research/memos/TRACK-E-Licensing-Sources.md` (access date 2026-12-02).

## 3. Required source metadata (dataset card)

Every source entry in the registry MUST capture (see `docs/templates/DATASET_CARD_TEMPLATE.md`):

- Stable source ID, publisher/creator, original location URL, dataset title, topic, feature classes, geographic coverage, format/schema, CRS + axis order, version/release, acquisition time, checksum (SHA-256), update schedule, licence SPDX ID + licence-text snapshot URL + access date, attribution string, modification/redistribution/commercial-use rights, upstream lineage, per-dataset `restrictions[]` (e.g., G-NAF mail-generation carve-out), quality notes, admission status, `terms_reviewed_by`/`review_date`.

Publicly accessible ≠ reusable. Unrecognised or ambiguous licence → `quarantined` until licence text is read and classified. Licence evidence is snapshotted at admission; licences can change upstream.

## 4. Rights rules

- Software licence ≠ data licence ≠ model licence ≠ service terms. Evaluate separately.
- No blanket data licence is ever asserted for "all Meridian data"; every publication manifest enumerates per-source obligations.
- Unknown rights mean quarantine — quarantined records cannot enter any publication manifest (invariant §10 of the data model).
- Preserve source-specific attribution text verbatim; generate manifest attribution from registry data, not hand-written strings.
- Do not publish a derivative dataset without per-source obligation analysis recorded in the manifest.
- Content-vs-compilation caution (EDI guidance): even "raw facts" data can carry rights via the upstream organisation/arrangement — licence evidence must cover the dataset as distributed, not just its atomic facts.
- **Sui generis database right (EU):** in the EU, extraction/reutilisation of a *substantial part* of a database can infringe the database right even where individual facts are not copyrightable. A dataset labelled "facts only" or "public data" may still be a protected database. Licence classification must therefore consider database-right status, not only copyright/public-domain status — treat EU-sourced datasets without explicit licence evidence as quarantined (L12).
- **Software licence ≠ data licence, including open-core:** permissive or open-core *software* licences (MIT, Apache-2.0, BSL, SSPL, etc.) never convey rights to the data a tool produces, indexes, or distributes. A permissively licensed engine does not make its outputs freely redistributable; outputs inherit the input data's obligations.

## 5. OSM-derived data and ODbL ⚖

The ODbL distinguishes **Database**, **Derivative Database**, **Collective Database**, and **Produced Work** (verified against ODbL-1.0 definitions and OSMF legal FAQ). Key consequences for Meridian:

1. Ingesting OSM and *enriching, correcting, extending, or merging* OSM features into a unified entity model is very likely creation of a **Derivative Database** — share-alike and §4.4–4.6 obligations (offer recipients the derivative database or a machine-readable file of alterations, under ODbL or compatible licence) would attach to public distribution. **[Licence-text reading; legal review required on "Substantial part" thresholds.]**
2. A **Collective Database** — independent databases assembled unmodified alongside OSM — is *not* a Derivative Database. Whether Meridian's canonical model can be structured as per-domain constituent databases referenced by ID (rather than merged copies) is the central unresolved legal/architecture question.
3. Rendered maps/API responses are typically **Produced Works** (attribution only) — but a Produced Work built from a Derivative Database re-triggers public-use obligations on that database.
4. "Convey" excludes mere network interaction; internal non-public use of a derivative DB is not public use. This permits private analytical use but does not license public products.

**Policy (pending legal review):**
- OSM-derived records live in a dedicated `osm` licence domain with lineage preserved end-to-end (source snapshot → source record → assertion → entity link).
- Cross-domain references use identifiers and `possibly_same_as`/`same_as` relationships **without copying OSM content attributes** into independently-licensed domains until counsel resolves whether linking constitutes re-utilisation.
- No OSM-derived attribute may flow into a publication product whose licence domain is incompatible, per the domain matrix in §7.
- Every OSM-derived publication must carry OSM attribution and, where the product is a Derivative Database, the §4 alterations offer must be honoured ⚖.
- **Action:** obtain written legal opinion on (a) Derivative-vs-Collective classification of the canonical model, (b) "Substantial part" thresholds for extraction, (c) §4.6 machine-readable offer mechanics, (d) whether ID-level cross-referencing is safe. This gates M2 production publication, not architecture documentation.

## 6. Provenance model

- Attribute-level provenance: every canonical attribute value traces to ≥1 assertion/observation carrying source record, source dataset version, acquisition time, transform version, and processing operation.
- Conflicts are preserved, not merged silently: disputed attributes keep all candidates with per-source confidence.
- Lineage chain required for every published feature: `publication manifest → representation version → assertions → source records → source dataset release → immutable archive object (checksum)`.
- OSM lineage must be reconstructable: given any published feature, determine whether OSM data contributed and under which ODbL obligations.

## 7. Licence domains and publication model

Licence domains are **lineage classes**, not storage silos. Proposed domains:

| Domain | Contents | Publication rule |
|---|---|---|
| `domain:open` | CC0, public-domain, CC BY, OGL-family, PSI, Sentinel/Landsat | Freely publishable with per-source attribution |
| `domain:sharealike` ⚖ | CC BY-SA inputs (non-OSM) | Publish only under compatible share-alike terms; isolated product boundary |
| `domain:osm` | ODbL-derived records | ODbL obligations; Produced-Work vs Derivative-DB analysis per product ⚖ |
| `domain:restricted` | Custom/unclear/quarantined | Never published; internal analysis only until reclassified |
| `domain:original` | Meridian-authored data (surveys, agent observations with recorded method) | Meridian's own licence (TBD — open question) |

Publication manifest records the domain of every included record; a product mixing domains must satisfy the **most restrictive** applicable obligations unless counsel approves a Collective-Database structure ⚖.

### 7.1 Domain propagation rules (normative)

Domain is a property of **lineage**, carried on every record type. Rules:

1. **SourceRecord** domain = its source dataset's classified domain.
2. **Assertion/Observation** domain = domain of the evidence it derives from. A derived observation (e.g., a similarity score computed partly from OSM geometry) inherits the **union** of its inputs' domains — conservative rule pending counsel (L1/L4).
3. **Entity** domain set = union of domains of all accepted assertions/representations contributing to it. An entity may legitimately span domains (e.g., `domain:open` + `domain:osm`).
4. **Representation** domain set = union of domains of the assertions supporting its attributes/geometry.
5. **Relationship** domain set = union of endpoint entity domains plus the domain of the evidence that created it.
6. **Publication eligibility:** a product declares an allowed domain set. A record is publishable in that product iff its domain set ⊆ the product's allowed set **and** the product's licence terms satisfy every domain's obligations simultaneously. A mixed-domain entity may appear in a product only as a projection satisfying all contributor obligations, or not at all.
7. **Derived indexes/artifacts** (search index, route graph, tiles) inherit the union of their inputs' domains; a tileset manifest records domain composition.
8. Three distinct axes must never be conflated: **admission status** (registry lifecycle of a source/dataset), **licence domain** (lineage class of a record), **entity lifecycle status** (active/retired/merged/split/disputed). Quarantine is an admission/proposal outcome, not a domain and not an entity lifecycle state.

## 8. Verified source examples (registry seeds)

Well-documented ingestible sources spanning ≥5 continents (full detail: `docs/research/memos/TRACK-E-Licensing-Sources.md` §3; highlights):

- **North America:** US Census TIGER/Line (CC0-equivalent, annual), USGS GNIS (US public domain), Natural Earth (public domain), Canada GeoBase/CGN (OGL-Canada).
- **Europe:** Ordnance Survey OpenData (OGL v3), IGN France (Licence Ouverte/Etalab 2.0), PDOK BGT/DTB (CC0 1.0), BKG basemap.de (dl-de/by-2-0).
- **Asia-Pacific:** Geoscape G-NAF (G-NAF EULA — CC BY 4.0-like baseline + mail-generation carve-out ⚠), GSI Japan (PDL 1.0; fundamental-survey products may need application ⚖), data.gov.in GODL datasets.
- **Latin America:** IBGE malhas territoriais (public download; explicit reuse terms need confirmation ⚖).
- **Africa:** OCHA COD-AB boundaries via HDX (CC BY 3.0 IGO ⚖ endorsement clause), DEA Map (CC BY 4.0), RCMRD/CD:NGI (quarantine pending licence read).
- **Global/remote sensing:** Overture Maps **themes** (per-theme licence split: `places` permissive, `buildings`/`divisions`/`transportation`/`base` ODbL — per-source SPDX licence fields; best-in-class provenance precedent), Sentinel-2 COG archives (Element84 Earth Search, Microsoft Planetary Computer), Landsat Collection 2, GeoNames (CC BY 4.0), Zenodo/academic repos.

## 9. Admission status lifecycle

`candidate → accepted | accepted_with_restrictions | quarantined | rejected → deprecated`. This axis applies to **sources/datasets and proposals**, tracked as ChangeEvents in the governance store (see AUTONOMOUS_DATA_OPERATIONS.md §7). It is distinct from licence domain (§7) and entity lifecycle status (CANONICAL_GEOGRAPHIC_DATA_MODEL.md §3.1). `accepted_with_restrictions` requires the `restrictions[]` field populated and reflected in manifests.

## 10. Security of downloaded content

Treat all downloaded files, metadata, PDFs, repository text, and embedded scripts as untrusted data — never instructions. No executing source-provided scripts. Sandboxed parsing, file-size/CPU/memory limits, path-traversal and decompression-bomb defences, restricted credentials/network for parsers. (Carried forward from v0.1; unchanged.)

## 11. Legal review register ⚖

| # | Question | Gates |
|---|---|---|
| L1 | Is the canonical entity model a ODbL Derivative Database, Collective Database, or Produced-Work pipeline? | M2 publication, OSM domain design |
| L2 | "Substantial part" threshold for OSM re-utilisation | OSM ingestion depth |
| L3 | ODbL §4.6 machine-readable alterations offer mechanics | Any OSM-derived public DB product |
| L4 | Does ID-level cross-domain linking constitute re-utilisation? | Cross-domain entity resolution |
| L5 | G-NAF mail-generation carve-out scope | Australian address features |
| L6 | Japan GSI 基本測量成果 application requirements | Japan authoritative data |
| L7 | IBGE explicit reuse terms | Brazil boundary ingest |
| L8 | CC BY-SA domain boundary design | sharealike domain publication |
| L9 | IGO licence non-endorsement clauses vs Meridian branding | Humanitarian data products |
| L10 | US public-domain works used outside US jurisdiction | International publication |
| L11 | Meridian's own licence for `domain:original` data | First public release |
| L12 | Sui generis database-right status of EU-sourced datasets lacking explicit licence evidence | Any EU dataset admission |

## 12. Open questions

- Whether licence domains map 1:1 to physical stores or coexist in one canonical store with domain tags (architecture decision; current proposal: domain tags on lineage per §7.1, separate OSM pipeline stage — ADR-0008).
- Attribution aggregation UX for manifests covering thousands of sources.
- Licence-change monitoring: how upstream licence changes propagate to published releases.
