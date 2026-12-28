# HTTP surfaces that exist

**Purpose:** List routes implemented in the servers. A route not listed here was not found in those modules on 2026-12-13.

**Last verified:** 2026-12-13.

Authentication for data-plane `/v1/*` on the gateway is a bearer key `mrk_...` unless `MERIDIAN_GATEWAY_AUTH=off`. `/v1/admin/*`, `/v1/usage`, and `/v1/raster/cache` use `X-Admin-Token` alone (`MERIDIAN_ADMIN_TOKEN`); they skip API-key checks. Keys, scopes, and the Postgres rate counter are ADR-0015, implemented in `meridian/gateway/auth.py` and `meridian/gateway/ratelimit.py`. The ADR file header still says proposed.

## Gateway (`meridian/gateway/server.py`)

Owned by the gateway process:

| Method | Path |
| --- | --- |
| GET | `/health`, `/metrics` |
| GET | `/v1/system/health`, `/v1/system/capabilities`, `/v1/system/version` |
| GET | `/v1/data/datasets`, `/v1/data/releases`, `/v1/data/releases/{release_key}` |
| GET | `/v1/data/artifacts/{artifact_id}`, `/v1/data/raster`, `/v1/data/freshness` |
| GET | `/v1/data/coverage`, `/v1/data/coverage/grid`, `/v1/data/coverage/gaps` |
| GET | `/v1/data/coverage/cells`, `/v1/data/coverage/attribution` |
| GET | `/v1/data/regions`, `/v1/data/regions/{region_id}`, `/v1/data/regions/{region_id}/package` |
| GET | `/v1/styles`, `/v1/styles/{name}` |
| POST | `/v1/admin/keys`, `/v1/admin/keys/{key_id}/revoke` |
| GET | `/v1/admin/keys`, `/v1/admin/native`, `/v1/usage` |

Proxied (the gateway does not implement the body):

| Prefix | Upstream module |
| --- | --- |
| `/v1/tiles/...` | `meridian/tile/server.py` as `/tiles/...` |
| `/v1/search`, `/v1/search/...` | `meridian/search/server.py` |
| `/v1/geocode/...` | `meridian/search/server.py` |
| `/v1/autocomplete` | `meridian/search/server.py` |
| `/v1/routing/...` | `meridian/routing/server.py` |
| `/v1/raster/...` | `meridian/raster/server.py` |

Errors use a JSON body with a code such as `unauthorized`, `rate_limited`, or `upstream_unavailable`, plus `x-request-id`.

## Search service

See [ENGINES.md](ENGINES.md). Paths are under `/v1` on the search port, and the same paths are reachable through the gateway. Search and geocode hits include `matched_name` as an object `{name, kind, lang, script}` when a name claim matched, or `null`. The display `name` can differ from `matched_name.name` when the query hit an alternate name.

## Tile service

| Method | Path |
| --- | --- |
| GET | `/health`, `/tiles` |
| GET | `/tiles/{tileset_key}/tilejson.json` |
| GET, HEAD | `/tiles/{tileset_key}/archive.pmtiles` |
| GET | `/dynamic/{release_key}/{layer}/{z}/{x}/{y}.mvt` |

TileJSON `bounds` is the extent recorded when the tileset was built, or the whole matrix when none was recorded. `center` is `[lon, lat, zoom]` for WebMercator tilesets. It is computed from the archive index, weighted by stored tile size over the 5th to 95th percentile, so a misplaced source record can widen `bounds` without moving `center`. `tilejson_metadata.data_extent` is the `[west, south, east, north]` of the same percentile span, with west greater than east across the antimeridian; it describes where most of the data is and is not a limit of coverage. Both are omitted when the archive cannot be read.

A tileset key is served whether its status is `built` or `active`. The renderer picks `?tileset=` or else the active row.

## Routing service

`GET /v1/routing/profiles`, `GET /v1/routing/graphs/active`, `GET /v1/routing/nearest`, `POST /v1/routing/route`, `POST /v1/routing/matrix`, `POST /v1/routing/isochrone`, `POST /v1/routing/map-match`.

## Clients

`sdks/python` (`meridian_client`) is the Python client. `sdks/typescript` is the TypeScript package. Neither was published to a public registry in this audit. `meridian.gateway.client` remains only as a deprecated re-export shim.
