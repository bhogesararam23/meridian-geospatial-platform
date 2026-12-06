# GEO-0012 — First usable map

Turn the existing renderer into a map a person can search, read, and ask for directions on. Do not replace the WebGL renderer or add a hosted map service.

**Status:** in progress. The browser shell for search, place details, directions, and honest coverage is implemented. Geographic promotion, the pilot tile rebuild, and a live browser journey against the gateway are not.

## Acceptance still open

- Browser end-to-end against a running gateway (NOT RUN: no PostGIS, no Docker in the session that landed the shell).
- Pilot tiles rebuilt on ADR-0016.
- Any new published coverage. None was promoted here.
