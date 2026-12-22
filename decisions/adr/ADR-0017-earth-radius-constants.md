# ADR-0017 — Unify or formally dual-track Earth radius constants

- **Status:** proposed
- **Scope:** advisory only — do not change production constants until accepted
- **Date:** 2026-12-13
- **Decision owner:** pending (owner / integration review)
- **Related:** search ranking; routing network lengths; `meridian-geo` sphere kernels

## Context

Meridian currently embeds two mean-sphere radii:

| Constant | Value (m) | Used by |
| --- | --- | --- |
| Search / `meridian-geo` default | `6_371_000.0` | `meridian.search.rank._haversine_m`, Rust `EARTH_RADIUS_M`, destination/midpoint/cross-track |
| Routing network | `6_371_008.8` | `meridian.routing.network.EARTH_R_M`, Rust `EARTH_RADIUS_ROUTING_M` / `polyline-length --routing` |

Measured difference on a 1° equator arc: ≈ **0.15 m**. Absolute ranking cost is small; relative path lengths in routing use the network constant throughout a generation, so internal consistency matters more than cross-subsystem agreement today.

Rust `polyline-length` exposes both via a `--routing` flag so parity tests do not silently mix radii.

## Options

### A — Keep dual constants; document forever

Lowest risk. Requires every new sphere helper to declare which R it uses.

### B — Unify on `6_371_000` (search)

Simpler kernel surface. Changes every stored `length_m` if graphs are rebuilt; existing published packages would differ from freshly computed lengths by ~ppm.

### C — Unify on `6_371_008.8` (IUGG / network)

Aligns with common WGS84 mean-radius tables. Search ranking distances shift by the same ~ppm; absolute ranking scores barely move.

### D — Switch hot paths to ellipsoidal (Vincenty / geographiclib)

Higher accuracy; material cost (~2 µs vs ~0.23 µs haversine per community from-scratch benches). Not justified until profiles show ellipsoid error affecting product decisions.

## Proposed decision (not accepted)

**Prefer option A short-term** with mandatory documentation on every sphere API, plus an explicit migration plan before any unify (B or C). Reject D until a profiled need exists.

Acceptance criteria for a later unify ADR amendment:

1. Inventory all call sites and persisted length fields.
2. Regeneration plan for routing graph packages / edge `length_m`.
3. Parity fixtures for search ranking and DE corridor routes.
4. Owner approval to change stored numeric contracts.

## Consequences if accepted as-is (A)

- Developers must not mix radii in a single formula without conversion.
- CLI and FFI surfaces should name the radius (as `polyline-length` already does).
- Cross-language parity tests must pin R explicitly.

## Evidence

- `tests/test_polyline_length_parity.py` (`test_radii_differ_materially_on_degree_arc`)
- `docs/engineering/DECISION_LOG.md` (2026-12-13 dual radii entry)
- `benchmarks/haversine_vs_vincenty.py` + `benchmarks/results/haversine_vs_vincenty_2026-12-13.json`
  (self-contained WGS84 Vincenty vs mean-sphere haversine): relative error ~0.1–0.4%
  on regional pairs; ~15 km abs on a transatlantic case. Supports rejecting option D
  for ranking until a profiled product need exists.
