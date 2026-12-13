# Workstream status

**Updated:** 2026-12-13. Prefer `git rev-parse HEAD` (~60 commits past `71b6976`).

| Workstream | Status | Evidence |
| --- | --- | --- |
| Software licence | Blocked on copyright holders | `docs/licensing/SOFTWARE.md` |
| Dataset licence inventory | Current cards tabulated | `docs/licensing/DATASETS.md` |
| OSM isolation at registry CI | Fail closed when `evaluation_only` missing | `scripts/registry_check.py` |
| Current architecture record | Written | `docs/current/` |
| Contributor setup without the pilot | Written and unit-tested | `docs/public/GETTING_STARTED.md` |
| Search benchmark | Measured twice | `benchmarks/results/load_m9_geo0013*.json` |
| Spool tileset | Built, not activated | `tile_spool_candidate.json` |
| Routing artifact | Published DE package + mrgbin export | `stats.package`; `de_active.mrgbin` (gitignored) |
| Language strategy / target architecture | PROPOSED; priorities refreshed | `LANGUAGE_STRATEGY.md` |
| Rust `meridian-geo` | Haversine, Dijkstra, edge_route, mrgbin, server | Warm DE ~4.5×; `native-geo-quality` |
| Go acquire / hash | Opt-in engine, SSRF, DNS pin | `native-go-quality` |
| Rate-limit reserve | Implemented, default off | Multi-worker allowed==limit |
| MVT research | Structural y-flip parity; y-down decided | `MVT_DETERMINISTIC_PARITY.md` |
| Rust offline router wire | PROPOSED; bridge exists | `RUST_OFFLINE_ROUTER_WIRE.md` |
| PITR, TLS, second road source | Not started | — |
