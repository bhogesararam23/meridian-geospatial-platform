-- GEO-0009 / M7 — migration 0012: raster asset + tileset registry.
--
-- Raster assets are immutable COG objects in the content-addressed
-- object store. A raster asset row pins: source dataset, version,
-- content checksum, storage locator, and a STAC-shaped metadata
-- document (bounds, CRS, transform, bands, nodata, licence lineage).
-- Published assets are never mutated — corrections create a new
-- version row. raster_tilesets are published serving configurations
-- over an asset (band selection, resampling, colour map, zoom range,
-- tile encoding) with the same built->active->retired lifecycle as
-- tile_tilesets.

CREATE TABLE raster_assets (
    asset_id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_key         text NOT NULL,             -- deterministic, e.g. <dataset>/<slug>/v<n>
    dataset_id        text NOT NULL,
    collection_id     text,                      -- STAC collection id when applicable
    version           integer NOT NULL DEFAULT 1,
    status            text NOT NULL DEFAULT 'staged'
                      CHECK (status IN ('staged','validated','published',
                                        'retired','quarantined')),
    cog_locator       text NOT NULL,
    cog_sha256        text NOT NULL,
    cog_size_bytes    bigint NOT NULL,
    metadata          jsonb NOT NULL DEFAULT '{}',  -- STAC-shaped raster metadata
    licence_domains   text[] NOT NULL DEFAULT '{}',
    attribution       text,
    created_by        text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    published_at      timestamptz,
    retired_at        timestamptz
);
CREATE UNIQUE INDEX raster_assets_key_ver_uniq
    ON raster_assets (asset_key, version);
CREATE INDEX raster_assets_dataset_idx ON raster_assets (dataset_id);
CREATE INDEX raster_assets_status_idx ON raster_assets (status);

CREATE TABLE raster_tilesets (
    tileset_id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tileset_key       text NOT NULL,
    asset_id          uuid NOT NULL REFERENCES raster_assets(asset_id),
    generation        integer NOT NULL DEFAULT 1,
    config            jsonb NOT NULL DEFAULT '{}',  -- bands/resampling/colormap/format
    min_zoom          integer NOT NULL,
    max_zoom          integer NOT NULL,
    status            text NOT NULL DEFAULT 'built'
                      CHECK (status IN ('built','active','retired','failed')),
    manifest          jsonb NOT NULL DEFAULT '{}',
    created_by        text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    activated_at      timestamptz,
    retired_at        timestamptz
);
CREATE UNIQUE INDEX raster_tilesets_key_gen_uniq
    ON raster_tilesets (tileset_key, generation);
-- at most one active tileset per asset
CREATE UNIQUE INDEX raster_tilesets_one_active
    ON raster_tilesets (asset_id) WHERE status = 'active';
CREATE INDEX raster_tilesets_asset_idx ON raster_tilesets (asset_id);

-- processing lineage: one row per raster processing run/stage output
CREATE TABLE raster_processing (
    processing_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id          uuid REFERENCES raster_assets(asset_id),
    tileset_id        uuid REFERENCES raster_tilesets(tileset_id),
    workflow_id       text,
    stage             text NOT NULL,
    params            jsonb NOT NULL DEFAULT '{}',
    software          jsonb NOT NULL DEFAULT '{}',  -- rasterio/GDAL versions
    input_sha256      text,
    output_sha256     text,
    status            text NOT NULL DEFAULT 'running'
                      CHECK (status IN ('running','completed','failed')),
    detail            jsonb NOT NULL DEFAULT '{}',
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at       timestamptz
);
CREATE INDEX raster_processing_asset_idx ON raster_processing (asset_id);
