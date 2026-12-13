# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `3c93e006d38bdb59a13395f781ff40a5153a1361` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Campaign:** `71b6976` → **41 commits**. `git log --oneline 71b6976..HEAD`.

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not re-implement landed campaign work.
- Do not claim MVT byte parity (`bytes_equal: false` on 5-feature demo; layer names match).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ.
- Do not move licence/policy into Go acquire.

## Active next

1. Opt-in acquire workflow → `go_worker`.
2. DE package → edge_route real-edge parity.
3. Investigate why both encoders yield 4 decoded features for 5 requested.
4. Leave spool/LICENSE blocked.
5. Continue after compaction from this file — skip full re-audit.
