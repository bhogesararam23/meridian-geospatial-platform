# Canonical Geographic Data Model

**Status:** Proposed baseline (GEO-0001). Field-level schemas are not frozen; this document fixes the conceptual model, invariants, and lifecycle semantics that schemas must satisfy.
**Task:** GEO-0001 · **ADRs:** ADR-0001 (model separation), ADR-0002 (identifiers), ADR-0003 (bitemporal)

## 1. Purpose and scope

This document defines how Meridian represents the geographic world. It answers: what is a "thing" (entity), how is it identified, how do sources describe it, how do we record what we believe and why, how do things change over time, and when does a change create a new identity.

It does **not** define: physical database schema, API wire format, ontology implementation language, or feature-class attribute dictionaries (those are later tasks).

## 2. Design principles

1. **Sources are evidence, not truth.** A source record is what a publisher said; the canonical entity is what Meridian currently asserts, always traceable to evidence.
2. **Nothing is silently overwritten.** All change is recorded as versions, assertions, observations, or change events. Corrections are new records, not edits.
3. **Matching is not merging.** Candidate identity links carry scores and evidence; only policy-approved decisions create canonical merges.
4. **Uncertainty is a first-class state.** `unknown`, `disputed`, `stale`, and `low_confidence` are valid attribute states, not errors.
5. **Time is two-dimensional.** Every claim has valid time (when true in the world) and transaction time (when recorded by Meridian).
6. **Licensing is a property of lineage, not of rows.** Every record carries enough provenance to determine which publication products may contain it.

## 3. Core concepts

The following are distinct concepts. Conflating them is the most common design failure in geographic data platforms (verified pattern across OSM, GeoNames, and commercial systems — see `docs/research/COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md`).

### 3.1 Entity

A persistent internal identity for a real-world geographic feature: a country, administrative area, settlement, road, road segment, bridge, building, river, water body, point of interest, or any future feature class.

Four distinct identity kinds must never be conflated:

| Identity kind | What it identifies | Stability |
|---|---|---|
| **Physical-world identity** | The real-world thing itself (e.g., "the road called autoroute A9") | Exists independent of any database |
| **Database identity** | Meridian's internal handle for that thing (the entity ID) | Stable across representations; survives merges via lineage, never reused |
| **Source-record identity** | A row/feature in one publisher's dataset (e.g., `geonames:3022156`, `osm:way/123`) | Owned by the source; preserved verbatim even if wrong |
| **Version identity** | One immutable representation/assertion state | Never mutated; superseded only |

- Has an opaque internal ID (UUIDv7 candidate — ADR-0002) and a public canonical ID (stable, citable, form `mer:entity/<uuid>` — see §7.1 and ADR-0002).
- Has an `entity_class` from a controlled vocabulary and a `lifecycle_status`: `active | retired | merged | split | disputed`.
- `quarantined` is **not** an entity lifecycle state — quarantine is an admission/proposal outcome applied to source records and proposals (DATA_AND_LICENSING_POLICY.md §7.1 rule 8). An entity whose evidence is entirely quarantined simply has no publishable representations.
- Entities are **not** geometry. An entity may have zero, one, or many representations over time (e.g., a settlement mapped as a point early, later as a boundary polygon).
- An entity may legitimately have no current geometry (a closed POI retains identity and history).

### 3.2 Representation

A versioned, dated bundle of an entity's geometry and structured attributes.

- Immutable once published. Change = new representation version with `valid_from`, `valid_to` (valid time) and `recorded_at`/`superseded_at` (transaction time).
- Carries: geometry reference (see §4), typed attributes (§5), provenance links to the assertions/observations that support it.
- **Attributes are resolved materializations, not independent truth.** A representation's attribute values are the policy-resolved view of accepted assertions at release time; the assertions remain the evidence of record. A new assertion that changes a resolved value produces a new representation version — a single-attribute correction therefore creates a new version, but only for entities whose resolved values actually changed (versions are per-entity, not global). On unresolved conflict the attribute is `disputed` with all candidates preserved; policy may still publish a canonical pick while the dispute remains visible.
- `representation` answers "what did Meridian believe about X during period P?".

### 3.3 GeometryVersion

The geometry component of a representation, stored separately because geometry has its own versioning, CRS, precision, and processing lineage.

- Stores: geometry encoding (canonical form), original CRS of the source, transformation version, simplification parameters, validity status, spatial index hints.
- Geometry may be **re-derived** (reprojected, repaired, simplified) without changing the entity — each derivation is recorded with its transform version.

