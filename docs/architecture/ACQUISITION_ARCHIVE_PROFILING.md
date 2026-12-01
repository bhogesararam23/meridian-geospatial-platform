# Acquisition → Archive → Profiler (M1 pipeline)

**Status:** implemented (GEO-0003), prototype. Storage backend is filesystem-local per ADR-0006 (proposed); this document describes actual behaviour, not the frozen decision.

## Pipeline

```
registry card (source-manifests/datasets/*.json)
   │  meridian.acquire.engine.acquire(dataset_id, archive, ...)
   ▼
policy gate ──deny──► PolicyDenied (no network attempted)
   │  meridian.acquire.policy.check_eligibility
   ▼
URL selection ──► first http(s) access.download_urls entry
   │  meridian.acquire.downloader.download
   ▼
url safety ──► scheme/credential/SSRF checks per hop
   │  meridian.acquire.urlsafety.validate_url / validate_redirect
   ▼
streaming fetch ──► size cap, timeout, ≤5 re-validated redirects
   │  sha256 computed while streaming; atomic temp→blob move
   ▼
immutable archive ──► meridian.archive.store.ArchiveStore
   │  content-addressed blobs + hash-chained append-only ledger
   ▼
profiler ──► magic-byte format detection (never trusts extension)
   │  meridian.profiler.profiler.profile_file
   ▼
acquisition manifest (manifests/<id>.json) + ledger entries
```

## Policy gate (fail-closed)

A card is acquirable only if **all** hold (`check_eligibility`):

- `admission_status` ∈ {`accepted`, `accepted_with_restrictions`}
- `evaluation_only` is not true
- `licence_domain` ∈ {`open`, `sharealike`} — `osm`/`restricted`/`unclassified` never fetch
- `licence.verification.status == "verified"`
- `evaluation_status == "verified"`
- `access.availability == "available"`
- `access.auth_required == "none"` (M1: anonymous fetch only)
- a `landing_page` or `download_urls` is declared

Denials raise `PolicyDenied` **before** any network call — verified by test (`opener.calls == []`).

## URL safety

`urlsafety.validate_url` enforces: https only (http opt-in via `allow_http`), no embedded credentials, hostname must resolve exclusively to global unicast addresses — private/loopback/link-local/multicast/reserved/unspecified denied for both IPv4 literals and DNS answers. Every redirect hop is re-validated (`validate_redirect`); >5 redirects aborts.

## Downloader

Streams the body in 1 MiB chunks computing SHA-256 en route. Rejects on: declared `Content-Length` > cap, actual bytes > cap (`DownloadTooLarge`), HTTP errors (`DownloadError`), unsafe URLs (`UrlSafetyError`). Transport (`opener`) and DNS (`resolver`) are injectable — tests never touch the network.

## Archive

`ArchiveStore(root)`:

- `blobs/sha256/<hh>/<rest>` — content-addressed; identical bytes dedup (`deduplicated: true` in ledger).
- Writes are temp-file + `os.replace` — readers never see partial blobs.
- `ledger.jsonl` — append-only, each entry carries `prev_hash` + `entry_hash` (SHA-256 of canonical JSON). Tampering with history breaks the chain.
- `get(sha256)` re-hashes on every read → `IntegrityError` on mismatch.
- `verify()` audits chain integrity, re-hashes every referenced blob, and flags unreferenced blobs on disk.
- `manifests/<acquisition_id>.json` — atomic writes; IDs are path-traversal-checked.

## Profiler

`profile_file(path)` sniffs magic bytes/structure — never the extension. Detects: GeoTIFF/TIFF, shapefile, Parquet, GeoPackage (ZIP+`gpkg_*`), generic ZIP/Office, GZIP, PDF, PNG/JPEG, HDF5, NetCDF, SQLite, OSM PBF, OSM XML, GeoJSON, JSON, XML, CSV/TSV, plain text; `unknown` otherwise. Malformed input returns `unknown` + warnings — the profiler never raises into the pipeline. GeoTIFF is flagged TIFF-family with a warning that tag inspection is not performed (M1 scope).

## CLI

```bash
python -m meridian eligibility [--dataset-id ID]   # policy dry-run over registry
python -m meridian acquire <dataset-id> [--root DIR] [--allow-http] [--opener file]
python -m meridian profile <file>...
python -m meridian archive put <file> [--root DIR]
python -m meridian archive verify [--root DIR]
```

`--opener file` serves `file://` URLs from disk for offline development; the default `urllib` opener performs real fetches.

## Tests & benchmarks

- `tests/test_pipeline.py` — 71 tests: policy matrix, SSRF/redirect/size negatives, archive dedup/tamper/ledger, profiler formats incl. malformed inputs, E2E with injected transport.
- `python -m unittest discover -s tests` — all offline.
- `benchmarks/bench_pipeline.py` → `benchmarks/RESULTS.md` (archive ingest ~270 MiB/s, profiler ~1–5 ms/file at 256 KiB on the dev machine; see file for exact run).

## Known limitations (M1)

- No resume/range requests; a failed download restarts.
- No API-key or token auth (`auth_required != "none"` denied by policy).
- `s3://` and other non-http `download_urls` are skipped by `pick_download_url`.
- Profiler is header-level; no CRS/geometry extraction yet (M2 profiling depth).
- Archive is local filesystem — ADR-0006 production backend undecided.
- Ledger has no external anchoring/signing; tamper-evidence is internal-consistency only.
