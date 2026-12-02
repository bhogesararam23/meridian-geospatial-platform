-- GEO-0004 / M2 — migration 0002
-- Fix source_records idempotency: dedupe key must not include run_id,
-- otherwise re-extraction creates duplicates. Adapter identity moves onto
-- the record; run_id records the run that first materialized the row.

ALTER TABLE source_records
    ADD COLUMN adapter text,
    ADD COLUMN adapter_version text;

ALTER TABLE source_records
    DROP CONSTRAINT source_records_snapshot_sha256_source_native_id_run_id_key;

CREATE UNIQUE INDEX source_records_idem_uidx
    ON source_records (dataset_id, snapshot_sha256, source_native_id,
                       adapter, adapter_version)
    WHERE adapter IS NOT NULL;

-- partial unique: one *current* confirmed mapping per (namespace, external_id)
-- is NOT enforced globally — the same external id may legitimately map to
-- different entities in different validity windows; conflict detection is a
-- policy concern, surfaced via status='conflicted'.