### 3.4 SourceRecord

One feature/row/object as it appeared in one acquired source snapshot.

- Belongs to exactly one `Source` + one `DatasetRelease` (immutable snapshot with checksum).
- Preserves: source-native ID, raw attributes (JSONB or equivalent), raw geometry in source CRS, record locator (file/page/offset), extraction adapter + version.
- SourceRecords are **never modified** after extraction; re-extraction produces a new extraction run linked to the same snapshot.
- SourceRecords exist even for features Meridian never canonicalizes (they are evidence and future-match candidates).

### 3.5 Assertion

A claim, attributable to a source record or an internal process, about an entity, attribute, relationship, or geometry.

- Shape: `(subject, predicate, object, value, valid_time, recorded_at, source_record_id | process_id, confidence, method)`.
- Examples: "GeoNames record X asserts entity E has name 'Kyoto' (ja) valid 2000–present"; "OSM way 123 asserts road entity R has surface=asphalt"; "process P-77 inferred entity A possibly_same_as entity B with score 0.83".
- Assertions are append-only. A contradicted assertion is not deleted; it is superseded in the canonical view by policy.

### 3.6 Observation

Evidence about the world captured at a time by a method.

- Distinct from assertion: an observation is the *evidence event* (aerial imagery analysed on date D by method M producing conclusion C; a survey; a field report; a satellite scene); assertions are claims built on observations.
- An observation has **occurrence time** (`observed_at` — when the evidence was captured) and may carry a *claimed* valid-time range for the conclusion it supports — but the authoritative valid/transaction time axes live on the assertion, not the observation. The observation itself is immutable once recorded.
- Records: observer identity (agent/human/algorithm + version), method and method version, observation time, supporting artifact references (immutable archive IDs), confidence.
- Required whenever an assertion originates from inference rather than direct source transcription.

### 3.7 Relationship

A typed, temporal, evidence-bearing connection between two entities (or an entity and an external identifier).

Initial relationship vocabulary (extensible, versioned):

| Relationship | Meaning | Example |
|---|---|---|
| `same_as` | Two records/entities denote the same real-world thing | GeoNames place ↔ Overture place |
| `possibly_same_as` | Candidate match below merge threshold | score + evidence attached |
| `overlaps` | Spatial or semantic partial coincidence | two boundary claims disagree |
| `part_of` / `contains` | Hierarchical containment | city ⊂ admin area |
| `crosses` / `intersects` | Geometric or network relation | road crosses river |
| `connects_to` | Network adjacency | road segment joins road segment |
| `flows_into` / `drains_into` | Hydrologic relation | tributary → river |
| `serves` | POI serves area | hospital serves district |
| `replaces` | Entity supersedes another | renamed boundary dataset version |
| `split_from` / `merged_into` | Identity lineage events | two settlements merged into one |
| `located_in` | Point-in-polygon administrative location | building in municipality |
| `address_of` | Address association | street number → entrance |
| `derived_from` | Artifact/entity produced from another | coastline derived from land/water boundary + survey source |

**Direction and inverse convention:** relationships are stored once, directed, with an explicit `inverse_of` derivation rule per type (e.g., inverse of `part_of` is `contains`; inverse of `split_from` is recorded on the successor as `split_from(predecessor)` — queries traverse both directions via the rule table). Asymmetric lifecycle relations (`split_from`, `merged_into`, `replaces`) are stored on the *successor/later* entity pointing to its predecessor; predecessor history is reachable by inverse lookup, never by mutating the predecessor's identity.

Every relationship carries: type, subject, object, valid time, recorded time, provenance (assertion/observation IDs), confidence, status (`candidate | accepted | rejected | disputed`).

**Pre-merge candidate links:** entity↔entity relationships model canonical-world relations. Source-record↔entity *candidate* matches are a distinct link type (`candidate_match`) implemented as a **separate append-only link record** keyed by `source_record_id` — never an attribute mutation of the (immutable) SourceRecord. The link carries match score, per-signal evidence, and status (`candidate | confirmed_same_as | rejected`), and is itself bitemporal like other claim-bearing records. A `candidate_match` may be promoted to a canonical `same_as`/merge only through the proposal pipeline; until then it never affects canonical views. This keeps "what a source might refer to" separate from "what Meridian asserts is the same thing".

### 3.8 ChangeEvent

