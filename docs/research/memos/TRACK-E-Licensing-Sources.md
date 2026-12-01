# Research Memo (raw) — Data Acquisition & Licensing

**Source:** independent research subagent, 2026-12-02. Access date for all URLs: 2026-12-02. Durable citation record for `../../data/DATA_AND_LICENSING_POLICY.md`. [Verified] = confirmed against cited primary source; [Inferred] = reasonable conclusion; [Legal review] = counsel required.

## 1. Licence landscape

- **ODbL 1.0 (OSM):** effective 2012-09-12 for new contributions; pre-2012 CC BY-SA 2.0. Derivative Database permitted incl. commercial; redistribution requires derivative DB under ODbL/compatible + offer of copy or machine-readable alterations file + attribution; share-alike applies to database layer not content items. Sources: https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ · https://wiki.openstreetmap.org/wiki/Open_Database_License/ODbL-1.0.txt · https://www.openstreetmap.org/copyright
- **CC BY 4.0:** GeoNames, Esri Community Maps, Google Open Buildings, Digital Earth Africa. Derivative/redistribution/commercial permitted; attribution required (credit, licence link, indicate changes); no share-alike. Sources: https://creativecommons.org/licenses/by/4.0/ · https://www.geonames.org/export/
- **CC0 1.0:** TIGER/Line catalog metadata, some Overture-adjacent sources, Zenodo deposits where chosen. All uses permitted, no attribution/share-alike. Caveat: CC0 can't be granted by non-rightsholders — spot-check upstream. US federal works already public domain under 17 U.S.C. §105. TIGER/Line remains a registered trademark — acknowledge Census Bureau as source, don't use as product name. Sources: https://creativecommons.org/publicdomain/zero/1.0/ · https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html · https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2026/TGRSHP2026_TechDoc.pdf
- **US federal public domain (17 U.S.C. §105):** USGS: "USGS-authored or produced data and information are considered to be in the U.S. public domain and can be freely used without permission," credit requested. Landsat inherits. Caveat: §105 doesn't automatically extend outside US — foreign-law risk low but non-zero. Sources: https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits · https://www.usgs.gov/data-management/data-licensing
- **UK OGL v3:** free copy/adapt/commercial exploitation, mandatory attribution + licence link; excludes personal data, unpublished info, logos, third-party rights; derivatives must not imply official status. Source: https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/
- **EU PSI Directive 2019/1024:** re-use for commercial/non-commercial, free or marginal cost; since 2024-06-09 high-value datasets free under CC BY 4.0 or equivalent, machine-readable, API+bulk. National implementations: France Licence Ouverte/Etalab 2.0; Germany dl-de/by-2-0. Sources: https://eur-lex.europa.eu/eli/dir/2019/1024/oj/eng · https://digital-strategy.ec.europa.eu/en/factpages/open-data-and-high-value-datasets-step-step-access-guide
- **CC BY-SA 4.0:** share-alike attaches to adaptations. Used by OSM docs/pre-2012 data, PDOK non-flagship datasets ("mostly CC-BY-SA 3.0"; flagship BGT/DTB are CC0). Quarantine to share-alike domain. Sources: https://creativecommons.org/licenses/by-sa/4.0/ · https://www.pdok.nl/open-data
- **Custom/unclear terms:** e.g., South Africa CD:NGI portal "all rights reserved" notice, some Indian state portals, RCMRD. Treat unrecognized licence as quarantine until text read. G-NAF pattern: CC BY 4.0 baseline + use restriction (no mail-address generation without secondary verification) → schema needs per-dataset `restrictions[]`. Sources: https://data.gov.au/data/dataset/geocoded-national-address-file-g-naf

## 2. ODbL Derivative vs Collective vs Produced Work

