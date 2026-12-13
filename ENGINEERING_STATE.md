# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `15bf024f5611b1ab925788ca9eb275242692752e` on `origin/main` when this line was written. Prefer `git rev-parse HEAD` if they differ.

**Working tree:** clean after the commit that updates this file, unless a later section says otherwise.

## Do not repeat

- Do not add a root `LICENSE`. There is no copyright-holder decision. `docs/licensing/SOFTWARE.md` records the gap.
- Do not activate `rel-m5-pilot-01-spool-webmerc`. Decoded tiles match the active archive. Protobuf bytes do not.
- Do not run tests that call `truncate_canonical` against database `meridian` on port 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities or 13.5 million GeoNames rows as the local pilot. The pilot count last measured was 51,246.
- Do not re-implement: SQL licence gate, disk tile spool, gateway connection release, coverage column-index fix, OSM registry fail-closed, routing `package.publish`, Rust haversine/Dijkstra, Go `meridian-hash`, rate-limit reserve (default 1).
- Do not store routing graph payloads in Postgres JSONB. Use object-store keys in `stats.package`.
- Do not enable `MERIDIAN_RATELIMIT_RESERVE>1` in production without a multi-worker load test (single-process reserve=8 ≈9× rps is not enough evidence alone).
- Do not ignore the `native/go/meridian-hash/` **module directory** in `.gitignore` (binaries only).

## Active workstreams

| Id | State | Next concrete action |
| --- | --- | --- |
| Delaware graph artifact | published | Optional online prefer-package |
| `routing_package` stage | on `main` (opt-in) | Use `publish_package: true` on new builds |
| Rust `meridian-geo` | haversine + Dijkstra parity + CI | Edge-fraction A* |
| Go `meridian-hash` | parity + CI | Wire into acquire worker design |
| Rate-limit reserve | default 1; multi-worker OK at 8 | Keep default 1 until ops chooses; evidence in results JSON |
| Spool tileset | inactive | Leave inactive |
| Root software licence | blocked | Do not choose one |

## Session evidence (architecture evolution)

- Package key `routing/graph/93074ba3…` (15.5 MiB); offline DE route Δ 13.6 m vs online.
- Online warm 3.55 s vs offline warm 2.17 s (package load 25.8 s cold).
- Rate-limit reserve=1 → 324 rps; reserve=8 → 2896 rps (n=2000, meridian_test, one process).
- Toolchains installed on host: rustc 1.100.1, go 1.27.4.

## Next 15 actions

1. Multi-worker gateway load test for `MERIDIAN_RATELIMIT_RESERVE=8`.
2. Rust edge-fraction A* parity vs `RoutingGraph.route` on synthetic grid.
3. Benchmark Rust Dijkstra on Delaware CSR export vs Python.
4. Design Go acquire worker using `meridian-hash` (checksum contract only first).
5. Optional online serve-from-package flag.
6. Do not activate spool tileset.
7. Keep OSM evaluation-only fail-closed.
8. Update `docs/current/ARCHITECTURE.md` verified SHA.
9. Do not invent a root LICENSE.
10. Tile-encode Rust baseline only after a Python encode microbench JSON exists.
11. Consider C++ only if Rust+GDAL bindings fail a written bar.
12. Do not publish a release tag.
13. Re-read this file after compaction; do not re-audit the whole repo.
14. Keep LANGUAGE_STRATEGY / TARGET labelled PROPOSED until an ADR.
15. Continue from the highest measured bottleneck, not language fashion.
