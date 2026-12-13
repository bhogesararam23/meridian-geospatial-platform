# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `64e0ac80137755432392cb68e7a8f7d85b8eff91` on `origin/main` when written. Prefer `git rev-parse HEAD`.

## Do not repeat

- Do not add a root `LICENSE` / activate spool tileset / truncate pilot DB / delete volumes.
- Do not re-implement the ~30 commits since `71b6976`.
- Do not claim MVT byte parity or full DE edge_route parity.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ (max 19.8 m on 6 DE OD pairs).

## Active

| Id | State | Next |
| --- | --- | --- |
| Rust `edge_route` | oneway + fastest costs + CLI | DE package parity; turns |
| Package serve | opt-in | default PostGIS |
| Go acquire | local-file | HTTP + policy |
| Spool / LICENSE | blocked | Leave |

## Next 15

1. DE package parity for edge_route vs Python offline.
2. Turn penalties in edge_route.
3. MVT deterministic parity design.
4. Go acquire HTTP.
5. Do not activate spool.
6. OSM evaluation-only.
7. No root LICENSE.
8. Sync ARCHITECTURE SHA.
9. No release tag.
10. Re-read after compaction.
11. Prefer measured bottlenecks.
12. C++ only after Rust fails written bar.
13. LANGUAGE_STRATEGY stays PROPOSED.
14. Wire edge_route into services only after DE parity.
15. Continue.
