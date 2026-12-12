# Native compute (experimental)

**Status:** CURRENT scaffold only. Not used by production services.

| Crate | Language | Purpose |
| --- | --- | --- |
| `meridian-geo` | Rust | Haversine (+ future spatial kernels) with CLI for parity tests |

Build:

```bash
cargo test --manifest-path native/rust/meridian-geo/Cargo.toml
cargo build --release --manifest-path native/rust/meridian-geo/Cargo.toml
```

Parity: `tests/test_meridian_geo_parity.py` compares Rust CLI output to
`meridian.search.rank._haversine_m`.

See `docs/architecture/LANGUAGE_STRATEGY.md` and
`docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`.