An immutable record of a canonical mutation: entity created, merged, split, retired; representation superseded; relationship accepted/rejected; quarantine lifted.

- Records: event type, affected IDs, before/after references, actor (agent ID + model/version or human), reason, evidence links, policy rule invoked, timestamp.
- ChangeEvents make every canonical transition auditable and reversible in principle (rollback = new compensating events, never history rewrite).

### 3.9 QualityAssessment

A scored evaluation of an entity, representation, attribute, or geometry.

- Dimensions: positional accuracy, attribute completeness/correctness, temporal freshness, topological validity, provenance completeness, licence clarity.
- Records: assessor identity (deterministic validator version, agent ID, or human), method, score/rubric, evidence, timestamp.
- Quality is **per-region and per-feature-class**, never collapsed into one global score (per QUALITY_AND_TESTING.md).

### 3.10 PublicationManifest

The descriptor of a released dataset/product: included entities/representations, source datasets + versions, licences, attribution strings, transformation and code versions, quality summary, exclusions, known limitations, and cryptographic checksums. Publication is reproducible from a manifest.

## 4. Geometry model (conceptual)

- Canonical geometry is stored in a documented CRS with fixed precision rules — see `GLOBAL_GEOMETRY_AND_CRS.md` for the binding decision (proposal: WGS 84 geographic storage in OGC:CRS84 longitude-first semantics, per ADR-0004).
- Every GeometryVersion records: `crs`, `axis_order`, `precision`, `geometry_type`, `validity` (`valid | repaired | invalid_quarantined`), `simplification` parameters, `transform_provenance`.
- Geometry kinds: point, multipoint, linestring/multilinestring, polygon/multipolygon, geometrycollection, plus optional Z/M. Feature class determines which kinds are legal.
- Derived render geometries (simplified, tiled, clipped) are **never** canonical; they are produced at publish time and recorded in tile manifests.
- Polygons must satisfy OGC Simple Features validity after normalization; invalid inputs are repaired deterministically (recorded) or quarantined.

## 5. Attributes

- Attributes are typed name/value pairs on a Representation: `name`, `name:lang`, `name:script`, `ref`, `class`, `subclass`, `access`, `surface`, `maxspeed`, `phone`, `website`, `wikidata`, etc. The dictionary is versioned and feature-class-scoped.
- Every attribute value on a canonical representation traces to ≥1 assertion or observation. Attributes with conflicting sources remain **disputed** with all candidates preserved until policy resolves or the dispute is published as such.
- Multilingual names are first-class (`name` + `name:<iso639>` variants + `alt_name`, `official_name`, `short_name`, `reg_name` following OSM tagging practice where compatible). The exact name-tagging schema is deferred to the M5 geocoding/naming task — recorded as an open question, not an ADR.
- Unknown ≠ absent: `value_state ∈ {asserted, unknown, disputed, not_applicable}`.

## 6. Time model (bitemporal)

Time axes are **not uniform across record types** — each carries only the axes meaningful to it:

| Record type | Valid time | Transaction time | Notes |
|---|---|---|---|
| Assertion, Relationship | `[valid_from, valid_to)` + `[recorded_at, superseded_at)` | full bitemporal | the core bitemporal records |
| Representation | same bitemporal pair | full bitemporal | a representation version is superseded, never edited |
| Observation | `observed_at` + optional claimed valid range | none — immutable once recorded | evidence events are not "superseded"; a *new* observation supersedes their use via assertion lineage |
| SourceRecord | none | none — immutable once extracted | source data has no Meridian-world valid time |
| ChangeEvent | `occurred_at` only | none — append-only log | events record that a mutation happened, when, and why |

Two time axes on every **assertion, representation, and relationship**:

- **Valid time** `[valid_from, valid_to)`: when the claim was true in the world. `valid_from` is inclusive, `valid_to` exclusive. Fuzzy precision (`day|month|year|decade|unknown`) applies to **both** bounds independently — e.g., "sometime in 1995" stores `valid_from=1995-01-01 (precision=year)`; an unknown bound is represented as unbounded, never guessed.
- **Transaction time** `[recorded_at, superseded_at)`: when Meridian held this claim. `superseded_at = NULL` means current.

**Current-view conflict semantics:** multiple assertions may be simultaneously current in transaction time with overlapping valid time (two sources disagree). The canonical "current" view resolves each attribute by policy (source priority, recency, quality score); unresolved conflicts surface as `disputed` with all candidates preserved — the view never silently picks a winner without recording which policy rule applied.

