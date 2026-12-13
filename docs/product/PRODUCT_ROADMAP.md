# Meridian product roadmap

The map is the product. A person should be able to open Meridian, look around, find a place, read what is known about it, and ask for directions without learning the platform's internals.

This is the state after GEO-0012's first product slice, extended by **Campaign 04 / GEO-0014**. It is not a claim that worldwide coverage exists.

**Authoritative product specs (v1.0.0, 2026-12-14):**

- [Capability matrix](CAPABILITY_MATRIX.md)
- [MVP region (Delaware)](MVP_REGION.md)
- [User journey](USER_JOURNEY.md)
- [Limitations](PRODUCT_LIMITATIONS.md)
- [Release acceptance](RELEASE_ACCEPTANCE.md)

## Priorities

**P0 — Use the map.** Search, a place card, directions, and an honest coverage summary are in the browser shell. They stay usable when no tileset is published. Verified against a mock gateway (`node e2e/mock_journey.mjs`), not against the live pilot.

**P1 — Coverage that matches the interface.** The summary is filled from `/v1/data/coverage`. A measured cell explorer and a pilot tile rebuild on ADR-0016 were not run: no PostGIS and no Docker in that session. GEO-0011 remains in progress.

**P2 — Convenience.** Recent searches, saved places, and saved routes live in the browser (`meridian.session`, version 1). A saved route is calculated again when opened. Share links carry centre, zoom, endpoints, profile, and objective, and never an API key. There is no account system.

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
