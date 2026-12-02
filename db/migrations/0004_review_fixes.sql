-- GEO-0004 / M2 — migration 0004 (adversarial-review fixes)
-- 1. representation_assertion_links: attribute_key was part of PK -> NOT NULL,
--    crashed every link insert. Replace with surrogate key + nullable key.
-- 2. representations/geometry_versions: rep_one_current blocked legitimate
--    disjoint-valid-window histories. Replace with exclusion constraint on
--    generated valid_period (overlap forbidden only among CURRENT rows).
-- 3. entities: status_changed_at for lifecycle timeline; entity_class CHECK.
-- 4. external_identifier_mappings: licence_domains (lineage on mappings).
-- 5. proposals: payload_hash for idempotency-key collision detection.

-- 1. representation_assertion_links
ALTER TABLE representation_assertion_links DROP CONSTRAINT representation_assertion_links_pkey;
ALTER TABLE representation_assertion_links
    ADD COLUMN link_id uuid NOT NULL DEFAULT gen_random_uuid();
ALTER TABLE representation_assertion_links ALTER COLUMN link_id SET DEFAULT gen_random_uuid();
ALTER TABLE representation_assertion_links
    ADD PRIMARY KEY (link_id);
ALTER TABLE representation_assertion_links ALTER COLUMN attribute_key DROP NOT NULL;
CREATE INDEX rep_assert_links_rep_idx ON representation_assertion_links (representation_id);

-- 2a. representations: generated valid_period + exclusion constraint
ALTER TABLE representations
    ADD COLUMN valid_period daterange
    GENERATED ALWAYS AS (daterange(valid_from, valid_to, '[)')) STORED;
DROP INDEX IF EXISTS rep_one_current;
ALTER TABLE representations
    ADD CONSTRAINT rep_no_overlap_current
    EXCLUDE USING gist (entity_id WITH =, valid_period WITH &&)
    WHERE (superseded_at IS NULL);

-- 2b. geometry_versions: same treatment
ALTER TABLE geometry_versions
    ADD COLUMN valid_period daterange
    GENERATED ALWAYS AS (daterange(valid_from, valid_to, '[)')) STORED;
ALTER TABLE geometry_versions
    ADD CONSTRAINT geom_no_overlap_current
    EXCLUDE USING gist (entity_id WITH =, valid_period WITH &&)
    WHERE (superseded_at IS NULL);

-- 3. entities
ALTER TABLE entities
    ADD COLUMN status_changed_at timestamptz;
ALTER TABLE entities
    ADD CONSTRAINT entities_class_check CHECK (entity_class IN (
        'country','first_order_admin','city','town','village','neighbourhood',
        'landuse','waterbody','waterway','poi','building','road',
        'natural_feature','boundary','place'));

-- 4. external_identifier_mappings licence domains
ALTER TABLE external_identifier_mappings
    ADD COLUMN licence_domains text[] NOT NULL DEFAULT '{}';

-- 5. proposals payload hash
ALTER TABLE proposals ADD COLUMN payload_hash text;

-- 6. policy_decisions: 'failed' outcome for apply-time exceptions
ALTER TABLE policy_decisions DROP CONSTRAINT policy_decisions_decision_check;
ALTER TABLE policy_decisions
    ADD CONSTRAINT policy_decisions_decision_check
    CHECK (decision IN ('accept','reject','quarantine','retry','failed'));

-- 7. immutability triggers for provenance + quality evidence
CREATE TRIGGER trg_provenance_immutable
    BEFORE UPDATE OR DELETE ON provenance_links
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();
CREATE TRIGGER trg_quality_immutable
    BEFORE UPDATE OR DELETE ON quality_assessments
    FOR EACH ROW EXECUTE FUNCTION reject_mutation();

-- 8. source_records adapter identity NOT NULL (dedupe key integrity)
UPDATE source_records SET adapter='legacy', adapter_version='0'
    WHERE adapter IS NULL OR adapter_version IS NULL;
ALTER TABLE source_records ALTER COLUMN adapter SET NOT NULL;
ALTER TABLE source_records ALTER COLUMN adapter_version SET NOT NULL;

-- 9. dedup live lineage relationships (merged_into / split_from)
CREATE UNIQUE INDEX rel_lineage_dedup ON relationships (rel_type, subject_id, object_id)
    WHERE status='accepted' AND superseded_at IS NULL
      AND rel_type IN ('merged_into','split_from');
