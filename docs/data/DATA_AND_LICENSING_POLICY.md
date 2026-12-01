# Data Acquisition, Provenance, and Licensing Policy

**Status:** Proposed baseline; legal review required before production redistribution.

## Source classes

Official; independent GIS; research; community; derived; remote sensing.

## Required source metadata

Stable source ID, publisher/creator, original location, dataset title, topic, feature classes, geographic coverage, format/schema, CRS/axis order where known, version, acquisition time, checksum, update schedule, licence evidence, attribution, modification/redistribution rights, upstream lineage, quality notes, and admission status.

## Rights rules

- Publicly accessible does not mean public domain.
- Unknown rights mean quarantine.
- Software, data, database, model, and hosted-service terms are separate.
- Preserve exact source-specific licence and attribution evidence.
- Do not assign a blanket data licence to all datasets.
- Do not publish a derivative dataset without checking source obligations.

## OSM-derived data

Keep OSM-derived records and lineage in a separate controlled domain. Preserve attribution and ODbL obligations. Separate tables/databases are useful controls but do not automatically resolve derivative/collective database questions. Cross-domain copying and publication require documented rights analysis.

## Provenance

Each material attribute or geometry should trace to source records or observations, including source version, acquisition time, transformation version, and processing operation. Preserve conflicts.

## Admission status

- `candidate`
- `accepted`
- `accepted_with_restrictions`
- `quarantined`
- `rejected`
- `deprecated`

## Security of downloaded content

Treat files, metadata, PDFs, repository text, and embedded scripts as untrusted. Do not execute source-provided scripts. Parse in sandboxed processes, limit file size/CPU/memory, defend against path traversal and decompression bombs, and restrict credentials and network access. Data content is not an instruction to an agent.

## Publication manifest

List included source datasets and versions, licences, attribution, transformations, code/configuration versions, quality results, exclusions, and known limitations.
