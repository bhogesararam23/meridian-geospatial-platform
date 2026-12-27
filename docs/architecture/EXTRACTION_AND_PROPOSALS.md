# Extraction, Proposal & Policy Protocol (M2 / GEO-0004; extended M3 / GEO-0005)

## 1. Extraction contract

`meridian/extract/` bridges the M1 archive to canonical staging.

- Adapters: `geojson` (Feature/FeatureCollection), `csv` (mandatory
  `--lon-column`/`--lat-column`, no coordinate guessing), `gpkg`
  (GeoPackage — layer discovery, per-geometry blob SRS, GPB parsing via
  stdlib sqlite3), `geoparquet` (pyarrow; GeoParquet geo metadata
  0.4.0/1.0.0/1.1.0, WKB encoding), `shapefile` (pyshp; zipped sets with
  traversal/size/member-count caps, .prj WKT→CRS detection for well-known
  datums, cp1252 DBF fallback). Adapter + schema-map versions are recorded
  per run.
- Output: immutable `source_records` — one row per extracted feature with
  dataset/release/asset refs, snapshot SHA-256, source-native ID
  (verbatim), record locator, attributes JSONB, original geometry WKB +
  declared CRS/axis order, licence domain, extraction timestamp.
- Idempotency: dedupe key `(dataset_id, snapshot_sha256, source_native_id,
  adapter, adapter_version)`. Re-running the same snapshot+adapter yields
  zero new rows; a new adapter version produces a distinguishable run.
- `extraction_runs` records seen/accepted/rejected/warnings/error —
  failures are data, not exceptions swallowed silently.
- **Extractors never write canonical tables.** Verified by test.

Adapter coverage now includes GeoPackage, GeoParquet and Shapefile (M3).
Any further formats detected by the M1 profiler remain explicitly
unsupported — support claims require adapters + tests, not profiler
detection.

## 1a. Schema mapping (M3)

`meridian/extract/mapping.py` provides versioned source-field → canonical
mapping (`MAPPING_SCHEMA_VERSION`): explicit field maps, type conversion,
attribute normalization, geometry normalization through the canonical
geometry boundary, mapping warnings and rejected fields. Mapping results
are reproducible and never bypass the proposal system — mapped records
become `entity_create` proposals carrying inline geometry + external IDs.

Optional `constants` fill canonical attributes that a national register
does not publish on each feature (for PDOK BRK, `country_code=NL`). A
mapped source field always wins; constants never overwrite it. Nested
constant values are rejected. Mapping specs for this path live under
`mappings/pdok-brk-*.mapping.json`.

## 2. Proposal pipeline

```
SourceRecord ──► AssertionCandidate (assertions, status=current|disputed)
      │
      ▼
Proposal ──► schema validation ──► deterministic policy checks
      │                                    │
      │                            proposal_verdicts (independent,
      │                            immutable, one per verifier@version)
      ▼
policy_decision (accept|reject|quarantine, reproducible checks_run)
      │
      ▼ accept: atomic apply ──► canonical tables + change_events
```

- Proposals carry: type, subject refs, schema-shaped payload,
  licence_domains, agent identity+version, confidence, idempotency_key
  (UNIQUE), policy_version, timestamps.
- Status flow: proposed → validating → accepted|rejected|quarantined|
  failed|superseded. Quarantined proposals can be re-decided after new
  evidence/verdicts (tested).
- **Verdict gate:** accept requires ≥1 `pass` verdict from a verifier
  whose identity differs from the proposing agent. Agent self-verdicts
  quarantine. Any `fail` verdict rejects. Verdicts are immutable —
  one per (proposal, verifier, version).
- **Idempotent decide:** re-deciding a decided proposal returns the
  recorded decision without re-applying (verified: entity created once).
- **Attribute apply:** accepted `entity_create` writes its attribute
  assertions and `accepted_via` provenance links in batches. Each proposal
  still commits independently.

## 3. Deterministic policy checks (policy/1.1, fixed order)

1. `known_type` + `payload_shape` — required keys per proposal type
2. `licence_domains_known` — subset of {open, sharealike, osm, restricted,
   original, unclassified} (ADR-0008 vocabulary + unclassified)
3. `licence_domains_sufficient` — ≥1 substantive domain
4. `references` — entity/assertion/source-record/geometry-version
   existence, lifecycle state, UUIDv7 entity_id, entity_class vocabulary,
   ≥2 distinct merge entities, ≥2 split parts, entity_create evidence
   (source_record_id or non-empty attributes)
5. `temporal_consistency` — valid_to > valid_from per bound, ISO dates
6. `geometry_validity` — runs real normalization on geometry_add payloads;
   rejects invalid_quarantined/unknown-CRS geometry claims
7. `lifecycle_transition` — retire/split only active entities, merge
   participants active + survivor ∈ set, no self-relationships
8. `mapping_conflicts` — external ID confirmed to a different entity over
   an overlapping validity window → quarantine
9. `domain_evidence_compat` — licence laundering gate: licence domains of
   directly referenced evidence (entities, source records, superseded
   assertions) must not be disjoint from the proposal's declared domains

Hard failures → reject; soft failures (ambiguity/contradiction) →
quarantine. Apply-time exceptions record an explicit `failed` decision
and leave the proposal re-decidable. Every check + reason is persisted in
`policy_decisions` — decisions are reproducible.

Known limitation: `verifier_id` independence is an unauthenticated string
comparison — adequate for M2's single-trust-domain pipeline; real verifier
authentication is deferred to the operations milestone.

## 4. Licence-domain inheritance

- Every canonical-mutable row carries `licence_domains[]` unioned at apply
  time from the proposal AND all referenced evidence (subject/predecessor
  entities, source records, supporting assertions, geometry versions) —
  self-declared proposal domains alone can never strip restrictive lineage.
- `osm` domain entities stay `osm`-marked forever; merge unions domains so
  restrictive lineage survives (tested: osm+open merge retains osm).
- OSM legal questions remain unresolved — M2 records lineage, it does not
  resolve ODbL publication questions.
- Accepted proposals write `provenance_links` rows (`accepted_via`,
  `derived_from`, `supported_by`, `uses_geometry`, `merged_into`,
  `split_from`, `proposed_match`) so canonical state traces back to the
  deciding proposal and its evidence.

## 5. Provenance

`provenance_links(from_type, from_id, to_type, to_id, relation)` answers:
source snapshot → extraction run → source_record → assertion/observation
→ proposal → change_event → entity/representation/geometry_version.
`CanonicalService.provenance_for` walks the graph (BFS, depth-limited).
Assertions carry `origin_type`/`origin_id`; observations carry immutable
artifact refs (archive SHA-256 etc.).

## 6. What is NOT here (explicit)

No routine human verification step — legal review is exceptional. No
public API, tiles, or publication path. Quarantine is a proposal outcome,
not an entity state.
