# GEO-0012 — First usable map

Turn the existing renderer into a map a person can search, read, and ask for directions on. Do not replace the WebGL renderer or add a hosted map service.

**Status:** in_progress — The shell works without a tileset. Saved places, saved routes, and share links are in the browser. A mock-gateway browser journey passes. A live gateway journey, the ADR-0016 pilot rebuild, and new published coverage are not done.

## Acceptance still open

- Browser end-to-end against a running gateway (NOT RUN: no PostGIS, no Docker in the session that landed the shell).
- Pilot tiles rebuilt on ADR-0016.
- Any new published coverage. None was promoted here.
