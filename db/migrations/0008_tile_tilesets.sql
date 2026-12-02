-- GEO-0006 / M4 — migration 0008: tile tilesets registry.
--
-- A tileset is a built PMTiles archive derived from a pinned release.
-- Rows are append-only build records; activation flips status with at
-- most one active tileset per (release, matrix) — rollback reactivates a
-- retired row, never rewrites an archive.

CREATE TABLE tile_tilesets (
    tileset_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tileset_key      text NOT NULL,
    release_id       uuid NOT NULL REFERENCES releases(release_id),
    matrix_id        text NOT NULL CHECK (matrix_id IN
                       ('webmerc','arctic','antarctic')),
    min_zoom         integer NOT NULL,
    max_zoom         integer NOT NULL,
    status           text NOT NULL DEFAULT 'built'
                     CHECK (status IN ('built','active','retired','failed')),
    pmtiles_locator  text NOT NULL,
    pmtiles_sha256   text NOT NULL,
    tile_count       bigint NOT NULL DEFAULT 0,
    manifest         jsonb NOT NULL DEFAULT '{}',
    created_by       text NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
    activated_at     timestamptz,
    retired_at       timestamptz
);
CREATE UNIQUE INDEX tile_tilesets_key_uniq ON tile_tilesets (tileset_key);
CREATE UNIQUE INDEX tile_tilesets_one_active
    ON tile_tilesets (release_id, matrix_id) WHERE status = 'active';
CREATE INDEX tile_tilesets_release_idx ON tile_tilesets (release_id);
