# GEO-0011 — M9 Global Expansion, Production Data Plane & Platform Engineering

Turn Meridian from a developer preview into a measurable, regionalized
geospatial platform. Full mandate received 2025-12-04 (supersedes the
earlier self-derived workstream list; see BASELINE_AUDIT.md for the
starting-state classification).

**Branch:** `task/GEO-0011-global-expansion` · **Base:** `main@539518b`
**Status:** in_progress

## Work packages (mandate §21) and status

| Pkg | Focus | Status |
|---|---|---|
| M9-A | Inherited closeout: PMTiles verify, deploy bootstrap, raster concurrency | partial — see below |
| M9-B | Source intelligence / admissions | not started |
| M9-C | Global ingestion (GeoNames full, pilots) | not started |
| M9-D | Spatial coverage model + APIs + explorer | partial — coverage + grid/gaps endpoints done (computed, not persisted); explorer UI open |
| M9-E | Vector scale: spatial partitioning, bounded-memory assembly | partial — per-(matrix,zoom) partitions exist; no spatial subdivision; archive buffer not bounded |
| M9-F | Renderer: labels, geometry correctness, visual regression | partial — E2E 18/18; line labels, centroid fallback, fixtures open |
| M9-G | Search: multilingual eval (300 queries), regional generations | partial — engine works; no golden set |
| M9-H | Routing: regional generations, 2+ adapters, alternatives, eval | partial — Delaware TIGER only; alternatives stub |
| M9-I | Raster: terrain derivatives, EO indices, regional pilots, scale | partial — COG+tiles+hillshade/slope/aspect live; no EO indices/regional pilots |
| M9-J | Freshness: monitors, change detection, APIs | partial — source_checks+CLI+/v1/data/freshness live; scheduled runs + re-ingest trigger pending |
| M9-K | Regional releases + `.mrregion` offline packages | partial — .mrregion build/verify live; no spatial subsetting, no region registry |
| M9-L | Public platform: OpenAPI, SDKs, docs | partial — curated OpenAPI snapshot + drift test done; SDK lacks coverage/freshness/regions |
| M9-M | Scale: DB/storage/worker review | not started |
| M9-N | Ops: security, metrics, backup/restore, deploy hardening | partial — auth/RL/limits done; no metrics/backup drill |
| M9-O | Benchmarks, integration tests, G1/G2/G3 reviews | not started |

## Completed and verified this milestone (pre-mandate)

- PMTiles multi-zoom assembly fix + rebuilt pilot archive (z0–8,
  1235 tiles) — verified via reader, tile server, gateway, E2E.
- Deploy compose isolation (`meridian-deploy`) + clean-install proof.
- Raster render semaphore + 120s gateway timeout; E2E 18/18.
- `/v1/data/coverage` endpoint + tile-build `manifest.bounds`.

## Acceptance (mandate §24–28)

See mandate document. Tracked per-package in WORKLOG.md; final PR
must separate completed / partial / blocked with evidence.

## Packet files

TASK.md (this) · BASELINE_AUDIT.md · WORKLOG.md · REVIEWS.md ·
HANDOFF.md · DECISIONS.md · BLOCKERS.md (latter three created as work
reaches them).
