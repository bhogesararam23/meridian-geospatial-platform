-- GEO-0004 / M2 — migration 0003
-- Bitemporal correctness: now() is transaction-START time, which collapses
-- distinct recorded_at/superseded_at values inside one transaction.
-- clock_timestamp() is statement time — required so "what did Meridian
-- believe at transaction time T" has meaningful granularity.

ALTER TABLE assertions        ALTER COLUMN recorded_at   SET DEFAULT clock_timestamp();
ALTER TABLE representations   ALTER COLUMN recorded_at   SET DEFAULT clock_timestamp();
ALTER TABLE relationships     ALTER COLUMN recorded_at   SET DEFAULT clock_timestamp();
ALTER TABLE geometry_versions ALTER COLUMN recorded_at   SET DEFAULT clock_timestamp();
ALTER TABLE external_identifier_mappings ALTER COLUMN recorded_at SET DEFAULT clock_timestamp();
ALTER TABLE change_events     ALTER COLUMN occurred_at   SET DEFAULT clock_timestamp();
ALTER TABLE quality_assessments ALTER COLUMN assessed_at  SET DEFAULT clock_timestamp();
ALTER TABLE provenance_links  ALTER COLUMN created_at    SET DEFAULT clock_timestamp();
ALTER TABLE observations      ALTER COLUMN created_at    SET DEFAULT clock_timestamp();
ALTER TABLE entities          ALTER COLUMN created_at    SET DEFAULT clock_timestamp();
ALTER TABLE proposals         ALTER COLUMN created_at    SET DEFAULT clock_timestamp();
ALTER TABLE policy_decisions  ALTER COLUMN created_at    SET DEFAULT clock_timestamp();
ALTER TABLE proposal_verdicts ALTER COLUMN created_at    SET DEFAULT clock_timestamp();
ALTER TABLE source_records    ALTER COLUMN extracted_at  SET DEFAULT clock_timestamp();
