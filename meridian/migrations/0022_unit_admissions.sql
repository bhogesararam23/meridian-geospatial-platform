-- GEO-0011 / M9-B — per-unit rights admission decisions.
--
-- Some datasets (geoBoundaries) carry a DIFFERENT licence per unit (country
-- boundary file). The dataset-level card is not evidence for any one unit,
-- so each unit gets its own recorded decision, with the licence text the
-- publisher declared, the source, and the hash of the index response it was
-- read from. Append-only: a re-survey adds rows; the latest per unit rules.
CREATE TABLE unit_admissions (
    admission_id    bigserial PRIMARY KEY,
    dataset_id      text NOT NULL,
    unit_key        text NOT NULL,
    boundary_id     text,
    decision        text NOT NULL CHECK (decision IN ('admitted','quarantined')),
    licence_domain  text NOT NULL,
    licence_id      text,
    licence_text    text NOT NULL,
    licence_detail  text,
    boundary_source text,
    reason          text NOT NULL,
    method          text NOT NULL,
    index_url       text NOT NULL,
    index_sha256    text NOT NULL,
    decided_at      timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX unit_admissions_unit ON unit_admissions (dataset_id, unit_key, decided_at DESC);
