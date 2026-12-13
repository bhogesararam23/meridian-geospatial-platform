# Component boundaries

**Status:** CURRENT ownership table with TARGET notes.  
**Companions:** [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md), [../current/ARCHITECTURE.md](../current/ARCHITECTURE.md).

## Ownership rules

| Component | Owns | Must not own | Contract |
| --- | --- | --- | --- |
| Dataset cards / registry | Rights classification, admission, evaluation_only flags | Canonical geometries | `source-manifests/`, registry checks |
| Archive | Immutable source bytes + checksums | Parsed entities | Content-addressed blobs |
| Workflow engine | Stage state, leases, retries | Business geometry truth | Postgres workflow tables |
| Canonical store | Entities, assertions, geometry versions, provenance | Raw archives; derived PMTiles | SQL + proposal intake |
| Object store | Derived artifacts by digest | Canonical edit history | `ObjectStore` key/locator |
| Release engine | Versioned publication manifests + gates | Mixing licence domains | Activate/rollback policy |
| Tile engine | MVT/PMTiles for a pinned release | Canonical writes | Tileset catalogue + store |
| Routing engine | Generations, edges/nodes, packages | Source archive mutation | Generation id + optional `stats.package` key |
| Search engine | Search generations and docs | Canonical merges | Search activate API |
| Raster engine | Derived rasters / COGs | Source rights decisions | Raster products catalogue |
| Gateway | Auth, rate limits, proxy | Engine internals | `/v1/*` |
| Renderer | Presentation | Geographic truth | TileJSON + style |
| Coverage index | Measured Web-Mercator cells + attribution; `append_points` deltas | Fabricating coverage; canonical geometry truth | SQL `coverage_cells` / `coverage_builds` |
| `meridian-geo` (Rust, opt-in) | Pure compute: sphere kernels (haversine/bearing/destination/midpoint/radius_bbox/length/cross-track/rhumb/spherical-area), edge-route, MVT research, connectivity, NDVI, terrain, resample, PIP (+boundary), webmerc aggregate/coarsen | Policy, Postgres, production serve defaults | CLI / keep-alive JSON; env-gated Python bridge; optional `.nodes.json` |
| `meridian-acquire` (Go, opt-in) | Local/HTTPS blob publish + SSRF-safe dial; check/hash/head/verify/verify_blobs/stat/has/purge_tmp/list/inventory (**0.1.10**); Range `partial_path` | Licence admission decisions | Ticket JSON stdin; `MERIDIAN_ACQUIRE_USE_GO` |
| Search viewbox / proximity | Lon/lat filters; antimeridian wrap; analytic `radius_bbox` for reverse prefilters | Fabricating coverage | `bboxutil` + retrieve/rank OR; `_nearby_boxes` |

## Cross-language boundary (CURRENT opt-in + TARGET)

Native workers must not import Python modules. Allowed couplings:

- Read content-addressed objects by key / local derived artifacts (e.g. `MRGBIN01`).
- Read/write catalogue rows through documented SQL or an internal API.
- Speak stdin/stdout JSON, HTTP, or gRPC with schema-versioned messages.
- Python retains policy (licence, URL safety decision) and orchestration.

Landed opt-in examples: `meridian-acquire` (Go), `meridian-geo` / `MrgbinRouter` (Rust).

## Routing package boundary (CURRENT after publish support)

- Postgres holds graph rows and `routing_graph_generations.stats.package` **locator metadata only**.
- Package bytes live in the object store under `routing/graph/<sha256>.mrgpkg.json.gz`.
- Loaders resolve by **key**, never by a developer absolute path recorded as the contract.
- Optional derived `MRGBIN01` under `data/artifacts/` (gitignored) for Rust search; not the archival contract.

