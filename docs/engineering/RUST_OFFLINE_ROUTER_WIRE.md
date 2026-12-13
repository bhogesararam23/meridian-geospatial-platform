# Opt-in Rust offline router wire — design (PROPOSED)

**Status:** PROPOSED. Bridge (`meridian.routing.rust_router.MrgbinRouter`) exists;
not connected to `OfflineRoutingService` / HTTP serve.

## Evidence

| Metric (DE 6 OD, shortest) | Python offline | Warm MrgbinRouter |
| --- | --- | --- |
| Mean route | 0.344 s | 0.076 s (~4.5×) |
| Distance Δ | — | 0 m |

Source: `benchmarks/results/rust_router_vs_offline_de_2026-12-13.json`.

## Proposed flag

`MERIDIAN_RUST_ROUTER=1` + `MERIDIAN_MRGBIN=/path/to/de_active.mrgbin`
(+ `MERIDIAN_GEO_BIN`).

When set, `OfflineRoutingService.route` would:

1. Snap with existing Python `_snap_one` (package index).
2. Call `MrgbinRouter.route` with `pkg_index` + fractions.
3. Rebuild geometry / narrative from Python edge list using returned edge ids
   (or return distance-only until geometry assembly is ported).

## Non-goals (first wire)

- Replacing PostGIS online snap.
- Turn restrictions (DE package has zero today).
- Dropping Python offline path.

## Rollback

Unset env vars; process falls back to `RoutingGraph.route`.
