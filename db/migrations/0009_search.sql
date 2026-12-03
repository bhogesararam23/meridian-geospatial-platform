-- GEO-0007 / M5 — migration 0009: searchable gazetteer.
--
-- pg_trgm must exist before the trigram indexes below.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- Search documents are DERIVED artifacts pinned to a canonical release.
-- They never mutate canonical truth; generations are immutable and
-- activated atomically (built -> validating -> active -> retired).
--
-- Physical model: one row per searchable name variant (search_names)
-- rather than a JSON blob — prefix/trigram/tsvector indexes operate
-- per-name. Documents carry the geographic + administrative context.

CREATE TABLE search_index_generations (
    generation_id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    release_id             uuid NOT NULL REFERENCES releases(release_id),
    release_manifest_sha256 text NOT NULL,
    search_schema_version  text NOT NULL,
    normalization_version  text NOT NULL,
    ranking_version        text NOT NULL,
    status                 text NOT NULL DEFAULT 'building'
        CHECK (status IN ('building','validating','active','retired',
                          'failed','rolled_back')),
    doc_count              bigint NOT NULL DEFAULT 0,
    name_count             bigint NOT NULL DEFAULT 0,
    prefix_count           bigint NOT NULL DEFAULT 0,
    stats                  jsonb NOT NULL DEFAULT '{}',
    error                  text,
    created_by             text NOT NULL,
    created_at             timestamptz NOT NULL DEFAULT clock_timestamp(),
    activated_at           timestamptz,
    retired_at             timestamptz
);
CREATE UNIQUE INDEX search_gen_one_active
    ON search_index_generations ((status)) WHERE status = 'active';
-- NOTE: partial unique on constant expression enforces at most one
-- active generation globally. Simpler and stricter than per-release.

CREATE TABLE search_documents (
    doc_id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    generation_id    uuid NOT NULL REFERENCES search_index_generations,
    entity_id        uuid NOT NULL REFERENCES entities(entity_id),
    public_id        text NOT NULL,
    entity_class     text NOT NULL,
    feature_type     text NOT NULL DEFAULT 'place',
    -- feature_type vocabulary: country|region|locality|neighbourhood|
    -- poi|natural|water|infrastructure|address|postal|other
    display_name     text NOT NULL,
    point            geometry(Point, 4326),
    geom             geometry(Geometry, 4326),   -- full geometry if any
    minx             double precision,
    miny             double precision,
    maxx             double precision,
    maxy             double precision,
    country_code     text,
    admin1_code      text,
    admin2_code      text,
    admin1_name      text,
    admin2_name      text,
    locality_name    text,
    neighbourhood    text,
    postal_code      text,
    street_name      text,
    house_number     text,
    category         text,
    categories       text[] NOT NULL DEFAULT '{}',
    population       integer,
    importance       double precision,
    licence_domains  text[] NOT NULL DEFAULT '{}',
    attribution      jsonb NOT NULL DEFAULT '{}',
    quality          jsonb NOT NULL DEFAULT '{}',
    source_versions  jsonb NOT NULL DEFAULT '{}',
    created_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (generation_id, entity_id)
);
CREATE INDEX search_docs_gen_idx   ON search_documents (generation_id);
CREATE INDEX search_docs_class_idx ON search_documents (generation_id, entity_class);
CREATE INDEX search_docs_country_idx ON search_documents (generation_id, country_code);
CREATE INDEX search_docs_type_idx  ON search_documents (generation_id, feature_type);
CREATE INDEX search_docs_postal_idx ON search_documents (generation_id, postal_code);
CREATE INDEX search_docs_point_gist ON search_documents USING gist (point);
CREATE INDEX search_docs_geom_gist  ON search_documents USING gist (geom);
CREATE INDEX search_docs_bbox_gist  ON search_documents USING gist
    (ST_MakeEnvelope(minx, miny, maxx, maxy, 4326));

CREATE TABLE search_names (
    name_id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    generation_id  uuid NOT NULL,
    doc_id         uuid NOT NULL REFERENCES search_documents(doc_id)
                   ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN
                     ('primary','alt','ascii','translit','collation',
                      'historic','abbr')),
    name           text NOT NULL,          -- original source string
    norm           text NOT NULL,          -- normalized match form
    fold           text NOT NULL,          -- diacritic-insensitive fold
    roman          text,                   -- deterministic romanization
    lang           text NOT NULL DEFAULT 'und',
    script         text NOT NULL DEFAULT 'zyyy',
    is_preferred   boolean NOT NULL DEFAULT false,
    is_short       boolean NOT NULL DEFAULT false,
    is_colloquial  boolean NOT NULL DEFAULT false,
    tsv            tsvector GENERATED ALWAYS AS
                     (to_tsvector('simple', norm)) STORED,
    UNIQUE (generation_id, doc_id, kind, norm, lang)
);
CREATE INDEX search_names_doc_idx   ON search_names (doc_id);
CREATE INDEX search_names_gen_idx   ON search_names (generation_id);
CREATE INDEX search_names_tsv_gin   ON search_names USING gin (tsv);
CREATE INDEX search_names_norm_trgm ON search_names USING gin (norm gin_trgm_ops);
CREATE INDEX search_names_fold_trgm ON search_names USING gin (fold gin_trgm_ops);
CREATE INDEX search_names_prefix_btree ON search_names (generation_id, norm);

-- Autocomplete prefix index: bounded prefix keys (2-3 chars) per name
-- token + full-string start. Rows are small and generation-scoped.
CREATE TABLE search_name_prefixes (
    generation_id uuid NOT NULL,
    prefix        text NOT NULL,
    name_id       uuid NOT NULL REFERENCES search_names(name_id)
                  ON DELETE CASCADE,
    PRIMARY KEY (generation_id, prefix, name_id)
);
CREATE INDEX search_prefix_lookup ON search_name_prefixes
    (generation_id, prefix);

-- Provenance: which source records fed each document (licence audit).
CREATE TABLE search_document_sources (
    doc_id           uuid NOT NULL REFERENCES search_documents(doc_id)
                     ON DELETE CASCADE,
    source_record_id uuid NOT NULL,
    dataset_id       text NOT NULL,
    role             text NOT NULL DEFAULT 'primary',
    PRIMARY KEY (doc_id, source_record_id, role)
);
CREATE INDEX search_doc_src_rec_idx ON search_document_sources
    (source_record_id);
