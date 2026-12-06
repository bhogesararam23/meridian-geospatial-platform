# Meridian product roadmap

The map is the product. A person should be able to open Meridian, look around, find a place, read what is known about it, and ask for directions without learning the platform's internals.

This is the state after GEO-0012's first product slice. It is not a claim that worldwide coverage exists.

## Priorities

**P0 — Use the map.** Search, a readable place card, directions, and an honest statement of what data is published. Implemented in the browser shell (`renderer/public/index.html`).

**P1 — Coverage that matches the interface.** Promote already admitted data through the governed pipeline, rebuild the pilot tiles on the z3 bin path, and re-measure search. GEO-0011 remains in progress. No second road source has been admitted.

**P2 — Convenience.** Recent searches and a copyable map link are stored in the browser. Saved places and saved routes are not implemented.

**P3 — Operations.** TLS guidance, point-in-time recovery, and a clean Docker install were not re-run in this slice. Do not describe the deployment as highly available.

## What a person can do

- Search from the bar. Suggestions appear after two characters when the search service responds. Enter runs a full search. Arrow keys move through suggestions.
- Select a result and move the map.
- Read a place card built only from returned fields. Technical properties sit behind “Technical details”.
- Set a start and end, swap them, and request car, bicycle, or walking estimates. Up to two other routes are shown when the routing service returns them. Durations are labeled as road-class estimates.
- Read a coverage panel filled from `/v1/data/coverage`. Empty families are described as unpublished, not as global coverage.
- On a narrow screen, details sit in a bottom sheet. Search stays on the map.

## What this does not do

- It does not invent descriptions, photos, hours, or ratings.
- It does not imply live traffic or worldwide roads.
- It does not publish new geographic entities. No dataset was promoted in this slice.
- Developer diagnostics remain under “Map diagnostics”, including the render counters the browser tests read.

## Release requirements before calling the product broadly usable

1. A published tileset, search index, and (where directions are offered) a road graph the interface can reach through the gateway.
2. The pilot tile rebuild measured on the ADR-0016 path.
3. Browser journey tests against that running stack.
4. A source archive produced by `python scripts/package_source.py`, kept out of Git.
