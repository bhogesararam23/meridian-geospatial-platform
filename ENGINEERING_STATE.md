# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `d5581b3282b6439fc6835492da9fb3b6ddf25a9e` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Working tree:** clean after that commit unless noted.

## Do not repeat

- Do not add a root `LICENSE`.
- Do not activate `rel-m5-pilot-01-spool-webmerc`.
- Do not run `truncate_canonical` against pilot `meridian` on 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities as the local pilot (pilot was 51,246).
- Do not re-implement landed work: licence SQL gate, tile spool, gateway conn release, coverage cell fix, OSM registry fail-closed, routing package publish, Rust haversine/Dijkstra, Go meridian-hash, rate-limit reserve.
- Do not store routing graphs in JSONB; use `stats.package.key`.
- Do not ignore `native/go/meridian-hash/` module directory (binaries only).
- Do not treat CLI-with-JSON timings as in-process kernel speed.

## Active workstreams

| Id | State | Next |
| --- | --- | --- |
| Delaware package | published | Optional online prefer-package |
| Rate-limit reserve | default 1; multi-worker OK at 8 | Ops may enable 8 after review |
| Rust kernels | haversine ~40×, Dijkstra ~23× vs Python | Edge-fraction A* + FFI/service wire |
| Go hash | parity | Acquire worker design |
| Spool tileset | inactive | Leave inactive |
| Root LICENSE | blocked | Owners only |

## Measured

- Haversine 500k: Rust 38.3M rps vs Python 0.94M rps.
- Dijkstra 40k-node grid: Rust 4.5 ms vs Python 106 ms; cost 398 both.
- RL reserve=8 × 4 workers: allowed == limit 100.
- DE package online vs offline Δ 13.6 m.

## Next 15

1. Edge-fraction A* Rust parity vs `RoutingGraph.route`.
2. FFI or subprocess contract for search proximity / routing preprocess.
3. Go acquire worker design note + thin binary.
4. Online serve-from-package flag.
5. Tile-encode Python baseline JSON before Rust tile work.
6. Do not activate spool.
7. Keep OSM evaluation-only.
8. No root LICENSE.
9. Update current ARCHITECTURE verified SHA.
10. No release tag.
11. Re-read this file after compaction.
12. Prefer measured bottlenecks over language fashion.
13. Consider C++ only if Rust+bindings fail a written bar.
14. Keep LANGUAGE_STRATEGY labelled PROPOSED until ADR.
15. Continue.
