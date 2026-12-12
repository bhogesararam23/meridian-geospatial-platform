# Technology evolution roadmap

**Status:** PROPOSED programme. Links only — detailed language evidence lives in [../architecture/LANGUAGE_STRATEGY.md](../architecture/LANGUAGE_STRATEGY.md); per-component migration rows in [../engineering/LANGUAGE_MIGRATION_LEDGER.md](../engineering/LANGUAGE_MIGRATION_LEDGER.md).

## Principles

1. Evolve by measured bottleneck, not fashion.
2. Keep PostGIS as the operational spatial database until an ADR says otherwise.
3. Prefer content-addressed artifacts over larger JSONB.
4. One language boundary at a time, with parity tests.
5. Do not invent a root `LICENSE` here.

## Waves

### Wave 0 — Catalogue and artifacts (NOW)

- Publish routing generations as store objects (`stats.package` key).
- Keep spool tileset inactive until protobuf identity policy is decided.
- Document CURRENT vs TARGET explicitly.

### Wave 1 — Evidence lab

- Benchmark harness shared across Python and future Rust/Go binaries.
- Fixtures: synthetic grid graph, Delaware package, pilot tile partition sample.
- Record p50/p95/p99, RSS, throughput in `benchmarks/` + VERIFICATION_LEDGER.

### Wave 2 — First Rust kernel (proposed)

- Candidate: package load → CSR build → shortest path, or MVT encode microbench.
- Deliverable: crate under `native/rust/` (name TBD), FFI or subprocess contract, parity tests.

### Wave 3 — Go workers (proposed)

- Candidate: acquisition worker or workflow runner sidecar.
- Deliverable: single binary, same archive checksum contract as Python acquire.

### Wave 4 — Gateway rate-limit backend

- Preserve ADR-0015 shared-counter intent.
- Compare Postgres upsert vs Redis/Go token bucket under multi-worker load.

### Wave 5 — Frontend / WASM (optional)

- Profile renderer; only then trial Rust WASM for CPU prep.

### Wave 6 — Desktop (optional)

- Evaluate Tauri vs no-desktop; Electron is not the default.

## Tracking

Update `LANGUAGE_MIGRATION_LEDGER.md` when a wave item starts, lands, or is rejected.
Update `ENGINEERING_STATE.md` with the next concrete actions after each session.
