# Workstream status

**Updated:** 2026-12-13. Prefer `git rev-parse HEAD` (~129 commits past `71b6976`).

| Workstream | Status | Evidence |
| --- | --- | --- |
| Software licence | Blocked on copyright holders | `docs/licensing/SOFTWARE.md` |
| Dataset licence inventory | Current cards tabulated; native registry URLs | `docs/licensing/` |
| OSM isolation at registry CI | Fail closed when `evaluation_only` missing | `scripts/registry_check.py` |
| Current architecture record | Written | `docs/current/` |
| Contributor setup without the pilot | Written and unit-tested | `docs/public/GETTING_STARTED.md` |
| Search benchmark | Measured; haversine FFI deferred | `rank_haversine_share_*.json` |
| Spool tileset | Built, not activated; byte gap root-caused | `SPOOL_BYTE_IDENTITY.md`; rebuild under 1.3 before activate |
| Routing artifact | DE package + mrgbin + connectivity QC | `de_graph_connectivity_*.json` |
| Language strategy / target architecture | PROPOSED; priorities refreshed | `LANGUAGE_STRATEGY.md` |
| Rust `meridian-geo` | +connectivity, restrictions sidecar, NDVI | Warm DE ~4.5×; NDVI ~6× research |
| Go acquire / hash | Opt-in engine, SSRF, DNS pin, CGNAT | `native-go-quality` |
| Rate-limit reserve | Implemented; deny refunds aligned | Multi-worker allowed==limit |
| MVT research | Dual-run partition harness green | `MVT_DETERMINISTIC_PARITY.md` |
| Rust offline router wire | PROPOSED; bridge exists | `RUST_OFFLINE_ROUTER_WIRE.md` |
| PITR, TLS, second road source | Not started | — |
