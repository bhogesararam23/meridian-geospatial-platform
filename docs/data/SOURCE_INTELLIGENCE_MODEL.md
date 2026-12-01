# Source Intelligence Model

**Status:** M1 baseline (GEO-0002). Defines the concepts the source registry implements. Licensing policy remains `docs/data/DATA_AND_LICENSING_POLICY.md`; this document covers *registry semantics*, not rights analysis.

## 1. Concepts

Five distinct concepts. Conflating them is the most common registry defect — a portal is not a dataset, and a dataset is not its licence.

| Concept | Definition | Identity |
|---|---|---|
| **Source provider** | The organisation, institution, platform, researcher, community, or individual responsible for publishing geographic information. | `provider_id` (stable slug) |
| **Dataset** | A specific, identifiable geographic data product published by a provider (e.g., "Natural Earth 10m cultural vectors"). A dataset may contain many files and layers. | `dataset_id` |
| **Dataset release** | A particular published revision/snapshot of a dataset (version, release date, checksum set). Releases are immutable facts about what was published. | `release_id` = dataset_id + version |
| **Dataset asset** | An independently distributable component: a file, API resource, theme, table, or layer — each potentially with its own licence/scope. | asset path within a release |
| **Evidence** | Documents and observations supporting claims about a record: licence texts, landing pages, terms pages, access checks. Evidence supports *claims*, not just records. | evidence entries inside cards |

A **portal** (data.gov.in, data.gov.au, HDX, ArcGIS Hub) is a *discovery location* and may itself be a provider for datasets it publishes directly — but datasets it merely hosts belong to their original publishers. Hosting platform licence ≠ dataset licence.

## 2. Licence scope

Licence terms may apply at any level: provider-wide, dataset-wide, per-release, per-theme, per-layer, per-asset. The schema therefore attaches licence blocks at the level where evidence exists and **never inherits** a broader scope's terms downward without explicit evidence. Mixed-licence datasets are first-class (e.g., Overture `places` is per-source SPDX; a GeoPackage may contain layers under different terms).

## 3. Registry layout

```
source-manifests/
  README.md
  schema/
    source-provider.schema.json
    dataset-card.schema.json
  providers/<provider_id>.json
  datasets/<dataset_id>.json
```

- One JSON file per provider and per dataset — small diffs, mergeable, reviewable.
- Records are plain JSON documents; the conceptual identity (`provider_id`, `dataset_id`, `release_id`) is stable across any future storage migration.
- Bulk source files are never stored here (existing README rule).

## 4. Lifecycle model

Two orthogonal axes — never conflated (DATA_AND_LICENSING_POLICY §7.1 rule 8):

**Evaluation status** (how far evaluation has progressed):
`discovered → under_evaluation → verified → (approved path) | rejected`

**Admission status** (policy §9 vocabulary, verbatim):
`candidate → accepted | accepted_with_restrictions | quarantined | rejected → deprecated`

| Combination | Meaning |
|---|---|
| `candidate` + `discovered/under_evaluation` | Known to exist; evaluation incomplete |
| `quarantined` | Ambiguous/conflicting/missing rights evidence; blocks all publication |
| `accepted` | Licence classified, evidence attached, permitted use verified |
| `accepted_with_restrictions` | As accepted + non-empty `restrictions[]` (e.g., G-NAF mail carve-out, IGO non-endorsement) |
| `rejected` | Evaluated and declined (e.g., rights incompatible, superseded) |
| `deprecated` | Was usable; upstream discontinued or replaced |

**Eligibility rule (fail-closed):** only `accepted` and `accepted_with_restrictions` records may be marked acquisition-eligible. `quarantined`, `candidate`, `rejected`, `deprecated` never are. Verification of *metadata* does not imply verification of *permitted use* — the licence block carries its own `verification` state.

**Domain tagging:** every dataset record carries `licence_domain` from the policy §7 domain set (`open`, `sharealike`, `osm`, `restricted`, `original`) or `unclassified`. OSM-derived datasets are always `osm` and additionally flagged `evaluation_only: true` — they cannot enter ordinary acquisition eligibility regardless of admission status (ADR-0008).

## 5. Evidence model

Every licence-relevant claim cites evidence: `{url, supports, checked_at, result}`. Claims without evidence stay `unknown`. Evidence is snapshotted at evaluation time (URLs + check dates are durable even if pages change). Per-claim evidence beats per-record evidence: a dataset's licence claim and its coverage claim may rest on different documents.

## 6. Connection to the canonical data model

Registry records are **evidence about sources**, not geographic facts. The mapping to canonical concepts:

| Registry concept | Canonical concept (CANONICAL_GEOGRAPHIC_DATA_MODEL §3) |
|---|---|
| Dataset release acquisition | `SourceRecord` set (immutable snapshot, checksum-pinned) |
| Dataset card | Dataset-card metadata → governs admission/provenance, never entity attributes |
| Licence domain | `domain` axis on SourceRecord/Assertion per policy §7.1 |
| Evidence entries | Support `Observation`/provenance chain |
| Lifecycle transitions | `ChangeEvent`s in the governance store |

Registry → canonical flow is one-directional at M1: the registry decides *what may be acquired*; acquisition produces immutable source snapshots; nothing in the registry asserts geographic truth.

## 7. Agent-compatibility rules (M1 scope)

- Agents may propose registry changes; transitions to `accepted*`/`quarantined`/`rejected`/`deprecated` require the documented evidence rules — an agent's confidence score is not evidence.
- Every record change is a git commit; the registry's audit trail is its history.
- No hosted services required: validation, summary, and tests run fully offline.
- Unknown stays unknown; conflicting licence claims → `quarantined`, never a guess.

## 8. Migration path

File-based JSON is the v1 store. A future migration to Postgres preserves identity by keeping `provider_id`/`dataset_id`/`release_id` as primary keys and serializing each record's JSON as the row payload (or normalizing later without changing IDs). No field depends on filesystem layout.
