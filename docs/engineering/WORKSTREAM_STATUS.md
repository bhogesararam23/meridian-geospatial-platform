# Workstream status

**Updated:** 2026-12-13.

| Workstream | Status | Evidence |
| --- | --- | --- |
| Software licence | Blocked on copyright holders | `docs/licensing/SOFTWARE.md` |
| Dataset licence inventory | Current cards tabulated | `docs/licensing/DATASETS.md` |
| OSM isolation at registry CI | Fail closed when `evaluation_only` is missing | `scripts/registry_check.py` |
| Current architecture record | Written | `docs/current/` |
| Contributor setup without the pilot | Written and unit-tested | `docs/public/GETTING_STARTED.md` |
| Search benchmark | Measured twice | `benchmarks/results/load_m9_geo0013.json`, `benchmarks/results/load_m9_geo0013_after.json` |
| Spool tileset | Built, not activated | `benchmarks/results/tile_spool_candidate.json` |
| Routing artifact | Published for active Delaware generation | `stats.package.key` → object store; edges still also in Postgres |
| Language strategy / target architecture | PROPOSED docs on `main` | `docs/architecture/LANGUAGE_STRATEGY.md`, `TARGET_ARCHITECTURE.md` |
| Rust `meridian-geo` | Haversine + Dijkstra parity + CI | Edge-fraction A* next |
| Go `meridian-hash` | SHA-256 parity + CI | Acquire worker not started |
| Rate-limit reserve | Implemented, default off | Single-process ~9× at reserve=8; need multi-worker |
| PITR, TLS, second road source | Not started | No drill and no new admitted source |

| Rust edge_route + mrgbin | Local + DE corridor shortest parity (delta 0) | edge_route_parity_de*.json, MRGBIN_FORMAT.md |
| Go acquire opt-in | Engine bridge + SSRF host reject | test_acquire_go_engine, archive_test.go |
| MVT research | Structural y-flip parity; bytes still differ | mvt_golden_compare |

