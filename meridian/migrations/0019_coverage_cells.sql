-- GEO-0011 / M9-D — persistent, measured spatial coverage.
--
-- coverage_cells is a per-layer Web-Mercator cell index built from the
-- ACTUAL points of a data layer (not artifact bounding boxes, which
-- count every cell of a country's bbox as covered):
--   layer 'staged'        points of bulk-staged source records
--   layer 'search:<scope>' points of an active search generation
-- Cells are keyed with a dominant-country attribution (country_code of
-- the points in the cell; '' when the source has none) so gaps can be
-- attributed ("N staged features in country XX are served by no active
-- region"). Coarser zooms are derived by summing the base zoom.
CREATE TABLE coverage_builds (
    build_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    layer           text NOT NULL,
    dataset_id      text NOT NULL,
    snapshot_sha256 text NOT NULL,       -- source snapshot or generation_id
    base_zoom       smallint NOT NULL,
    filter          jsonb NOT NULL DEFAULT '{}',
    features_seen   bigint NOT NULL,
    features_binned bigint NOT NULL,
    features_out_of_range bigint NOT NULL,   -- |lat| > 85.0511 (not tileable)
    cells_at_base   bigint NOT NULL,
    built_at        timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX coverage_builds_layer_idx
    ON coverage_builds (layer, dataset_id, snapshot_sha256, built_at DESC);

CREATE TABLE coverage_cells (
    layer           text NOT NULL,
    dataset_id      text NOT NULL,
    snapshot_sha256 text NOT NULL,
    zoom            smallint NOT NULL CHECK (zoom BETWEEN 0 AND 12),
    x               int NOT NULL,
    y               int NOT NULL,
    country_code    text NOT NULL DEFAULT '',
    feature_count   bigint NOT NULL CHECK (feature_count > 0),
    PRIMARY KEY (layer, dataset_id, snapshot_sha256, zoom, x, y,
                 country_code)
);
CREATE INDEX coverage_cells_zxy_idx ON coverage_cells (zoom, x, y);
