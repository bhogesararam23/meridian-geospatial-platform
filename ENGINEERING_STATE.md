# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `5837b66353852cbb6f874766fa1d8dd5a3aef6d6` before the commits that land with this file; prefer `git rev-parse HEAD`.

**Working tree:** expect clean after the next push of pending work.

## Do not repeat

- Do not add a root `LICENSE`. There is no copyright-holder decision. `docs/licensing/SOFTWARE.md` records the gap.
- Do not activate `rel-m5-pilot-01-spool-webmerc`. Decoded tiles match the active archive. Protobuf bytes do not.
- Do not run tests that call `truncate_canonical` against database `meridian` on port 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities or 13.5 million GeoNames rows as the local pilot. The pilot count last measured was 51,246.
- Do not re-implement the SQL licence gate, disk tile spool, gateway connection release, coverage column-index fix, OSM registry fail-closed check, routing `package.publish`, Rust haversine/Dijkstra kernels, or rate-limit reserve (default 1).
- Do not store routing graph payloads in Postgres JSONB. Use object-store keys in `stats.package`.
- Do not enable `MERIDIAN_RATELIMIT_RESERVE>1` in production without a multi-worker load test recorded in the verification ledger.

## Active workstreams

| Id | State | Next concrete action |
| --- | --- | --- |
| Delaware graph artifact | published | Online prefer-package flag optional |
| `routing_package` workflow stage | landing | Opt-in via `publish_package` input |
| Rust `meridian-geo` | haversine + Dijkstra parity | Edge-fraction A* next |
| Gateway rate-limit reserve | default off | Multi-worker load test |
| Go toolchain | missing | Install with acquisition-worker design |
| Spool tileset | inactive | Leave inactive |
| Root software licence | blocked | Do not choose one |

## Verified facts

- Online vs offline Wilmington→Dover: distance_m 84564.6 vs 84551.0 (Δ 13.6 m); online warm 3.55 s; offline warm route 2.17 s after 25.8 s package load. See `benchmarks/results/routing_online_vs_offline_de_2026-12-13.json`.
- Package key `routing/graph/93074ba3…` (15,495,435 bytes).

## Next 15 actions

1. Commit pending `routing_package` stage + online/offline bench + state.
2. Push and verify `origin/main`.
3. Edge-fraction A* in Rust with parity against `RoutingGraph.route` on the synthetic grid.
4. Multi-worker `MERIDIAN_RATELIMIT_RESERVE=8` load test.
5. Optional online serve-from-package.
6. Install Go only after acquisition-worker design note.
7. Do not activate spool tileset.
8. Keep OSM evaluation-only fail-closed.
9. Wire `meridian-geo` into a service only after A* parity + bench win.
10. Do not invent a root LICENSE.
11. Consider tile-encode Rust baseline after graph A*.
12. Update `docs/current/ARCHITECTURE.md` verified SHA.
13. Do not publish a release tag.
14. Re-read this file after compaction.
15. Scan for the next highest-value bottleneck from benchmarks, not from language fashion.
