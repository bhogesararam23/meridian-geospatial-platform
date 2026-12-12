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

## Cross-language boundary (TARGET)

When a Rust or Go worker is introduced, it must not import Python modules. Allowed couplings:

- Read content-addressed objects by key.
- Read/write catalogue rows through documented SQL or an internal API.
- Speak HTTP/gRPC with schema-versioned messages.

## Routing package boundary (CURRENT after publish support)

- Postgres holds graph rows and `routing_graph_generations.stats.package` **locator metadata only**.
- Package bytes live in the object store under `routing/graph/<sha256>.mrgpkg.json.gz`.
- Loaders resolve by **key**, never by a developer absolute path recorded as the contract.
