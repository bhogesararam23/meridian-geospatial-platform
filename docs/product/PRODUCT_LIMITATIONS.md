# Product limitations

**Version:** 1.0.0  
**As of:** 2026-12-14 / `74180af`

This document is the honest counterpart to the capability matrix. UI and README must not contradict it.

Tracked GitHub issues for these and related gaps: [docs/known-limitations.md](../known-limitations.md) (parent [#43](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/43)). Linking there does not mean any item is fixed.

## Data and licensing

- OSM-derived material remains **evaluation_only** and isolated (ADR-0008). It is not an open-product road source.
- Delaware roads come from **TIGER** (public domain). TIGER does not carry oneway; Meridian routes both ways under an **exploratory** assumption.
- Search “accuracy” numbers from source-derived goldens are **circular** (#52). They are regression aids, not independent quality proof.
- Rule-based unit admission is **not** independent legal verification (#56).

## Platform

- Single-node Compose deployment; not HA.
- TLS / PITR drills may be NOT RUN until evidence files exist (ops gates refuse lockfile-only “complete”).
- `/metrics` is per-process; scrape internal gateway with admin token; multi-worker needs `worker` label (#59).
- Gateway connection pooling off the event loop (#10) is **not** on `main` yet.

## Product UX

- No accounts; saved state is local to the browser.
- No live traffic, ETAs from traffic, or accessibility guarantees.
- Empty coverage families mean **unpublished**, not “empty planet”.
- Raster / NDVI / terrain are not part of the Delaware MVP journey.

## Engineering process

- Mock browser journeys do not satisfy product acceptance.
- Plan modules that only return `executed: false` are not product features (#61).
- Spool tilesets must not be activated without owner checklist.
