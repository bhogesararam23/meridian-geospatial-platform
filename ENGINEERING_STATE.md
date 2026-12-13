# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `41e58e62911c18fb24a1a66eb13ef7b05755cdfc` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Working tree:** clean after the commit that pins this line.

## Do not repeat

- Do not add a root `LICENSE`.
- Do not activate `rel-m5-pilot-01-spool-webmerc`.
- Do not run `truncate_canonical` against pilot `meridian` on 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities as the local pilot (51,246).
- Do not re-implement: package publish, Rust haversine/Dijkstra/MVT bench, Go hash/acquire, RL reserve, serve path.
- Do not store routing graphs in JSONB.
- Do not claim MVT byte parity (throughput only).
- Do not treat CLI+JSON timings as in-process speed.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without snap-parity review (planar vs PostGIS).

## Active workstreams

| Id | State | Next |
| --- | --- | --- |
| Delaware package + serve path | on `main` | Snap parity study; default stays PostGIS |
| Rate-limit reserve | default 1; multi-worker OK at 8 | Ops decision |
| Rust kernels | measured wins | Edge-fraction A*; MVT deterministic parity |
| Go acquire | local-file parity | HTTP fetch + policy ticket from Python |
| Spool / LICENSE | blocked | Leave |

## Session commits since `71b6976`

~20 commits on `main` covering architecture docs, Delaware package, Rust/Go natives, RL reserve, MVT benches, serve path. Details in `docs/engineering/EXECUTION_JOURNAL.md` and `git log 71b6976..HEAD`.

## Next 15

1. Snap parity: package vs PostGIS on fixed DE fixtures.
2. Rust edge-fraction A* vs `RoutingGraph.route`.
3. MVT deterministic parity plan (command stream).
4. Go acquire HTTP + Python policy ticket.
5. Wire search ranking to Rust haversine only if profiled hot.
6. Do not activate spool.
7. OSM evaluation-only stays fail-closed.
8. No root LICENSE.
9. Update `docs/current/ARCHITECTURE.md` verified SHA.
10. No release tag.
11. Re-read after compaction.
12. Prefer measured bottlenecks.
13. C++ only if Rust+bindings fail a written bar.
14. Keep LANGUAGE_STRATEGY PROPOSED until ADR.
15. Continue.
