# Accessibility-aware routing — research note

**Status:** research helpers only (`meridian.routing.accessibility`).  
**Not** a claim of ADA / sidewalk / curb completeness.

## Principle

Accessibility attributes (surface, incline, curb cuts, legal access) must
come from admitted sources with licence and provenance. Unknown remains
unknown — do not invent “accessible” defaults for missing fields.

## Landed

- `apply_edge_multipliers` — apply explicit per-edge factors to base costs.
- `summarize_accessibility_coverage` — fraction of edges with factors.

## Next measured steps

1. Inventory lawful accessibility-related attributes in TIGER/HPMS/other
   admitted sources (without OSM product merge).
2. Differential tests: base shortest vs multiplied costs on synthetic
   graphs.
3. Only then consider profile flags on the public routing API.
