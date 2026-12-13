# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `f49d4689dbbd3cf7b1a935e050017e9ee78c0c89` on `origin/main` when written. Prefer `git rev-parse HEAD`.

## Do not repeat

- Do not add a root `LICENSE`.
- Do not activate `rel-m5-pilot-01-spool-webmerc`.
- Do not truncate pilot `meridian` on 55432.
- Do not delete Docker volumes.
- Do not re-implement work already on `main` since `71b6976` (~25 commits).
- Do not claim MVT byte parity or full edge-fraction A* parity yet.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing route Δ (max 19.8 m on 6 DE pairs).

## Active

| Id | State | Next |
| --- | --- | --- |
| Rust `edge_route` | first slice + unit tests | oneway, speed costs, Python parity CLI |
| Package serve path | opt-in | broader parity matrix done (6 OD) |
| Go acquire | local-file | HTTP + policy |
| Spool / LICENSE | blocked | Leave |

## Next 15

1. Extend `edge_route` with oneway + CLI + Python parity.
2. Speed/cost objective matching Python `fastest`.
3. MVT deterministic parity design.
4. Go acquire HTTP.
5. Do not activate spool.
6. OSM evaluation-only.
7. No root LICENSE.
8. Update ARCHITECTURE SHA to HEAD.
9. No release tag.
10. Re-read after compaction.
11. Prefer measured bottlenecks.
12. C++ only after Rust fails a written bar.
13. LANGUAGE_STRATEGY stays PROPOSED.
14. Wire edge_route into offline only after DE parity.
15. Continue.
