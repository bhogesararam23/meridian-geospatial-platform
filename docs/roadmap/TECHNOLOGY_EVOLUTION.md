# Technology evolution roadmap

**Status:** PROPOSED programme. Links only — detailed language evidence lives in [../architecture/LANGUAGE_STRATEGY.md](../architecture/LANGUAGE_STRATEGY.md); per-component migration rows in [../engineering/LANGUAGE_MIGRATION_LEDGER.md](../engineering/LANGUAGE_MIGRATION_LEDGER.md).

## Principles

1. Evolve by measured bottleneck, not fashion.
2. Keep PostGIS as the operational spatial database until an ADR says otherwise.
3. Prefer content-addressed artifacts over larger JSONB.
4. One language boundary at a time, with parity tests.
5. Do not invent a root `LICENSE` here.

## Waves

### Wave 0 — Catalogue and artifacts (LANDED / ongoing)

- Publish routing generations as store objects (`stats.package` key) — **landed**.
- Spool tileset inactive; BUILD **1.3** candidate `spool13`/`spool13r` built
  (identical sha); vs active still decoded-only match — **owner decision**
  before activation (`SPOOL_BYTE_IDENTITY.md`).
- Document CURRENT vs TARGET explicitly — ongoing.

### Wave 1 — Evidence lab (IN PROGRESS)

- Benchmark harness + Delaware fixtures + VERIFICATION_LEDGER rows — **active**.
- MVT dual-run, NDVI, connectivity, normalize, ring-area parity tests in CI.

### Wave 2 — First Rust kernel (LANDED research / opt-in)

- `native/rust/meridian-geo`: haversine, Dijkstra, edge_route, mrgbin server,
  MVT encode demo/layers, connectivity, NDVI, normalize, ring-area.
- Production defaults remain Python; env-gated bridges only.

### Wave 3 — Go workers (LANDED opt-in)

- `meridian-hash` + `meridian-acquire` (local/HTTPS, SSRF pin, CGNAT, HTML refuse,
  max_bytes defaults). Policy stays Python; `MERIDIAN_ACQUIRE_USE_GO`.

### Wave 4 — Gateway rate-limit backend (LANDED flag / default off)

- `MERIDIAN_RATELIMIT_RESERVE` batches + deny-refund align with ADR-0015.
- Redis still deferred.

### Wave 5 — Frontend / WASM (optional)

- Profile renderer; only then trial Rust WASM for CPU prep.

### Wave 6 — Desktop (optional)

- Evaluate Tauri vs no-desktop; Electron is not the default.

## Tracking

Update `LANGUAGE_MIGRATION_LEDGER.md` when a wave item starts, lands, or is rejected.
Update `ENGINEERING_STATE.md` with the next concrete actions after each session.
