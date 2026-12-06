-- GEO-0011 / M9-K — region registry and independently activatable
-- regional releases.
--
-- A region is a named geographic product scope (bounds + countries). A
-- region RELEASE is one versioned, checksum-verified `.mrregion` package
-- built from the then-active vector/raster artifacts (spatially subset to
-- the region) plus the identity of the sources it was cut from. At most
-- one release per region is ACTIVE; activating a release retires only
-- that region's previous one, so regions ship and roll back independently.
CREATE TABLE regions (
    region_id    text PRIMARY KEY
                 CHECK (region_id ~ '^[a-z0-9][a-z0-9-]{0,62}$'),
    name         text NOT NULL,
    bounds       jsonb NOT NULL,          -- {west,south,east,north}
    countries    text[] NOT NULL DEFAULT '{}',
    description  text,
    created_at   timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE region_releases (
    release_id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    region_id           text NOT NULL REFERENCES regions(region_id),
    version             integer NOT NULL,
    status              text NOT NULL DEFAULT 'built'
                        CHECK (status IN ('built','active','retired','failed')),
    package_locator     text NOT NULL,
    package_sha256      text NOT NULL,
    package_size_bytes  bigint NOT NULL,
    manifest            jsonb NOT NULL,
    source_versions     jsonb NOT NULL DEFAULT '{}',
    built_at            timestamptz NOT NULL DEFAULT clock_timestamp(),
    activated_at        timestamptz,
    retired_at          timestamptz,
    UNIQUE (region_id, version)
);
CREATE UNIQUE INDEX region_releases_one_active
    ON region_releases (region_id) WHERE status = 'active';
