-- GEO-0004 / M2 canonical foundation — migration 0001
-- PostgreSQL 16 + PostGIS 3.4. All times are timestamptz (UTC).
-- Bitemporal convention: valid_from inclusive, valid_to exclusive (NULL=open);
-- recorded_at/superseded_at NULL=superseded_at means current belief.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ============ registry-side canonical anchors (mirror source-manifests) ============
CREATE TABLE sources (
    source_id        text PRIMARY KEY,          -- provider_id
    record           jsonb NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE datasets (
    dataset_id       text PRIMARY KEY,
    provider_id      text NOT NULL REFERENCES sources(source_id),
    record           jsonb NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE dataset_releases (
    release_id       text PRIMARY KEY,          -- e.g. dataset_id@version
    dataset_id       text NOT NULL REFERENCES datasets(dataset_id),
    version          text NOT NULL,
    snapshot_sha256  text,
    licence_domains  text[] NOT NULL DEFAULT '{}',
    record           jsonb NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (dataset_id, version)
);

CREATE TABLE assets (
    asset_id         text PRIMARY KEY,
    release_id       text NOT NULL REFERENCES dataset_releases(release_id),
    locator          text NOT NULL,             -- archive blob sha256 or URL
    sha256           text,
    size_bytes       bigint,
    format           text,
    record           jsonb NOT NULL DEFAULT '{}',
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- ============ extraction staging ============
CREATE TABLE extraction_runs (
    run_id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_sha256  text NOT NULL,
    dataset_id       text NOT NULL REFERENCES datasets(dataset_id),
    release_id       text REFERENCES dataset_releases(release_id),
    asset_id         text REFERENCES assets(asset_id),
    adapter          text NOT NULL,             -- geojson | csv | ...
    adapter_version  text NOT NULL,
    schema_map_version text NOT NULL,
    status           text NOT NULL DEFAULT 'running'
                     CHECK (status IN ('running','completed','failed')),
    records_seen     bigint NOT NULL DEFAULT 0,
    records_accepted bigint NOT NULL DEFAULT 0,
    records_rejected bigint NOT NULL DEFAULT 0,
    warnings         jsonb NOT NULL DEFAULT '[]',
    error            text,
    started_at       timestamptz NOT NULL DEFAULT now(),
    finished_at      timestamptz,
    output_ref       text
);

CREATE TABLE source_records (
    source_record_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id           uuid NOT NULL REFERENCES extraction_runs(run_id),
    dataset_id       text NOT NULL REFERENCES datasets(dataset_id),
    release_id       text REFERENCES dataset_releases(release_id),
    asset_id         text REFERENCES assets(asset_id),
    snapshot_sha256  text NOT NULL,
    source_native_id text NOT NULL,             -- preserved verbatim, may repeat across datasets
    record_locator   text,                      -- file/offset/page
    attributes       jsonb NOT NULL DEFAULT '{}',
    geometry_wkb     bytea,                     -- original geometry, source CRS
    geometry_format  text,
    source_crs       text,                      -- declared, verbatim
    axis_order       text CHECK (axis_order IN ('lon_lat','lat_lon','projected_xy','unknown', NULL)),
    licence_domain   text NOT NULL,
    extracted_at     timestamptz NOT NULL DEFAULT now(),
    -- idempotent re-extraction: one row per (snapshot, adapter, native id, run adapter version)
    UNIQUE (snapshot_sha256, source_native_id, run_id)
);
CREATE INDEX source_records_native_idx ON source_records (dataset_id, source_native_id);
CREATE INDEX source_records_run_idx ON source_records (run_id);

-- ============ canonical identity ============
CREATE TABLE entities (
    entity_id        uuid PRIMARY KEY,          -- UUIDv7 text stored as uuid? keep text for prefix clarity
    entity_class     text NOT NULL,
    lifecycle_status text NOT NULL DEFAULT 'active'
                     CHECK (lifecycle_status IN ('active','retired','merged','split','disputed')),
    public_id        text NOT NULL UNIQUE,      -- mer:entity/<uuid>
    predecessor_id   uuid REFERENCES entities(entity_id),
    successor_id     uuid REFERENCES entities(entity_id),
    licence_domains  text[] NOT NULL DEFAULT '{}',
    created_at       timestamptz NOT NULL DEFAULT now(),
    retired_at       timestamptz
);
CREATE INDEX entities_class_idx ON entities (entity_class);

CREATE TABLE external_identifier_mappings (
    mapping_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id        uuid REFERENCES entities(entity_id),
    source_record_id uuid REFERENCES source_records(source_record_id),
    namespace        text NOT NULL,             -- geonames, osm, overture, whosonfirst, ...
    external_id      text NOT NULL,
    provider_id      text REFERENCES sources(source_id),
    status           text NOT NULL DEFAULT 'candidate'
                     CHECK (status IN ('candidate','confirmed','rejected','conflicted')),
    valid_from       date,
    valid_to         date,
    recorded_at      timestamptz NOT NULL DEFAULT now(),
    superseded_at    timestamptz,
    CHECK (entity_id IS NOT NULL OR source_record_id IS NOT NULL)
);
CREATE INDEX extmap_entity_idx ON external_identifier_mappings (entity_id);
CREATE INDEX extmap_lookup_idx ON external_identifier_mappings (namespace, external_id);

-- ============ bitemporal claim-bearing records ============
-- Assertions: (subject, predicate, object/value) claims with full bitemporal axes.
CREATE TABLE assertions (
    assertion_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_type     text NOT NULL CHECK (subject_type IN ('entity','source_record','external_id')),
    subject_id       text NOT NULL,
    predicate        text NOT NULL,
    object_type      text,                      -- entity | literal | geometry_ref
    object_id        text,
    value            jsonb,                      -- literal claim payload (bounded)
    valid_from       date,
    valid_to         date CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
    valid_from_precision text CHECK (valid_from_precision IN ('day','month','year','decade','unknown')),
    valid_to_precision   text CHECK (valid_to_precision   IN ('day','month','year','decade','unknown')),
    recorded_at      timestamptz NOT NULL DEFAULT now(),
    superseded_at    timestamptz,
    confidence       numeric CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    method           text,
    status           text NOT NULL DEFAULT 'current'
                     CHECK (status IN ('current','disputed','retracted','superseded')),
    origin_type      text NOT NULL CHECK (origin_type IN ('source_record','observation','process')),
    origin_id        uuid,
    licence_domains  text[] NOT NULL DEFAULT '{}',
    created_by       text NOT NULL                -- agent/process identity
);
CREATE INDEX assertions_subject_idx ON assertions (subject_type, subject_id, predicate);
CREATE INDEX assertions_current_idx ON assertions (recorded_at) WHERE superseded_at IS NULL;

CREATE TABLE observations (
    observation_id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    observer         text NOT NULL,              -- agent/process/human id
    method           text NOT NULL,
    method_version   text NOT NULL,
    observed_at      timestamptz NOT NULL,
    claimed_valid_from date,
    claimed_valid_to   date,
    confidence       numeric CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    artifacts        jsonb NOT NULL DEFAULT '[]',-- immutable refs (archive sha256 etc.)
    metadata         jsonb NOT NULL DEFAULT '{}',
    created_at       timestamptz NOT NULL DEFAULT now()
    -- immutable: no UPDATE/DELETE granted (see grants section)
);

CREATE TABLE relationships (
    relationship_id  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rel_type         text NOT NULL,              -- same_as, part_of, contains, ...
    subject_id       uuid NOT NULL REFERENCES entities(entity_id),
    object_id        uuid NOT NULL REFERENCES entities(entity_id),
    valid_from       date,
    valid_to         date CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
    recorded_at      timestamptz NOT NULL DEFAULT now(),
    superseded_at    timestamptz,
    status           text NOT NULL DEFAULT 'candidate'
                     CHECK (status IN ('candidate','accepted','rejected','disputed')),
    confidence       numeric CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    provenance_ids   uuid[] NOT NULL DEFAULT '{}',-- assertion/observation ids
    licence_domains  text[] NOT NULL DEFAULT '{}',
    created_by       text NOT NULL
);
CREATE INDEX rel_subject_idx ON relationships (subject_id, rel_type);
CREATE INDEX rel_object_idx ON relationships (object_id, rel_type);

CREATE TABLE candidate_matches (
    match_id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_record_id uuid NOT NULL REFERENCES source_records(source_record_id),
    entity_id        uuid NOT NULL REFERENCES entities(entity_id),
    score            numeric NOT NULL CHECK (score >= 0 AND score <= 1),
    signals          jsonb NOT NULL DEFAULT '{}',
    valid_from       date,
    valid_to         date,
    recorded_at      timestamptz NOT NULL DEFAULT now(),
    superseded_at    timestamptz,
    status           text NOT NULL DEFAULT 'candidate'
                     CHECK (status IN ('candidate','confirmed_same_as','rejected')),
    created_by       text NOT NULL
);
CREATE INDEX candmatch_sr_idx ON candidate_matches (source_record_id);

-- ============ geometry ============
CREATE TABLE geometry_versions (
    geometry_version_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id          uuid REFERENCES entities(entity_id),
    parent_version_id  uuid REFERENCES geometry_versions(geometry_version_id),
    geom              geometry(Geometry, 4326),   -- canonical lon/lat-first
    geom_type         text,
    source_geometry_wkb bytea,                     -- verbatim original payload
    source_crs        text,                        -- declared, verbatim
    axis_order        text CHECK (axis_order IN ('lon_lat','lat_lon','projected_xy','unknown', NULL)),
    crs_status        text NOT NULL DEFAULT 'declared'
                      CHECK (crs_status IN ('declared','resolved','unknown','quarantined')),
    transform         jsonb NOT NULL DEFAULT '{}', -- proj version, operation, params
    validity          text NOT NULL DEFAULT 'unchecked'
                      CHECK (validity IN ('unchecked','valid','repaired','invalid_quarantined')),
    valid_from        date,
    valid_to          date,
    recorded_at       timestamptz NOT NULL DEFAULT now(),
    superseded_at     timestamptz,
    licence_domains   text[] NOT NULL DEFAULT '{}',
    created_by        text NOT NULL
);
CREATE INDEX geom_entity_idx ON geometry_versions (entity_id);
CREATE INDEX geom_gist_idx ON geometry_versions USING gist (geom);

CREATE TABLE representations (
    representation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id         uuid NOT NULL REFERENCES entities(entity_id),
    geometry_version_id uuid REFERENCES geometry_versions(geometry_version_id),
    attributes        jsonb NOT NULL DEFAULT '{}', -- resolved materialization
    attribute_states  jsonb NOT NULL DEFAULT '{}', -- per-attr value_state
    valid_from        date,
    valid_to          date,
    recorded_at       timestamptz NOT NULL DEFAULT now(),
    superseded_at     timestamptz,
    licence_domains   text[] NOT NULL DEFAULT '{}',
    created_by        text NOT NULL,
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from)
);
CREATE INDEX rep_entity_idx ON representations (entity_id, recorded_at);
-- at most one current representation per entity unless domain says otherwise
CREATE UNIQUE INDEX rep_one_current ON representations (entity_id)
    WHERE superseded_at IS NULL;

CREATE TABLE representation_assertion_links (
    representation_id uuid NOT NULL REFERENCES representations(representation_id),
    assertion_id      uuid NOT NULL REFERENCES assertions(assertion_id),
    attribute_key     text,
    PRIMARY KEY (representation_id, assertion_id, attribute_key)
);

-- ============ proposals / verdicts / policy ============
CREATE TABLE proposals (
    proposal_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_type     text NOT NULL,              -- entity_create, assertion_accept, merge, ...
    subject_refs      jsonb NOT NULL DEFAULT '[]',
    payload           jsonb NOT NULL,             -- schema-validated proposed change
    licence_domains   text[] NOT NULL DEFAULT '{}',
    agent_id          text NOT NULL,
    agent_version     text,
    confidence        numeric CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    idempotency_key   text NOT NULL UNIQUE,
    policy_version    text NOT NULL,
    status            text NOT NULL DEFAULT 'proposed'
                     CHECK (status IN ('proposed','validating','accepted','rejected',
                                       'quarantined','superseded','failed')),
    created_at        timestamptz NOT NULL DEFAULT now(),
    decided_at        timestamptz
);
CREATE INDEX proposals_status_idx ON proposals (status);

CREATE TABLE proposal_verdicts (
    verdict_id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id       uuid NOT NULL REFERENCES proposals(proposal_id),
    verifier_id       text NOT NULL,              -- independent validator identity
    verifier_version  text NOT NULL,
    verdict           text NOT NULL CHECK (verdict IN ('pass','fail','abstain')),
    findings          jsonb NOT NULL DEFAULT '[]',
    evidence_refs     jsonb NOT NULL DEFAULT '[]',
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (proposal_id, verifier_id, verifier_version)  -- one verdict per verifier, immutable
);

CREATE TABLE policy_decisions (
    decision_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id       uuid NOT NULL REFERENCES proposals(proposal_id),
    decision          text NOT NULL CHECK (decision IN ('accept','reject','quarantine','retry')),
    reasons           jsonb NOT NULL DEFAULT '[]',
    checks_run        jsonb NOT NULL DEFAULT '[]',
    policy_version    text NOT NULL,
    decided_by        text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);

-- ============ change events / quality / provenance ============
CREATE TABLE change_events (
    change_event_id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type        text NOT NULL,              -- entity_created, merged, split, retired, ...
    proposal_id       uuid REFERENCES proposals(proposal_id),
    affected_ids      jsonb NOT NULL DEFAULT '[]',
    before_ref        jsonb,
    after_ref         jsonb,
    actor             text NOT NULL,
    reason            text,
    evidence_refs     jsonb NOT NULL DEFAULT '[]',
    policy_rule       text,
    occurred_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX change_events_entity_idx ON change_events USING gin (affected_ids);

CREATE TABLE quality_assessments (
    assessment_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_type      text NOT NULL,
    subject_id        text NOT NULL,
    dimension         text NOT NULL,
    score             numeric,
    rubric_version    text NOT NULL,
    assessor          text NOT NULL,
    method            text NOT NULL,
    evidence          jsonb NOT NULL DEFAULT '[]',
    region            text,
    feature_class     text,
    assessed_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE provenance_links (
    link_id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    from_type         text NOT NULL,              -- source_record|observation|assertion|representation|geometry_version|proposal|change_event
    from_id           uuid NOT NULL,
    to_type           text NOT NULL,
    to_id             uuid NOT NULL,
    relation          text NOT NULL,              -- produced_by|supports|derived_from|accepted_via|...
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (from_type, from_id, to_type, to_id, relation)
);
CREATE INDEX provenance_from_idx ON provenance_links (from_type, from_id);
CREATE INDEX provenance_to_idx ON provenance_links (to_type, to_id);

-- ============ immutability enforcement (application-level guarantee; 
-- a privileged DBA can still bypass — documented, not claimed otherwise) ============
CREATE OR REPLACE FUNCTION reject_mutation() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'immutable table %: UPDATE/DELETE forbidden', TG_TABLE_NAME;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_observations_immutable
    BEFORE UPDATE OR DELETE ON observations
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
CREATE TRIGGER trg_source_records_immutable
    BEFORE UPDATE OR DELETE ON source_records
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
CREATE TRIGGER trg_change_events_immutable
    BEFORE UPDATE OR DELETE ON change_events
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
CREATE TRIGGER trg_verdicts_immutable
    BEFORE UPDATE OR DELETE ON proposal_verdicts
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
CREATE TRIGGER trg_policy_decisions_immutable
    BEFORE UPDATE OR DELETE ON policy_decisions
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
-- NOTE: extraction_runs intentionally NOT immutable — status transitions
-- running→completed/failed are legitimate lifecycle updates.

-- schema_migrations is created/managed by meridian/db.py migration runner.
