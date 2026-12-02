-- GEO-0005 / M3 — migration 0005: durable workflow engine + releases +
-- entity-resolution/quality extensions.
--
-- Orchestration decision (ADR-0007): Postgres-backed durable queue chosen
-- over Temporal — same durability domain as canonical store, SKIP LOCKED
-- claiming, no new infrastructure. Delivery is AT-LEAST-ONCE; all effects
-- are idempotent. No exactly-once claims.

-- ============ workflow engine ============
CREATE TABLE workflows (
    workflow_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind              text NOT NULL,               -- e.g. 'ingest_dataset'
    idempotency_key   text NOT NULL UNIQUE,        -- deterministic dedup key
    status            text NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','running','completed',
                                       'failed','cancelled')),
    input             jsonb NOT NULL DEFAULT '{}',
    output            jsonb,
    error             jsonb,
    current_stage     text,
    correlation_id    text,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    started_at        timestamptz,
    finished_at       timestamptz
);
CREATE INDEX workflows_status_idx ON workflows (status, created_at);

CREATE TABLE workflow_stages (
    stage_id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_id       uuid NOT NULL REFERENCES workflows(workflow_id),
    stage             text NOT NULL,               -- ordinal name in pipeline
    seq               integer NOT NULL,
    status            text NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','claimed','completed',
                                       'failed','dead','skipped')),
    attempt           integer NOT NULL DEFAULT 0,
    max_attempts      integer NOT NULL DEFAULT 3,
    next_attempt_at   timestamptz,
    lease_owner       text,
    lease_expires_at  timestamptz,
    heartbeat_at      timestamptz,
    input             jsonb NOT NULL DEFAULT '{}',
    output            jsonb,
    error             jsonb,
    idempotency_key   text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    started_at        timestamptz,
    completed_at      timestamptz,
    UNIQUE (workflow_id, stage),
    UNIQUE (workflow_id, idempotency_key)
);
CREATE INDEX stages_claim_idx ON workflow_stages (status, next_attempt_at)
    WHERE status IN ('pending','claimed');

CREATE TABLE stage_attempts (                 -- append-only audit log
    attempt_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    stage_id         uuid NOT NULL REFERENCES workflow_stages(stage_id),
    attempt_no       integer NOT NULL,
    worker_id        text NOT NULL,
    outcome          text NOT NULL
                     CHECK (outcome IN ('success','retryable_error',
                                       'permanent_error','lease_expired')),
    error            jsonb,
    started_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at      timestamptz,
    UNIQUE (stage_id, attempt_no, worker_id)
);
CREATE INDEX stage_attempts_stage_idx ON stage_attempts (stage_id, attempt_no);

-- ============ entity resolution extensions ============
ALTER TABLE candidate_matches
    ADD COLUMN algorithm_version text,
    ADD COLUMN threshold          numeric,
    ADD COLUMN decision           text
        CHECK (decision IN ('no_match','possible','strong','rejected',
                            'confirmed_proposal')),
    ADD COLUMN rationale          text;
ALTER TABLE candidate_matches DROP CONSTRAINT candidate_matches_status_check;
ALTER TABLE candidate_matches
    ADD CONSTRAINT candidate_matches_status_check
    CHECK (status IN ('candidate','possible','strong','confirmed_same_as',
                      'rejected','no_match'));

-- ============ quality assessment extensions ============
ALTER TABLE quality_assessments
    ADD COLUMN rule_id     text,
    ADD COLUMN result      text
        CHECK (result IN ('pass','warning','fail','quarantined')),
    ADD COLUMN severity    text CHECK (severity IN ('info','low','medium',
                                                     'high','critical')),
    ADD COLUMN details     jsonb NOT NULL DEFAULT '{}';

-- ============ publication / releases ============
CREATE TABLE releases (
    release_id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    release_key       text NOT NULL UNIQUE,      -- human key e.g. rel-2026-12-02-01
    version           integer NOT NULL,
    status            text NOT NULL DEFAULT 'built'
                      CHECK (status IN ('built','active','retired','failed')),
    scope             jsonb NOT NULL DEFAULT '{}',
    manifest          jsonb NOT NULL,
    manifest_sha256   text NOT NULL,
    licence_domains   text[] NOT NULL DEFAULT '{}',
    policy_version    text,
    quality_profile   text,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    activated_at      timestamptz,
    retired_at        timestamptz
);
CREATE UNIQUE INDEX releases_one_active ON releases ((status))
    WHERE status = 'active';   -- at most one active release

CREATE TABLE release_artifacts (
    artifact_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    release_id        uuid NOT NULL REFERENCES releases(release_id),
    kind              text NOT NULL,             -- manifest|geojson|gpkg|parquet|...
    locator           text NOT NULL,             -- content-addressed path/URI
    sha256            text NOT NULL,
    size_bytes        bigint,
    record_count      integer,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (release_id, kind, locator)
);

CREATE TABLE release_activations (               -- append-only activation log
    activation_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    release_id        uuid NOT NULL REFERENCES releases(release_id),
    action            text NOT NULL CHECK (action IN ('activate','rollback')),
    previous_release_id uuid REFERENCES releases(release_id),
    actor             text NOT NULL,
    reason            text,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER trg_release_activations_immutable
    BEFORE UPDATE OR DELETE ON release_activations
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();

CREATE TRIGGER trg_stage_attempts_immutable
    BEFORE UPDATE OR DELETE ON stage_attempts
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
