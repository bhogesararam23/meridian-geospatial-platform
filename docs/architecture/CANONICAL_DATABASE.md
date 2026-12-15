# Canonical Database Architecture (M2 / GEO-0004)

**Status:** implemented. PostgreSQL 16 + PostGIS 3.4 (`postgis/postgis:16-3.4`, pinned).

## 1. Persistence decision

ADR-0006 Option A (Postgres+PostGIS canonical store) is implemented. Evidence:
ACID canonical writes, GiST spatial indexing, `geometry(Geometry,4326)`
storage, range/exclusion-capable temporal columns, mature ecosystem,
single-node reproducible dev via Docker Compose. Alternatives (SQLite,
lakehouse-first) rejected — see `M2_CANONICAL_IMPLEMENTATION.md` §3.

## 2. Schema layout (`db/migrations/`)

| Migration | Content |
|---|---|
| `0001_canonical_core` | 20 tables: registry anchors (sources, datasets, dataset_releases, assets), extraction staging (extraction_runs, source_records), identity (entities, external_identifier_mappings), bitemporal claims (assertions, observations, relationships, candidate_matches), geometry (geometry_versions, representations, representation_assertion_links), pipeline (proposals, proposal_verdicts, policy_decisions, change_events, quality_assessments, provenance_links), immutability triggers |
| `0002_source_record_idempotency` | source_records dedupe key → (dataset_id, snapshot_sha256, source_native_id, adapter, adapter_version) |
| `0003_clock_timestamp` | recorded_at/superseded_at defaults `now()` → `clock_timestamp()` (statement time, not tx-start) |
| `0004_review_fixes` | adversarial-review remediation: representation_assertion_links surrogate PK + nullable attribute_key; valid-period exclusion constraints (`rep_no_overlap_current`, `geom_no_overlap_current`) replacing single-current indexes; entity_class CHECK + status_changed_at; external_identifier_mappings.licence_domains; proposals.payload_hash; 'failed' policy decision; immutability triggers on provenance_links/quality_assessments; source_records adapter NOT NULL; lineage-relationship dedup index |

Runner: `meridian/db.py` — checksum-verified, per-migration transaction,
`python -m meridian db migrate|status`.

## 3. Bitemporal model

Every claim-bearing table carries:

- `valid_from` / `valid_to` — world time, `[)` semantics, NULL = open
- `valid_from_precision` / `valid_to_precision` — fuzzy precision metadata
- `recorded_at` — when Meridian recorded the belief (`clock_timestamp()`)
- `superseded_at` — NULL = currently believed; set only by accepted
  supersession proposals, never by UPDATE-in-place of the claim itself

Queries (`CanonicalService.assertions_for`, `representations_for`,
`geometry_versions_for`, `resolve_external_id`):

- current belief: `superseded_at IS NULL`
- as-of world date D: `valid_from <= D AND (valid_to IS NULL OR valid_to > D)`
- as-of transaction time T: `recorded_at <= T AND (superseded_at IS NULL OR superseded_at > T)`

Overlap policy: multiple current assertions per (subject,predicate) are
**allowed** — disagreement is first-class. Single-current-interval is
enforced only where the domain requires it (`rep_one_current` partial
unique index on representations).

## 4. Identity

- Internal: UUIDv7 (`meridian/canonical/ids.py`), generated app-side,
  stored as `uuid`. Public: `mer:entity/<uuid>`, derived never stored-as-
  authority (stored for convenience, resolvable via `get_entity_by_public_id`).
- IDs never reused: `entity_create` proposals referencing an existing
  entity_id are rejected by policy.
- Lifecycle: active → retired | merged | split | disputed. Merge marks
  predecessors `merged` + `successor_id`, inserts `merged_into`
  relationships, unions licence domains, re-points live external
  mappings. Split marks parent `split`, creates predecessor-linked
  successors + `split_from` relationships. Predecessors are never deleted.

## 5. Geometry storage

- Canonical: `geometry(Geometry,4326)` with **longitude-first** coordinates
  (CRS84 semantics per ADR-0004). `axis_order` recorded explicitly per row.
- `geometry_versions` preserves: canonical geom, verbatim
  `source_geometry_wkb`, declared `source_crs`, `axis_order`,
  `crs_status` (declared/resolved/unknown/quarantined), transform metadata
  (derivation, warnings, notes, height_type, validity_detail), validity
  (unchecked/valid/repaired/invalid_quarantined), bitemporal axes,
  `parent_version_id` derivation lineage.
- Invalid input → `invalid_quarantined`, original preserved verbatim;
  repair produces a NEW version (`repair_geometry`, shapely.make_valid).
- Unknown/unprojected CRS → quarantined, excluded from spatial ops.
- Antimeridian: canonical `geom` is cut at ±180 (`derivation='antimeridian_cut'`);
  verbatim original in `source_geometry_wkb`. Cut failure → `invalid_quarantined`.
- GiST index on `geom`; `&&` bbox queries verified in benchmarks.

## 6. Integrity & immutability

DB-enforced: PKs, FKs, CHECK constraints (lifecycle/status/axis/CRS/validity
enums, confidence [0,1], valid_to > valid_from), UNIQUE idempotency keys,
partial unique indexes, unique verdict per
(proposal,verifier,version), exclusion constraints forbidding overlapping
CURRENT valid-windows per entity for representations and geometry_versions.
Trigger-enforced immutability on
observations, source_records, change_events, proposal_verdicts,
policy_decisions, provenance_links, quality_assessments (UPDATE/DELETE rejected).

**Honest guarantee:** immutability triggers stop application-level and
accidental mutation; a privileged DBA can still bypass. The guarantee is
"no silent mutation path exists in the application or via ordinary SQL",
not cryptographic immutability. Ledger-style external anchoring is a
future hardening step.

## 7. Concurrency

- Uniqueness is DB-enforced (idempotency keys, external mapping conflicts
  via policy, verdict uniqueness) — no check-then-insert races.
- `decide()` takes `SELECT ... FOR UPDATE` on the proposal row; decision +
  status transition + canonical apply + change events commit atomically.
- Concurrent duplicate submissions tested: 8 racers → 1 proposal row.
- Failed transactions roll back fully (tested).

## 8. Backup & recovery

Dev: `docker compose` named volume `pgdata`. Backup:
`docker exec <container> pg_dump -U $MERIDIAN_PG_USER $MERIDIAN_PG_DB > backup.sql`
Restore into a fresh container before first migrate, or `pg_restore`/`psql`
into an empty DB then `python -m meridian db migrate` (schema_migrations
table is recreated by the runner if absent — for restore fidelity, dump
includes it). Migration interruption is safe: each migration + its
schema_migrations row commit atomically; checksum mismatch on re-run is a
hard error.

## 9. Dev environment

```bash
cp .env.example .env   # set MERIDIAN_PG_PASSWORD
docker compose up -d  # postgis on 127.0.0.1:55432
python -m meridian db migrate
python -m unittest discover -s tests   # DB tests run when env vars set
```

No credentials committed; `.env*` gitignored except `.env.example`.
