# GEO-0011 — Blockers, gaps and alternative paths

## Genuine blockers

- **None hard-blocking yet.** Source-rights research for new dataset
  admissions (§6.1) is time-boxed web verification per candidate —
  unresolved candidates stay quarantined per policy.

## Known gaps (not blockers — scheduled work)

- **§8.4 bounded-memory archive assembly:** `store.put(key, data)`
  requires full `bytes` (content-addressed key embeds sha256).
  `tile_assemble` currently does `buf.getvalue()` → full archive as
  bytes → 2× memory for large archives. Proper fix needs a
  `put_file`/streaming protocol on `ObjectStore` (hash-while-write for
  local; multipart upload for S3). Deferred to M9-E; pilot archives
  (~MBs) unaffected.
- **§8.1 centroid fallback:** `_degraded_point_entry` still converts
  oversized polygons/lines to centroid points. Proper fix (clip +
  zoom-dependent simplify + diagnostic accounting) is M9-E scope;
  must not ship silently — tracked, not waived.
- **§8.3 spatial tile partitioning:** current partitions are
  (matrix, zoom); a zoom partition re-reads all release features.
  Global scale needs spatial subdivision — M9-E.
- **Full GeoNames ingest (§7.2):** ~400MB dump; feasible, scheduled
  as dedicated work package with checkpointed batches.
- **SwiftShader E2E:** software WebGL decode takes 15–45s per run;
  visual-regression suite must use tolerant waits (waitDecodeIdle
  pattern established).

## Environment notes

- Dev PG: `127.0.0.1:55432`, db `meridian` (pilot) / `meridian_test`
  (scratch — tests TRUNCATE; never point tests at `meridian`).
- Deploy PG: `127.0.0.1:55433`, project `meridian-deploy`, empty
  post-clean-install.
- Local services run via `python -m uvicorn meridian.<svc>.server:app`
  with `MERIDIAN_PG_*` env; nohup-detached processes died once —
  prefer foreground/background exec sessions for longevity.