Queries must support "as of world-date D" and "as Meridian believed at time T" independently (bitemporal). Implementation candidate: Postgres range types + exclusion constraints; the model does not depend on the implementation (ADR-0003).

## 7. Identity resolution

### 7.1 Identifiers

- **Internal ID:** UUIDv7 (time-ordered, index-friendly, opaque). Candidate — ADR-0002.
- **Public canonical ID:** stable citable form, e.g. `mer:entity/<uuid>`; never changes even if internal storage evolves.
- **External IDs:** every accepted source-native identifier is preserved in `entity_external_id (entity_id, namespace, external_id, source_id, valid_time)`. Namespaces are controlled (`geonames`, `osm`, `nominatim`, `whosonfirst`, `overture`, national authority codes, etc.).
- A source record may map to zero or more candidate entities via `possibly_same_as` relationships before any merge decision.

### 7.2 Matching pipeline (conceptual stages)

1. **Blocking:** cheap spatial + name + external-ID candidate generation (H3/geohash cells, name n-grams, shared external IDs).
2. **Scoring:** multi-signal similarity — name (incl. multilingual/romanization), geometry (Hausdorff/Fréchet/IoU/point distance), class compatibility, hierarchy context, address context. Each signal recorded.
3. **Decision:** deterministic policy thresholds per feature class; below threshold → `possibly_same_as` persists as candidate; above → merge/split proposal enters the proposal workflow (§8).
4. **Merge semantics:** merging records does not delete either; the canonical entity gains representations/assertions from both, relationships are rewritten with provenance, and a `merged_into`/`same_as` change event is recorded. **Unmerge is a first-class compensating event.**

### 7.3 Never auto-merge when

- Classes are incompatible (a school and a stadium sharing a name).
- Geometries are disjoint beyond class tolerance with no bridging evidence.
- The match would combine entities across licence domains in a way no publication product could satisfy under DATA_AND_LICENSING_POLICY.md §7.1 (canonical-level merges are permitted — the domain set is preserved — but publication eligibility is computed per product).
- Confidence is below the feature-class threshold or evidence is single-source self-referential.

## 8. Canonical update flow

```
SourceRecord ──extract──▶ Staging ──normalize──▶ Assertion candidates
                                                        │
                              Deterministic validators │ (structure, CRS, licence)
                                                        ▼
                              Identity/match scoring ──▶ Proposal
                                                        │
                              Independent verification │ (different model/method + evidence)
                                                        ▼
                              Policy engine ──▶ accept | reject | retry | quarantine
                                                        │
                              Publication manifest ──▶ versioned release
```

Canonical writes happen **only** through accepted proposals producing ChangeEvents + new immutable versions. Agents never write canonical tables directly (AUTONOMOUS_DATA_OPERATIONS.md).

## 9. Feature-class lifecycle semantics

**Split/merge mechanics (all classes):** on split, external IDs and attributes are apportioned to successors by evidence — each successor claims the source records/IDs that best match it; ambiguous mappings become `possibly_same_as` candidates, never guessed. On merge, all external IDs are retained on the surviving entity (an ID may map to multiple historical entities over time via validity ranges). Domain sets propagate per DATA_AND_LICENSING_POLICY.md §7.1.

The six initial classes were chosen to exercise every lifecycle case. Rules below are proposals requiring validation against real datasets (GEO-0002+).

### 9.1 Country and administrative boundary

- Identity = the administrative unit (e.g., "France", "US state of Ohio"), not the polygon. Geometry versions track boundary revisions (survey updates, disputes, coastline changes).
- Boundary **redefinition** (e.g., a district split) creates new entities with `split_from`/`merged_into` lineage; the predecessor is retired with valid-time bounds preserved.
- Contested boundaries are `disputed` with per-source claims preserved — never resolved by fiat.
- Coastline vs administrative boundary are separate entities related by `overlaps`/`derived_from` semantics.

### 9.2 Settlement

- Identity persists through rename, local-name changes, and point→polygon representation upgrades.
- Annexation/growth = new representation versions (geometry change), not new identity, unless the settlement legally merges into another (→ `merged_into`).
- A "locality" that becomes a "city" changes class metadata, not identity.
- Ghost towns / abandoned settlements: `retired` with valid-time end; identity preserved for historical queries.

### 9.3 Road

