# Language strategy

**Status:** PROPOSED technical preference. Binding product-image / promote / sunset policy is **accepted** in [ADR-0019](../../decisions/adr/ADR-0019-native-kernel-promotion-policy.md).  
**Authority:** This file is the language selection source for migration planning. Approved binding decisions still live in `decisions/adr/`.  
**Companions:** [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md), [../roadmap/TECHNOLOGY_EVOLUTION.md](../roadmap/TECHNOLOGY_EVOLUTION.md), [../engineering/LANGUAGE_MIGRATION_LEDGER.md](../engineering/LANGUAGE_MIGRATION_LEDGER.md), [../engineering/NATIVE_KERNEL_DISPOSITION.md](../engineering/NATIVE_KERNEL_DISPOSITION.md).

## CURRENT language inventory (verified in-repo)

| Language | Where used today | Role |
| --- | --- | --- |
| Python 3 | `meridian/` (~100 modules), FastAPI services, workflows, tests, benchmarks | Primary implementation language for services, engines, ingestion, release |
| TypeScript / JavaScript | `renderer/` (WebGL2 map), `sdks/typescript/` | Browser rendering and client SDK |
| SQL | `db/migrations/` | Schema, PostGIS spatial logic |
| Shell / Compose | `deploy/`, scripts | Local and compose orchestration |
| Rust | `native/rust/meridian-geo` (opt-in CLI/kernels) | Haversine/bearing/destination/midpoint, Dijkstra, edge_route, mrgbin, MVT demo, connectivity, NDVI, normalize, webmerc + aggregate-cells, RDP (GEOS faster), AABB clip/filter, PIP (+boundary class), geohash, Horn terrain, resample, grid-stats (research) |
| Go | `native/go/meridian-hash`, `meridian-acquire` **0.1.10** (opt-in) | Streaming SHA-256; archive publish; HTTPS SSRF-safe fetch; CAS verify/verify_blobs/list/stat/has/purge_tmp/inventory |
| C / C++ | **none in-tree** (GDAL/GEOS/PROJ consumed via PostGIS and OS packages) | Native GIS kernels remain outside the repo |
| Zig / Java / Kotlin / C# / Swift / CUDA | **none** | — |

Observed fact: Meridian remains primarily Python + TypeScript + PostGIS.
Evidence-gated native research now exists under `native/rust/meridian-geo`
and `native/go/` (opt-in flags; production defaults unchanged). See
`docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`.

## Evaluation criteria

Every candidate language is judged against Meridian workloads, not reputation:

1. Execution performance and predictable latency under batch geospatial load.
2. Memory behaviour (ownership, GC pauses, peak RSS on large graphs/rasters).
3. Concurrency model for services and workers.
4. Geospatial ecosystem maturity (bindings to GEOS/GDAL/PROJ, pure libraries).
5. Interop with Postgres/PostGIS and object storage.
6. FFI / WASM / service-contract cost.
7. Build complexity, cross-platform CI, long-term maintainability.
8. Safety properties for memory and data provenance code paths.

## Candidate summary

