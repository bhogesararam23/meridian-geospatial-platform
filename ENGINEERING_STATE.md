# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign past `71b6976`).

**Campaign:** `71b6976` → see `git log --oneline 71b6976..HEAD`.

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not re-implement landed campaign work.
- Do not claim MVT **byte** parity (`bytes_equal: false`; structural y-flip parity **true**).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` or `MERIDIAN_ACQUIRE_USE_GO` in production without review.
- Do not move licence/policy into Go acquire.

## Recently verified

- MVT: 5 features both sides; rings match after `y'=extent-y`; earlier “4” was FeatureCollection key count.
- Go acquire opt-in through `engine.acquire` + `acknowledge_external_blob` ledger.
- Rust edge_route: turn penalty on goal-edge completion; DE package 40 same-edge + 25 local two-edge pass.

## Active next

1. Full-graph DE OD corridor via Rust (export dense edges; turn restrictions).
2. Go DNS-pinning / TOCTOU parity with Python downloader.
3. Decide MVT production coordinate convention (y-up vs y-down) before tile-worker migration.
4. Leave spool/LICENSE blocked.
5. Continue after compaction from this file — skip full re-audit.
