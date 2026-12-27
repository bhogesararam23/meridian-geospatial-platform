# Canonical data model as stored

**Purpose:** State the tables and the publication rules the code enforces.

**Last verified:** 2026-12-13.

**Schema:** `db/migrations/0001_canonical_core.sql` and later migrations through `0022_unit_admissions.sql`.

## Records

| Table | Role |
| --- | --- |
| `entities` | One canonical thing. `entity_id` is a UUID. `public_id` is the external stable id. `licence_domains` is a text array. `lifecycle_status` includes `active`. |
| `assertions` | A claim about a subject. `subject_id` is text, not uuid. Current claims have `status = 'current'` and `superseded_at IS NULL`. The value is JSON. Accepted `entity_create` apply writes the attribute assertions in one batch. |
| `geometry_versions` | A geometry for an entity. `geom` is `geometry(Geometry, 4326)`. `validity` and `crs_status` can be `invalid_quarantined` or `quarantined`. |
| `observations` | Evidence attached to a method and a time. Separate from assertions. |
| `provenance_links` | Directed links. Publication requires `relation = 'derived_from'` from a `source_record` to the entity. |
| `source_records` | One extracted record. `licence_domain` is a single domain. |
| `quality_assessments` | `result` is `pass`, `warning`, `fail`, or `quarantined` (migration `0005_workflow_releases.sql`). When `quality_profile` is `default`, `resolve_profile` applies a class profile if one exists. Buildings require geometry and do not require a name. Assessments are inserted in batches of 500; a replay keeps the same deterministic ids. |
| `releases` | A publication. `manifest` is JSONB. Large manifests are compacted when they exceed `MERIDIAN_RELEASE_INLINE_MANIFEST_MAX`. |

ADR-0001's decision, separating evidence from canonical claims, is what these tables implement. The ADR header still says the field-level companion document is proposed. The migration is the field list.

## Licence gate

`ReleaseService._check_gates_sql` in `meridian/release/engine.py` runs before assertion values or WKB are loaded. It rejects:

- A domain outside `open`, `sharealike`, `osm`, `restricted`, `original`, `unclassified`.
- `unclassified`.
- `restricted` unless `allow_restricted` is true.
- `osm` together with any other domain.
- An entity with no `derived_from` source-record link.
- Quality results `fail` or `quarantined` on an in-scope source record.
- A current geometry with `validity = 'invalid_quarantined'` or `crs_status = 'quarantined'`.

Above `MERIDIAN_RELEASE_FULL_STATE_MAX` (default 2000 entities), a GeoJSON-only build streams features in batches of 256 and stores geometry-selection fields plus assertion counts in the manifest. Parquet and GeoPackage are refused at that size because those writers still build an in-memory table.

## Coverage counts

`meridian/coverage.py` `attribution` aggregates `coverage_cells` (migration `0019_coverage_cells.sql`).

- `staged_features` is the sum of staged `feature_count`.
- `served_features` is the sum of served `feature_count`. It is not `LEAST(staged, served)`.
- `unserved_features` is the sum over cells of `max(0, staged - served)`.

A cell with more indexed points than staged points no longer hides those indexed points, and it does not cancel a gap in a different cell.

The database test `tests/test_coverage_cells.py` was edited to match that definition. It was not executed in the 2026-12-13 session, because the suite truncates canonical tables.

## Identifiers

ADR-0002 describes opaque internal ids, stable public ids, and preserved external ids. `entities.entity_id` and `entities.public_id` are that split. External ids live in `external_identifier_mappings` in the same migration.

## What is not global

The local pilot release key is `rel-m5-pilot-01`. Its entity count on the pilot database was 51,246. That is not a world gazetteer. The Delaware routing generation (`source_dataset_id = census-tiger-line`, 167,746 nodes, 334,879 edges) is not a world road graph.
