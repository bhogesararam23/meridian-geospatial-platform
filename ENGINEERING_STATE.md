# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `610f24a2e04767fab9ab32fb5d60f487eba3949e` on `origin/main` when written. Prefer `git rev-parse HEAD`.

## Do not repeat

- Do not add a root `LICENSE` / activate spool / truncate pilot / delete volumes.
- Do not re-implement ~33 commits since `71b6976`.
- Do not claim MVT byte parity or full DE edge_route parity.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ (max 19.8 m on 6 DE OD pairs).

## Active

| Id | State | Next |
| --- | --- | --- |
| Rust `edge_route` | oneway + fastest + turn penalty + CLI | DE package parity |
| Package serve | opt-in | leave default PostGIS |
| Go acquire | local-file | HTTP + policy |
| Spool / LICENSE | blocked | Leave |

## Next 15

1. DE package → edge_route parity harness.
2. MVT deterministic parity design.
3. Go acquire HTTP.
4. Do not activate spool.
5. OSM evaluation-only.
6. No root LICENSE.
7. Sync ARCHITECTURE SHA to HEAD.
8. No release tag.
9. Re-read after compaction.
10. Prefer measured bottlenecks.
11. C++ only after Rust fails written bar.
12. LANGUAGE_STRATEGY stays PROPOSED.
13. Wire edge_route into services only after DE parity.
14. Profile search for haversine FFI need.
15. Continue.
