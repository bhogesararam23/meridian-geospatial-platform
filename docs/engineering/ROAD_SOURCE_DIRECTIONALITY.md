# Road source directionality — CURRENT vs TARGET

**Status:** CURRENT model implemented; second source **not admitted**.

## CURRENT

| Concern | Behaviour |
| --- | --- |
| Canonical values | `yes` / `reverse` / `no` / `unknown` (`meridian.routing.directionality`) |
| TIGER admission | Always `unknown` (no direction field) |
| Routing expansion | `unknown` and `no` both traverse f+b; confidence differs |
| Disclosure | Exploratory both-ways must be disclosed; not verified two-way |
| Package meta | `directionality` completeness summary on export |
| MRGBIN01 | u8: 1=forward, 2=reverse, 0=no **or** unknown (format cannot distinguish) |
| DE evidence | `directed_arcs == 2×edges`; SCC ≡ undirected |

## TARGET (proposed)

1. Admit a **second lawful** road source with real directional metadata after licence review.
2. Preserve OSM evaluation-only isolation (no mixing into open product).
3. Prefer sources that expose turn restrictions where available.
4. Consider MRGBIN02 **only** if distinguishing `no` vs `unknown` in the binary is required for cold-load QC without package JSON.

## Candidates to evaluate (not admitted)

Research checklist before any admission ADR:

| Source | Licence / redistribute | Direction | Turns | Notes |
| --- | --- | --- | --- | --- |
| US Census TIGER/Line | Public domain (US) | **None** | None | CURRENT pilot |
| FHWA HPMS / NTAD ARNOLD | Stated U.S. Government public domain (verify card) | Facility Type 1/2/3 (one-way / two-way / couplet) — **does not** encode digitization-relative travel direction | Unlikely full turns | Schema audit in `meridian.routing.sources.hpms_schema` (**not admitted**); one-way codes map to `unknown` until orientation field exists |
| OpenStreetMap | ODbL | Yes | Yes | **evaluation_only** — quarantine |
| State DOT extracts | Varies | Often yes | Varies | Per-state cards required |
| Proprietary Navteq/HERE/etc. | Restricted | Yes | Yes | Not for open product without rights |

HPMS/NTAD is **not admitted**. Schema audit finding (2026-12-13): Facility
Type asserts one-way vs two-way but **not** travel direction relative to
geometry digitization, so one-way features remain `oneway=unknown` with
`geometry_direction=unknown` (`tests/test_hpms_schema.py`). Next step
before any adapter: obtain a sample Section/ARNOLD extract, inventory
orientation / LRS direction columns, write a dataset card with licence
evidence, then propose an ADR.

Do **not** invent directionality from geometry. Do **not** silently map `unknown`→`no` in provenance.

## Verification hooks

- `tests/test_directionality.py`
- `tests/test_mrgbin_oneway_encode.py`
- `graph-degrees` / `graph-connectivity --directed` on published mrgbin
- Package `meta.directionality` after export
