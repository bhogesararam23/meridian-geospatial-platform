-- GEO-0008 / M6 — migration 0010: routing graph.
--
-- Routing graphs are DERIVED, versioned artifacts pinned to source
-- datasets. Generations are immutable once activated; at most one is
-- active globally. Edges are stored once per road segment in a
-- canonical direction; `oneway` selects allowed traversal directions
-- ('no' = both, 'yes' = from_node->to_node only, 'reverse' =
-- to_node->from_node only). The query engine expands directions at
-- request time — no duplicated geometry.
--
-- Licence discipline: every edge carries licence_domain(s) inherited
-- from its source records; a generation's licence_domains is the union.
-- OSM-derived edges may only ever live in 'osm'-domain generations.

CREATE TABLE routing_graph_generations (
    generation_id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_dataset_id    text NOT NULL,
    source_checksums     jsonb NOT NULL DEFAULT '{}',
    graph_schema_version text NOT NULL,
    engine_version       text NOT NULL,
    profile_version      text NOT NULL,
    status               text NOT NULL DEFAULT 'building'
        CHECK (status IN ('building','validating','active','retired',
                          'failed','rolled_back')),
    node_count           bigint NOT NULL DEFAULT 0,
    edge_count           bigint NOT NULL DEFAULT 0,
    minx double precision, miny double precision,
    maxx double precision, maxy double precision,
    licence_domains      text[] NOT NULL DEFAULT '{}',
    stats                jsonb NOT NULL DEFAULT '{}',
    error                text,
    created_by           text NOT NULL,
    created_at           timestamptz NOT NULL DEFAULT clock_timestamp(),
    activated_at         timestamptz,
    retired_at           timestamptz
);
CREATE UNIQUE INDEX routing_gen_one_active
    ON routing_graph_generations ((status)) WHERE status = 'active';

CREATE TABLE routing_nodes (
    generation_id uuid NOT NULL
        REFERENCES routing_graph_generations(generation_id)
        ON DELETE CASCADE,
    node_id       bigint NOT NULL,
    point         geometry(Point, 4326) NOT NULL,
    degree        integer NOT NULL DEFAULT 0,
    PRIMARY KEY (generation_id, node_id)
);
CREATE INDEX routing_nodes_geom_gix
    ON routing_nodes USING gist (point);

CREATE TABLE routing_edges (
    generation_id    uuid NOT NULL
        REFERENCES routing_graph_generations(generation_id)
        ON DELETE CASCADE,
    edge_id          bigint NOT NULL,
    from_node        bigint NOT NULL,
    to_node          bigint NOT NULL,
    geom             geometry(LineString, 4326) NOT NULL,
    length_m         double precision NOT NULL,
    road_class       text NOT NULL,          -- source class, e.g. MTFCC
    road_kind        text NOT NULL DEFAULT 'road'
        CHECK (road_kind IN ('road','ferry','path','cycleway','steps',
                             'pedestrian','other')),
    name             text,
    oneway           text NOT NULL DEFAULT 'no'
        CHECK (oneway IN ('no','yes','reverse')),
    access_vehicle   text NOT NULL DEFAULT 'unknown',
    access_bicycle   text NOT NULL DEFAULT 'unknown',
    access_foot      text NOT NULL DEFAULT 'unknown',
    maxspeed_kmh     double precision,       -- NULL = unknown, never guessed
    surface          text,
    toll             boolean,
    source_feature_id text,                  -- e.g. TIGER LINEARID
    licence_domain   text NOT NULL,
    PRIMARY KEY (generation_id, edge_id)
);
CREATE INDEX routing_edges_geom_gix
    ON routing_edges USING gist (geom);
CREATE INDEX routing_edges_from
    ON routing_edges (generation_id, from_node);
CREATE INDEX routing_edges_to
    ON routing_edges (generation_id, to_node);
CREATE INDEX routing_edges_name_trgm
    ON routing_edges USING gin (name gin_trgm_ops);

-- Turn restrictions / penalties. Applies when traversal enters
-- via_node from in_edge (in its allowed direction) and leaves on
-- out_edge. kind vocabulary mirrors OSM restriction semantics;
-- sources that lack turn data simply produce no rows.
CREATE TABLE routing_turn_restrictions (
    generation_id uuid NOT NULL
        REFERENCES routing_graph_generations(generation_id)
        ON DELETE CASCADE,
    restriction_id bigint GENERATED ALWAYS AS IDENTITY,
    via_node       bigint NOT NULL,
    in_edge        bigint NOT NULL,
    out_edge       bigint NOT NULL,
    kind           text NOT NULL
        CHECK (kind IN ('no_left_turn','no_right_turn','no_straight_on',
                        'no_u_turn','only_straight_on','only_left_turn',
                        'only_right_turn')),
    vehicle_class  text,                     -- NULL = all vehicles
    condition      text,                     -- e.g. 'motorcar:hgv', time expr
    source_feature_id text,
    PRIMARY KEY (generation_id, restriction_id)
);
CREATE INDEX routing_turn_restrictions_via
    ON routing_turn_restrictions (generation_id, via_node);
