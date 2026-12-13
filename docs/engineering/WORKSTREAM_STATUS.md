# Workstream status

**Updated:** 2026-12-13. Prefer `git rev-parse HEAD` (~310 commits past `71b6976`).

| Workstream | Status | Evidence |
| --- | --- | --- |
| Software licence | Blocked on copyright holders | `docs/licensing/SOFTWARE.md` |
| Dataset licence inventory | Current cards tabulated; native registry URLs | `docs/licensing/` |
| OSM isolation at registry CI | Fail closed when `evaluation_only` missing | `scripts/registry_check.py` |
| Current architecture record | Written | `docs/current/` |
| Contributor setup without the pilot | Written and unit-tested | `docs/public/GETTING_STARTED.md` |
| Search benchmark | Measured; haversine FFI deferred | `rank_haversine_share_*.json` |
| Search antimeridian + radius_bbox | Landed (`bboxutil` + retrieve/rank OR) | `tests.test_bboxutil` |
| Spool tileset | spool13 **built** (1.3); not activated | `SPOOL_BYTE_IDENTITY.md`; host :8787 health |
| Coverage incremental | `append_points` + refresh opt-in stage; Rust aggregate/coarsen/tile-bounds research | `test_freshness_snapshots`; aggregate_cells bench |
| Routing artifact | DE package + mrgbin + connectivity QC | `de_graph_connectivity_*.json` |
| Language strategy / target architecture | PROPOSED; priorities refreshed | `LANGUAGE_STRATEGY.md` |
| Rust `meridian-geo` | Sphere + PIP boundary + rhumb + sphere-area + densify + webmerc + coords-aabb; **82** lib tests | RDP retain Shapely; XYZ retain; research-only |
| Go acquire / hash | Opt-in + Range/`head_url`/verify/stat/list/inventory **v0.1.7** | `native-go-quality`; `test_archive_inventory` |
| Archive CAS ops | Python list/inventory/stat + CLI | `test_archive_*` |
| Earth radii | Dual R documented; ADR-0017 **proposed** | `ADR-0017-earth-radius-constants.md` |
| Offline snap | Planar retained; sphere XT + polar stress | polar75 Δ≈253 m; `snap_planar_vs_sphere_*.json` |
| Gateway | Lifespan; native version; reservation_snapshot + /metrics gauges | `test_ratelimit_reservation_snapshot` |
| Rate-limit reserve | Implemented; deny refunds aligned; gauges for trials | Multi-worker allowed==limit |
| MVT research | Dual-run partition harness green | `MVT_DETERMINISTIC_PARITY.md` |
| Rust offline router wire | PROPOSED; bridge exists | `RUST_OFFLINE_ROUTER_WIRE.md` |
| PITR, TLS, second road source | Not started | — |
