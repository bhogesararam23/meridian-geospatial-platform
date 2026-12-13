# System architecture as implemented

**Purpose:** Name the processes and the data they are allowed to own.

**Last verified:** 2026-12-13 (prefer `git rev-parse HEAD`; see `ENGINEERING_STATE.md`).

**Related:** [DATA_MODEL.md](DATA_MODEL.md), [API.md](API.md), [ADR_AUDIT.md](ADR_AUDIT.md). Evolution (PROPOSED): [../architecture/LANGUAGE_STRATEGY.md](../architecture/LANGUAGE_STRATEGY.md), [../architecture/TARGET_ARCHITECTURE.md](../architecture/TARGET_ARCHITECTURE.md).

## Planes

The five planes in `docs/architecture/SYSTEM_ARCHITECTURE.md` are still the split used by the packages. They are no longer only a proposal.

```mermaid
flowchart LR
  sources[Source manifests and archives]
  ops[Acquire extract propose workflow]
  canon[Postgres PostGIS canonical tables]
  engines[Search tiles routing raster]
  public[Gateway and renderer]
  sources --> ops --> canon --> engines --> public
```

| Plane | Code | Owns | Does not own |
| --- | --- | --- | --- |
| Source ecosystem | `source-manifests/`, `meridian/acquire/` | Dataset cards, download policy, checksummed snapshots in `meridian/archive/` | Canonical entities |
| Autonomous operations | `meridian/extract/`, `meridian/canonical/proposals.py`, `meridian/workflow/` | Adapters, proposals, durable stages | Silent merges, OSM mixed into another licence domain |
| Geographic foundation | `db/migrations/0001_canonical_core.sql`, `meridian/canonical/` | Entities, assertions, geometry versions, observations, provenance | Raw archive bytes |
| Engines | `meridian/search/`, `meridian/tile/`, `meridian/routing/`, `meridian/raster/` | Indexes, PMTiles, graph rows, raster products | Rewriting source snapshots |
| Native compute (opt-in) | `native/rust/meridian-geo`, `native/go/meridian-acquire` | CLI / ticket workers for kernels and CAS publish | Policy, Postgres, production defaults |
| Public products | `meridian/gateway/`, `renderer/` | HTTP `/v1`, API keys, the WebGL2 map | A second copy of canonical truth |

## Runtime processes

A deployment runs separate ASGI apps. The gateway does not import the search ranker. It proxies.

| Process | Module | Default listen |
| --- | --- | --- |
| Gateway | `meridian.gateway.server:app` | `8800` in the README; benchmarks have used other free ports |
| Search | `meridian.search.server:app` | `8790` |
| Tiles | `meridian.tile.server:app` | `8787` |
| Routing | `meridian.routing.server:app` | `8791` in earlier local runs |
| Raster | `meridian.raster.server:app` | configured by `MERIDIAN_RASTER_URL` |
| Worker | `meridian workflow run` | claims rows in `workflow_stages` |

`meridian/gateway/proxy.py` maps `/v1/tiles/...` to the tile server's `/tiles/...`, and `/v1/search`, `/v1/geocode`, `/v1/autocomplete`, `/v1/routing`, and `/v1/raster` to those services.

## Request paths

### Search

```mermaid
sequenceDiagram
  participant Browser
  participant Gateway
  participant Postgres
  participant Search
  Browser->>Gateway: GET /v1/search
  Gateway->>Postgres: verify key, increment rate counter, commit, close
  Gateway->>Search: GET /v1/search
  Search->>Postgres: trigram and spatial reads
  Search-->>Gateway: JSON hits
  Gateway->>Postgres: insert usage row, close
  Gateway-->>Browser: JSON hits
```

The gateway closes its authentication connection before the upstream call (`meridian/gateway/server.py`, `access_control`). Direct calls to the search port do not pass through that key check. That difference is measured in `benchmarks/results/load_m9_geo0013.json` and `benchmarks/results/load_m9_geo0013_after.json`.

### Tiles

`tile_plan` in `meridian/tile/jobs.py` reads the release GeoJSON, writes spatial bins, and submits one `tile_partition` workflow per unit from `meridian/tile/spatial.py`. Encode spools features to NDJSON (`meridian/tile/spool.py`), writes one MVT file per tile, and packs a MERPT1 part with `write_tile_part`. Assemble writes a PMTiles archive with `put_file`. `skip_activate` leaves the tileset row at `built`.

### Routing

`meridian/routing/jobs.py` runs acquire, extract, topology, validate, and activate as workflow stages. The active row is in `routing_graph_generations`. `RoutingGraph.load` reads edge rows into memory for A*. The edges are not one JSONB document.

## Failure boundaries

| Failure | What stays up |
| --- | --- |
| Tile archive missing | Search, saved places, and directions in `renderer/src/main.js` still call the gateway. The map canvas reports that tiles are unavailable. |
| Search upstream down | Gateway returns `upstream_unavailable` for `/v1/search`. Tile range reads do not use that process. |
| Rate-limit row rejects the request | Gateway returns 429 and does not call upstream. |
| Licence gate rejects a release | `ReleaseService.build` raises before it loads assertion payloads. |
| Workflow stage exhausts attempts | The workflow row is `failed`. Completed child artifacts stay in the object store because keys are content-addressed. |

## Constraints that are still in force

- ADR-0005 does not choose H3 or S2 for canonical storage. ADR-0016 applies only to tile-build reads.
- ADR-0008: one release cannot mix the `osm` domain with another domain.
- The renderer is TypeScript and WebGL2 (ADR-0011). Opt-in native research crates exist under `native/rust/meridian-geo` and `native/go/` (production defaults remain Python; see `LANGUAGE_MIGRATION_LEDGER.md`).
- Do not point the truncating test helper `tests/db_util.py` at the pilot database `meridian` on port 55432.
