-- GEO-0005 adversarial-review remediation (review 1: data integrity).
--
-- 1) candidate_matches: unique partial index on the current candidate pair
--    so concurrent/zombie workers cannot double-insert (match engine now
--    uses ON CONFLICT DO NOTHING against this index).
-- 2) workflow_stages.retry_epoch + stage_attempts.retry_epoch: operator
--    retries (retry_stage) reset attempt=0 for a fresh retry budget, which
--    used to collide with the (stage_id, attempt_no, worker_id) audit
--    uniqueness and silently drop new attempt rows. The epoch keeps the
--    audit trail complete across retries.

CREATE UNIQUE INDEX IF NOT EXISTS candidate_matches_current_pair_uniq
    ON candidate_matches (source_record_id, entity_id)
    WHERE superseded_at IS NULL;

ALTER TABLE workflow_stages
    ADD COLUMN IF NOT EXISTS retry_epoch integer NOT NULL DEFAULT 0;
ALTER TABLE stage_attempts
    ADD COLUMN IF NOT EXISTS retry_epoch integer NOT NULL DEFAULT 0;

ALTER TABLE stage_attempts
    DROP CONSTRAINT IF EXISTS stage_attempts_stage_id_attempt_no_worker_id_key;

CREATE UNIQUE INDEX IF NOT EXISTS stage_attempts_uniq
    ON stage_attempts (stage_id, retry_epoch, attempt_no, worker_id);
