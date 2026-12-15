-- GEO-0011 / M9-C — bounded-memory, resumable bulk ingestion.
--
-- ingest_checkpoints: one row per (kind, dataset, snapshot, member,
--   filter-hash) job. The cursor (lines_done) is updated in the SAME
--   transaction as the batch it covers, so a crash/kill at any instant
--   leaves cursor and data consistent and the job can resume.
-- source_alt_names: immutable staging tier for alternate-name
--   assertions (GeoNames alternateNamesV2 and similar). Bound to the
--   source snapshot and licence domain; never mutates source_records.

CREATE TABLE ingest_checkpoints (
    job_key        text PRIMARY KEY,
    kind           text NOT NULL,
    dataset_id     text NOT NULL REFERENCES datasets(dataset_id),
    snapshot_sha256 text NOT NULL,
    member         text NOT NULL,
    run_id         uuid REFERENCES extraction_runs(run_id),
    status         text NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running','completed','failed')),
    lines_done     bigint NOT NULL DEFAULT 0,
    rows_seen      bigint NOT NULL DEFAULT 0,
    rows_inserted  bigint NOT NULL DEFAULT 0,
    rows_duplicate bigint NOT NULL DEFAULT 0,
    rows_rejected  bigint NOT NULL DEFAULT 0,
    rows_filtered  bigint NOT NULL DEFAULT 0,
    batch_size     int NOT NULL,
    warnings       jsonb NOT NULL DEFAULT '[]',
    error          text,
    started_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at    timestamptz
);
CREATE INDEX ingest_checkpoints_dataset_idx
    ON ingest_checkpoints (dataset_id, kind, status);

CREATE TABLE source_alt_names (
    dataset_id       text NOT NULL REFERENCES datasets(dataset_id),
    snapshot_sha256  text NOT NULL,
    alt_name_id      bigint NOT NULL,          -- source's own id, verbatim
    source_native_id text NOT NULL,            -- id of the feature it names
    lang             text,                     -- source isolanguage, verbatim
    name             text NOT NULL,
    is_preferred     boolean NOT NULL DEFAULT false,
    is_short         boolean NOT NULL DEFAULT false,
    is_colloquial    boolean NOT NULL DEFAULT false,
    is_historic      boolean NOT NULL DEFAULT false,
    valid_from       text,
    valid_to         text,
    licence_domain   text NOT NULL,
    PRIMARY KEY (dataset_id, snapshot_sha256, alt_name_id)
);
CREATE INDEX source_alt_names_feature_idx
    ON source_alt_names (dataset_id, snapshot_sha256, source_native_id);