| Language | Strength for Meridian | Weakness | Proposed role |
| --- | --- | --- | --- |
| **Python** | Existing codebase, PostGIS drivers, FastAPI, scientific GIS (shapely/rasterio where used), agent productivity | GIL for CPU-bound geometry/tile/graph work; high RSS on large in-memory graphs | Retain for orchestration, APIs, workflows, policy, most I/O |
| **TypeScript** | Browser WebGL2 path already ships; SDK ergonomics | Not for server compute | Retain for renderer + public SDK |
| **Rust** | Memory safety without GC; strong crates via [GeoRust](https://georust.org/) (`geo`, `geos`, `gdal`, `proj`); SIMD/parallel (`rayon`); good WASM story | Build/toolchain cost; team ramp; must prove parity vs Python/PostGIS | **Primary candidate** for spatial kernels, tile encode, graph preprocess, coverage aggregation |
| **Go** | Goroutines, simple deployable binaries, mature net/http and gRPC ecosystems; ops-friendly workers | Weaker pure-geo ecosystem than C++/Rust/PostGIS; GC under large heap graphs | **Primary candidate** for acquisition workers, job runners, gateway-adjacent infra, rate-limit/sidecar services |
| **C++** | GDAL/GEOS/PROJ native home; fine-grained allocators; SIMD | Memory unsafety risk; heavier review/sanitizer burden | Use only where measured need exceeds Rust bindings to the same libraries |
| **C** | Minimal ABI for FFI | No safety net | ABI surfaces only |
| **Zig** | Explicit allocators, good C interop | Immature GIS ecosystem | Watch; no migration now |
| **Java / Kotlin** | Strong server ecosystems; JTS | Heavier runtime; duplicates PostGIS/Python stack without clear gain | Not proposed |
| **C#** | Solid tooling | Weak fit to current Linux/PostGIS ops story here | Not proposed |
| **Swift** | Apple platforms | Not the deployment target | Not proposed |
| **WebAssembly (Rust/C++)** | Offload CPU-bound browser work from JS | Bridging cost; MapLibre/custom GL still own GPU | Evaluate for geometry simplify / clip in workers after baselines |
| **CUDA / OpenCL** | Raster/terrain throughput | Hardware variance; ops complexity | Research-only until a measured raster bottleneck exists |

Evidence notes (not Meridian benchmarks):

- GeoRust documents first-class bindings to GDAL, GEOS, and PROJ rather than reimplementing those kernels ([georust.org](https://georust.org/)).
- Go geospatial work typically wraps GEOS/GDAL or uses lighter geometry crates (e.g. orb); tile/API servers in Go are common, heavy topology less so.
- PostGIS already concentrates authoritative spatial SQL; replacing it is out of scope.
- Community learning kernels ([geo-algos, DEV 2026-11-19](https://dev.to/abdeldjalilchougui/geo-algos-classic-geospatial-algorithms-from-scratch-in-rust-1lm9)) report ~0.23 µs haversine / ~2 µs Vincenty per call on a busy laptop — supports retaining thin sphere kernels for Meridian ranking/buffers rather than pulling geographiclib for those paths; ellipsoid accuracy remains a separate migration if profiles demand it.

## Decision rules (proposed)

1. **Do not migrate** a component without a baseline benchmark and a parity fixture.
2. Prefer **Rust** for CPU-bound, allocation-sensitive, pure-compute modules that today are Python loops over geometries, tiles, or graphs.
3. Prefer **Go** for long-running network workers and horizontally scaled acquisition/job processes that today are Python processes blocked on I/O and process management.
4. Prefer **keeping Python** for FastAPI façades, workflow orchestration, licence policy, and DB-centric logic until a service contract justifies a split.
5. Prefer **keeping TypeScript** for the renderer unless a measured frame-time or memory cliff appears that WASM demonstrably fixes.
6. Introduce **C++** only after a Rust + existing-library approach fails a written performance or interop bar.
7. Every migration records status in `docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`.

## Near-term migration priorities (proposed)

| Priority | Component | From | To (proposed) | Why |
| --- | --- | --- | --- | --- |
| P1 | Offline graph package load + shortest-path hot loop | Python | Rust mrgbin + keep-alive (opt-in bridge landed) | DE warm ~4.5x route; Δ 0 m; serve wire still PROPOSED |
| P1 | MVT clip/simplify/encode partition workers | Python | Rust (y-down convention) | Dual-run structural parity; cross-lang bytes differ; Python spool key-order fixed in build 1.3 |
| P2 | Coverage cell aggregation | Python/SQL hybrid | SQL-only first | Postgres-bound; measure before leaving SQL |
| P2 | Dataset acquisition / archive workers | Python | Go (opt-in engine + DNS pin) | Policy remains Python; `MERIDIAN_ACQUIRE_USE_GO` |
| P3 | Gateway rate-limit counter path | Python+Postgres | Postgres reserve batches (landed, default off) | `MERIDIAN_RATELIMIT_RESERVE`; ADR-0015 shared counter |
| P3 | Browser geometry prep | TS | Rust WASM (optional) | Only after profiling |

## Explicit non-goals

- Big-bang rewrite of `meridian/` into another language.
- Replacing PostGIS with an in-process spatial DB.
- Adding Electron solely to introduce a desktop shell.
- Choosing a root software licence in this document.

## How this becomes CURRENT

Binding policy for experimental natives (image exclusion, promote/sunset, SSRF SoT) is ADR-0019; per-component rows live in `NATIVE_KERNEL_DISPOSITION.md`.
A language binding moves from PROPOSED → APPROVED via ADR.  
An implementation moves from APPROVED → CURRENT only after parity tests and benchmarks are recorded in `docs/engineering/VERIFICATION_LEDGER.md` and the ledger row is updated.