- **Derivative Database:** database based on the Database incl. translation/adaptation/arrangement/modification/other alteration, incl. extracting/re-utilising whole or Substantial part into a new Database.
- **Collective Database:** Database in unmodified form as part of a collection of independent databases assembled into a collective whole — NOT a Derivative Database. OSMF FAQ: an independent database merely referencing/assembled alongside OSM unmodified stays outside derivative definition; extracting/re-utilising Substantial part or modifying/enriching crosses into Derivative territory.
- **Produced Work:** work resulting from using contents (maps, rendered output); Produced Works from a Derivative Database count it as publicly Used → re-triggers §4 obligations on the derivative DB.
- **Convey vs interact:** network interaction and Produced-Work creation without transferring the DB are not "Convey"; internal non-public use of a Derivative DB is not public use.

**Implications:** unified canonical store that ingests + enriches/merges OSM is very likely a Derivative Database → share-alike + §4.4–4.6 on public distribution [verified licence reading; legal review on "Substantial part" and single-DB vs Collective]. Cleanest compliant architecture (not legally blessed): OSM as separate constituent database in a Collective Database, referenced by ID not copied content — whether cross-source matching copying OSM attributes into Meridian records is re-utilisation is a counsel question. AGENTS.md §5 OSM isolation confirmed structurally necessary.

## 3. Verified ingestible dataset examples

- **TIGER/Line** (US Census): SHP/DBF annual; CC0-equivalent + trademark reservation; US admin/boundaries as of Jan 1. https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html
- **GNIS** (USGS/USBGN): text/SHP/KML/API; US public domain; rolling updates. https://www.usgs.gov/faqs · https://sciencebase.gov
- **Natural Earth** (NACIS): SHP+raster 1:10m/50m/110m; public domain; infrequent. https://www.naturalearthdata.com/about/terms-of-use/
- **Canada CGN + GeoBase** (NRCan): CSV/SHP/KML; GeoBase FGDB/GPKG; Open Government Licence – Canada; weekly name regeneration. https://natural-resources.canada.ca · https://geo.ca/initiatives/geobase
- **Overture themes:** GeoParquet on S3 + STAC; per-source `license` SPDX field; monthly releases. https://docs.overturemaps.org/attribution/ · schema SourceItem
  - **Correction/clarification (2026-12-02 audit):** Overture is a *mixed-licence* source, not uniformly permissive. Verified at https://docs.overturemaps.org/attribution/ and https://overturemaps.org/about/faq/: `places` is CDLA-Permissive-2.0/Apache-2.0/CC0/ODbL-free per source (no OSM); `buildings`, `divisions`, `transportation`, `base` are **ODbL** (contain OSM-derived data). Treat each Overture *theme* as a separate licence domain; never classify "Overture" as one source.
- **OS OpenData** (Ordnance Survey GB): GeoPackage/GML/SHP/CSV/Vector Tiles; OGL v3; versioned (Boundary-Line Sept 2026). https://www.ordnancesurvey.co.uk/products/open-data · https://osdatahub.os.uk
- **IGN open data** (FR): GPKG/SHP/WFS/WMS/bulk; Licence Ouverte/Etalab 2.0 since 2021-01-01; third-party rights excluded. https://www.ign.fr/institut/des-donnees-et-logiciels-ouverts-au-service-de-la-nation · https://geoservices.ign.fr/cgu-licences
- **PDOK** (NL): BGT CC0 1.0 daily; DTB-Nat/Droog CC0 1.0 monthly; other PDOK mostly CC-BY-SA 3.0 — per-dataset check. https://www.pdok.nl/open-data · https://api.pdok.nl
- **BKG/basemap.de** (DE): vector tiles/raster/downloads; dl-de/by-2-0; GeoBasis-DE ≤1:250k free under GeoZG. https://www.bkg.bund.de/DE/Produkte-und-Dienste/GDZ/OpenData/OpenData.html · https://sg.geodatenzentrum.de/web_public/gdz/lizenz/quellenvermerk_datenlizenz_deutschland.txt
- **G-NAF** (Geoscape AU): CSV/API quarterly; CC BY 4.0 baseline + mail-generation restriction; 15.9M addresses. https://data.gov.au/data/dataset/geocoded-national-address-file-g-naf
- **GSI** (JP): XYZ tiles/DEM; Public Data License 1.0 attribution; 基本測量成果 may require Survey Act application — [legal review]. https://www.gsi.go.jp/ENGLISH/page_e30286.html · https://maps.gsi.go.jp/development/ichiran.html
- **data.gov.in / PMGSY GeoSadak** (IN): SHP/APIs; GODL-India worldwide royalty-free commercial+non-commercial, attribution w/ DOI/URL. https://data.gov.in/sites/default/files/NDSAP_OpenDataLicense.pdf
- **IBGE malhas** (BR): ZIP SHP/GDB + REST FeatureServer; public FTP; © IBGE; explicit reuse terms need confirmation — [legal review]. https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/ · https://mapasinterativos.ibge.gov.br
- **COD-AB** (OCHA/HDX): GeoJSON/SHP/GDB; CC BY 3.0 IGO (attribution + non-endorsement); Kenya/Nigeria/SA admin 0–4. https://data.humdata.org
- **RCMDR/CD:NGI** (Africa): per-dataset licences vary → quarantine; CD:NGI portal "all rights reserved" notice. https://ngigeoportal.dlrrd.gov.za/cdngiportal/
- **DEA Map** (Africa): GeoTIFF ARD on AWS + WMS; CC BY 4.0. Via technicalgis.com data-sources index.