- Decompose into a hierarchy: `road` (named route, e.g., "A9") → `road_segment` (maximal homogeneous stretch between junctions/attribute changes) → `carriageway`/`lane` (physical direction-specific way).
- Reconstruction with same alignment/class = new representation version. Realignment = new segment + `replaces`/`connects_to` lineage; the old segment retires.
- Name/ref changes are attribute versions. A road that becomes a pedestrian zone keeps identity; a road fully absorbed into a motorway may `merge_into` the motorway entity.
- Dual carriageways are one logical road entity with directional representations — modelling decision flagged for prototype validation.

### 9.4 Building

- Identity = the building (structure), not the footprint. Footprint edits = new representation versions.
- Demolition → `retired` (valid_to set). Reconstruction on the same footprint: **open question** — propose new entity with `replaces` link when the structure is demonstrably new (different construction epoch), same entity with change event when renovated. Requires evidence threshold; default conservative = new entity.
- Buildings inherit `located_in`/`address_of` relations to administrative areas and addresses independently of geometry.

### 9.5 River and water body

- Identity persists through course changes (meanders, avulsions) — new geometry versions. A river that splits into distributaries keeps one identity with `flows_into` branches.
- Channelization/canalization may change class (`river` → `canal`) — class is metadata; identity decision per case.
- Lakes/reservoirs: dam construction creating a reservoir = `replaces` event (river section → water body entity).
- Seasonal/intermittent water: valid-time modelling handles presence/absence.

### 9.6 Point of interest

- Identity = the establishment/feature, not the name. Rebrand/rename = attribute version. Closure → `retired`; a new business at the same address = new entity (chain branches are distinct entities related by `part_of` brand where brand entities exist).
- POIs have the weakest geometry (often a point) and highest churn — expect the highest `possibly_same_as` volume; matching thresholds must be class-specific.
- `serves`/`located_in` relations carry most of the POI's geographic meaning.

### 9.7 Cross-cutting lifecycle rules

- **Class/category change:** an entity changing feature class or category (e.g., `locality`→`city`, `river`→`canal`, POI re-categorisation) keeps its identity; class is versioned metadata on the entity/representation, never a new entity. Only a change of *kind* that breaks all downstream relations warrants review — and even then identity persists with `disputed` status pending evidence.
- **Road split:** a road splitting into two routes = one `split` event producing two successor entities; shared segments keep lineage via `split_from`; each successor claims the source records/IDs matching its extent (generic split mechanics above).
- **Duplicate records:** two source records describing the same real-world feature remain two immutable SourceRecords forever; convergence happens only through `candidate_match` → accepted merge into one entity. Duplicates are never deleted — they are evidence.
- **Retroactively-wrong source:** when a publisher corrects a previously-ingested dataset, the new dataset version is a new SourceRecord set; corrected assertions supersede the wrong ones via transaction time. The wrong assertions are preserved (they were true beliefs at the time) and remain queryable in "as Meridian believed at T" views. If the error was Meridian's transform (not the source's), a new adapter version + re-extraction produces correcting assertions with the defect recorded as a ChangeEvent.
- **Conflicting sources:** disagreement is a first-class state (`disputed`), resolved by policy (source priority/recency/quality) or left visible — never silently overwritten.

## 10. Invariants (testable)

1. Every canonical attribute/geometry traces to ≥1 assertion or observation.
2. No canonical row is ever updated in place; supersession only.
3. Every merge/split/retire has a ChangeEvent with actor, reason, evidence.
4. Every record carries licence-domain lineage sufficient to determine publication eligibility.
5. Every geometry has CRS + axis order + validity status.
6. External source IDs are never discarded, even for merged/retired entities.
7. `possibly_same_as` candidates expire or resolve; they do not silently become `same_as`.
8. Quarantined records cannot appear in any publication manifest.
9. Bitemporal "as-of" queries return the claims Meridian held at transaction time T for world-date D; "current belief" queries apply the documented conflict-resolution policy — the two are different operations and must not be conflated.
10. Re-running the same extraction on the same snapshot is idempotent (same assertions, no duplicates).

## 11. Open questions

- Exact attribute dictionary per feature class (needs dataset profiling — M1/M2).
- Whether buildings need sub-entity parts (building part vs building) — defer.
- Road hierarchy depth vs OSM's way/node model — prototype in M2.
- Handling of linear referencing vs absolute geometry for roads (routes vs ways) — routing task.
- Vertical/3D modelling scope — defer to raster/3D track.
- Whether `entity` should be split into `geo_entity` + `address`/`brand` auxiliary entities — likely yes for brands; ADR later.
