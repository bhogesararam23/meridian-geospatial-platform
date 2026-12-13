# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `36589ca5428c4297b319455463c6902442ec4bd8` on `origin/main` when written. Prefer `git rev-parse HEAD`.

## Do not repeat

- Do not add a root `LICENSE` / activate spool / truncate pilot / delete volumes.
- Do not re-implement ~35 commits since `71b6976` (see `git log 71b6976..HEAD`).
- Do not claim MVT byte parity or full DE edge_route parity.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ (max 19.8 m on 6 DE OD pairs).
- Do not move licence/policy decisions into the Go acquire worker.

## Active

| Id | State | Next |
| --- | --- | --- |
| Rust `edge_route` | oneway + fastest + turns + CLI | DE package parity harness |
| Go acquire | local-file + HTTPS | Python policy ticket integration |
| Package serve | opt-in | leave default PostGIS |
| Spool / LICENSE | blocked | Leave |

## Next 15

1. DE package → edge_route parity harness.
2. Python workflow stage that emits acquire tickets to Go worker.
3. MVT deterministic parity design.
4. Do not activate spool.
5. OSM evaluation-only.
6. No root LICENSE.
7. Sync ARCHITECTURE SHA.
8. No release tag.
9. Re-read after compaction — skip full repo re-audit.
10. Prefer measured bottlenecks.
11. C++ only after Rust fails written bar.
12. LANGUAGE_STRATEGY stays PROPOSED.
13. Wire edge_route into services only after DE parity.
14. Profile search for haversine FFI need.
15. Continue.
