# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** lands with this checkpoint commit; verify with `git rev-parse HEAD`.

**Working tree:** clean after the checkpoint push unless a later section says otherwise.

## Do not repeat

- Do not add a root `LICENSE`. There is no copyright-holder decision. `docs/licensing/SOFTWARE.md` records the gap.
- Do not activate `rel-m5-pilot-01-spool-webmerc`. Decoded tiles match the active archive. Protobuf bytes do not.
- Do not run tests that call `truncate_canonical` against database `meridian` on port 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities or 13.5 million GeoNames rows as the local pilot. The pilot count last measured was 51,246.
- Do not re-implement the SQL licence gate, disk tile spool, gateway connection release, coverage column-index fix, OSM registry fail-closed check, or routing `package.publish`.
- Do not store routing graph payloads in Postgres JSONB. Use object-store keys in `stats.package`.
- Do not enable `MERIDIAN_RATELIMIT_RESERVE>1` in production without a multi-worker load test recorded in the verification ledger.

## Active workstreams

| Id | State | Next concrete action |
| --- | --- | --- |
| Delaware graph artifact | **done (publish)** | Optional online serve-from-package flag |
| Language / target architecture docs | PROPOSED on `main` | ADR after more benchmarks |
| Rust `meridian-geo` | haversine parity OK | CSR / shortest-path kernel next |
| Gateway rate-limit reserve | implemented, default off | Load-test reserve=8 vs 1; document |
| Go toolchain | still missing | Install when acquisition worker starts |
| Spool tileset | built, inactive | Leave inactive |
| Root software licence | blocked on owners | Do not choose one |

## Verified facts (this session)

- Delaware package published; see `benchmarks/results/routing_package_de_2026-12-13.json`.
- `rustc 1.100.1` / `cargo` installed via rustup; `meridian-geo` release binary builds; Python parity tests OK.
- Rate-limit reserve tests OK on `meridian_test` (default reserve=1 unchanged).

## Next 15 actions

1. Push remaining commits; verify `origin/main`.
2. Add CI job that builds `native/rust/meridian-geo` and runs `tests.test_meridian_geo_parity`.
3. Implement Rust CSR + Dijkstra over `.mrgpkg` with Python parity on the synthetic grid.
4. Benchmark online PostGIS vs offline package Wilmington→Dover; store JSON.
5. Multi-worker gateway load test with `MERIDIAN_RATELIMIT_RESERVE=8`.
6. Optional `RoutingService` package prefer flag.
7. Install Go only with an acquisition-worker design note first.
8. Do not activate spool tileset.
9. Keep OSM evaluation-only fail-closed.
10. Extend `meridian-geo` with bbox clip or simplify only after a tile-encode baseline.
11. Do not invent a root LICENSE.
12. Consider UNLOGGED or partitioned `api_rate_counters` only after reserve load test.
13. Update `docs/current/ARCHITECTURE.md` verified SHA when convenient.
14. Do not publish a release tag.
15. Re-read this file after compaction; do not re-audit the whole repo.