Continent coverage: North America, Europe, Asia, Oceania, Latin America, Africa — ≥5 continents, 15+ documented examples.

## 4. Repository hygiene

- **Zenodo:** licence required field; CC-BY 4.0 common default; SPDX list + custom; mixed-licence uploads; embargo; DOIs + OAI-PMH. https://help.zenodo.org/docs/deposit/describe-records/licenses/ · https://about.zenodo.org/policies/
- **GitHub:** no licence enforcement; norms = root LICENSE + SPDX + per-directory licences. Failure modes: no licence (=all rights reserved), data committed without licence under MIT code, "academic non-commercial" terms. [Inferred — standard practice]
- **EDI guidance:** two copyright-relevant levels — content (raw facts typically uncopyrightable; expressive material may be copyrighted) and organisation/arrangement (novel database model/curation can itself be copyrighted). Even "raw" upstream data can carry rights via upstream compilation. https://www.edirepository.org/resources/licensing-data
- Registry hygiene recommendation: per-dataset SPDX ID, licence URL snapshot, access date, attribution string, share-alike flag, commercial flag, terms_reviewed_by/review_date — mirroring Overture per-feature `sources[].license`.

## 5. Remote sensing

- **Sentinel (Copernicus):** "free, full and open access"; reproduction/distribution/communication/adaptation/commercial/derivatives permitted; notices `Copernicus Sentinel data [Year]` on distribution, `Contains modified Copernicus Sentinel data [Year]` on adapted products. Sources: https://cds.climate.copernicus.eu/licences/ec-sentinel · https://dataspace.copernicus.eu/terms-and-conditions
- **Landsat (USGS/NASA):** US public domain; free; credit requested; Collection 2 via EarthExplorer/M2M + cloud mirrors. Sources: https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits · https://www.fisheries.noaa.gov/inport/item/59574
- **COG mirrors:** Element84 Earth Search on AWS Open Data (Sentinel-2 L2A COGs, STAC API; backfill paused at provider request — freshness caveat) https://registry.opendata.aws/sentinel-2-l2a-cogs/ · https://element84.com/earth-search/; Microsoft Planetary Computer (Sentinel-2, Landsat, HLS v2.0 30m ARD; HLS coverage partial — verify per region) https://planetarycomputer.microsoft.com; Copernicus Data Space Ecosystem (native JP2/SAFE + L2A). Mirror operators add no new rights — inherit upstream licence [Inferred].

## 6. Legal review register

L1 ODbL canonical-model classification (Derivative vs Collective vs Produced-Work) — gates M2 publication + OSM domain design. L2 "Substantial part" threshold. L3 ODbL §4.6 machine-readable offer mechanics. L4 whether ID-level cross-domain linking is re-utilisation. L5 G-NAF mail-generation carve-out. L6 Japan GSI 基本測量成果 application requirements. L7 IBGE explicit reuse terms. L8 CC BY-SA domain boundary design. L9 IGO licence non-endorsement vs branding. L10 US public-domain foreign-jurisdiction residual. L11 Meridian's own licence for original data.
