-- GEO-0015 / #56 — explicit admission evidence metadata.
--
-- Rule-based unit admission must never masquerade as independent legal
-- verification, and evidence timestamps must record when upstream evidence
-- was actually observed (not when a unit card was later materialized).
ALTER TABLE unit_admissions
    ADD COLUMN verification_status text NOT NULL DEFAULT 'rule_admitted'
        CHECK (verification_status IN (
            'rule_admitted', 'independently_verified',
            'unverified', 'stale', 'quarantined'
        )),
    ADD COLUMN rule_version text NOT NULL DEFAULT 'admission-rules/1.1',
    ADD COLUMN observed_at timestamptz,
    ADD COLUMN expires_at timestamptz,
    ADD COLUMN licence_doc_url text,
    ADD COLUMN source_snapshot_sha256 text,
    ADD COLUMN requires_re_evaluation boolean NOT NULL DEFAULT false;

-- Backfill observed_at for any pre-existing rows from decided_at so
-- historical rows retain their original observation/decision date.
UPDATE unit_admissions
   SET observed_at = decided_at
 WHERE observed_at IS NULL;

UPDATE unit_admissions
   SET verification_status = 'quarantined'
 WHERE decision = 'quarantined' AND verification_status = 'rule_admitted';
