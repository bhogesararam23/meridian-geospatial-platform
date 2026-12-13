# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `0e0e56cab8d8c359cf4f080ee9509e4b868be117` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Campaign:** `71b6976` → ~39 commits. Details: `git log --oneline 71b6976..HEAD`, `docs/engineering/EXECUTION_JOURNAL.md`.

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not re-implement landed campaign work.
- Do not claim MVT byte parity (see `MVT_DETERMINISTIC_PARITY.md`).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ.
- Do not move licence/policy into Go acquire.

## Active next

1. Wire opt-in acquire workflow to `go_worker`.
2. DE package → edge_route parity (real edges).
3. MVT golden fixture decode compare.
4. Leave spool/LICENSE blocked.
5. Continue from measured bottlenecks after compaction via this file.
