# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `c723c79c575a43079bb7fcb388d1130a3dd65685` when written — prefer `git rev-parse HEAD`.

**Campaign:** `71b6976` → **54 commits**.

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (structural y-flip parity is true).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` or `MERIDIAN_ACQUIRE_USE_GO` in production without review.
- Do not move licence/policy into Go acquire.
- Do not commit `.mrgbin` blobs.

## Recently verified

- MVT structural y-flip; Go acquire opt-in + SSRF + **DNS-pinned dial**.
- MRGBIN01 + edge-route-bin + **server**; DE corridor Δ=0; warm ~1.9× vs cold (n=3).
- Python shortest `_turn_penalty` fix.

## Active next

1. Amortization bench with larger N on warm server.
2. Optional Python bridge to edge-route-bin-server for offline package routes.
3. MVT y-convention production decision.
4. Rate-limit reserve production review.
5. Coverage measure-then-Rust.
6. Leave spool/LICENSE blocked.
7. Continue after compaction — skip full re-audit.
