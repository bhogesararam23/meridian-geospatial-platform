# Acquisition → Archive → Profiler (M1 pipeline)

**Status:** implemented (GEO-0003), prototype. Storage backend is filesystem-local per ADR-0006 (proposed); this document describes actual behaviour, not the frozen decision.

## Pipeline

```
registry card (source-manifests/datasets/*.dataset_id.json)
   │  meridian.acquire.engine.acquire(dataset_id, archive, ...)
   ▼
policy gate ──deny──► PolicyDenied (no network attempted)
   │  meridian.acquire.policy.check_eligibility
   ▼
URL selection ──► first directly-fetchable download_urls entry
   │  (skips api/portal mechanisms, non-http(s) schemes, file:// unless opted in)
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
- `licence_domain` ∈ {`open`, `sharealike`} — `osm`/`restricted`/`unclassified`/`original` never fetch
- `licence.verification.status == "verified"`
- `evaluation_status == "verified"`
- `access.availability == "available"`
- `access.auth_required == "none"` (M1: anonymous fetch only)
- a `landing_page` or `download_urls` is declared
- ≥1 evidence entry with `result: "ok"` supporting `"licence"`
- `accepted_with_restrictions` ⇒ non-empty `licence.restrictions[]`

These mirror `scripts/registry_check.py` fail-closed rules; `tests/test_pipeline.py::RegistryPolicyConsistency` asserts the two agree on the live registry (17 eligible). The engine does **not** re-run full schema validation — run `registry_check.py` first; the policy gate is the second, runtime check.

## URL safety

`urlsafety.validate_url` enforces: https only (http opt-in via `allow_http`; file opt-in via `allow_file` for offline dev), no embedded credentials, hostname must resolve exclusively to global unicast addresses — private/loopback/link-local/site-local (`fec0::/10`)/multicast/reserved/unspecified denied for IPv4 literals, IPv6 literals (incl. IPv4-mapped `::ffff:x.x.x.x`), and DNS answers. Returns the validated IP list.

## Downloader transports

- **Default (real fetch):** DNS is resolved **once** during validation; the TCP/TLS connection is pinned to a validated IP while `Host` header and TLS SNI keep the original hostname — closing the DNS-rebinding TOCTOU window. No proxies, no urllib redirect handler: every 3xx hop is re-validated by `validate_redirect` (≤5 hops). TLS certificate verification uses the real hostname.
- **Injected `opener` (tests/dev):** callable `(url, timeout) -> (stream, headers)`; `urllib.error.HTTPError` 3xx responses are treated as redirects and re-validated.
- **`file://` (opt-in `allow_file`):** local ingest via `archive.put_file`; remote `file://host/` denied.

Enforcement: declared `Content-Length` > cap rejected up front; actual bytes > cap abort mid-stream (`DownloadTooLarge`); temp `.incoming-*` files are removed on every failure path.

## Archive

`ArchiveStore(root)`:

- `blobs/sha256/<hh>/<rest>` — content-addressed; identical bytes dedup. **Dedup hits re-hash the existing blob** — a corrupted/planted blob fails closed with `IntegrityError` instead of being trusted.
- Writes are temp-file + `os.replace` — readers never see partial blobs; failed ingests leave no temp files.
- `ledger.jsonl` — append-only, each entry carries `prev_hash` + `entry_hash` (SHA-256 of canonical JSON), fsynced. Appends are serialized with an OS-level lock file (`.ledger.lock`) so concurrent writers cannot fork the chain.
- `get(sha256)` re-hashes on every read → `IntegrityError` on mismatch.
- `verify()` audits chain integrity (tolerating and reporting malformed lines rather than crashing), re-hashes every referenced blob, and flags unreferenced blobs on disk.
- `manifests/<acquisition_id>.json` — atomic writes; IDs validated against `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$` with `..` rejected on both read and write.

## Profiler

`profile_file(path)` sniffs magic bytes/structure — never the extension. Detects: GeoTIFF/TIFF, shapefile (header fields validated: version 1000 + known shape type), Parquet, GeoPackage (ZIP + `gpkg_contents` + ≥1 other `gpkg_*` table), generic ZIP/Office, GZIP, PDF, PNG/JPEG, HDF5, NetCDF (CDFv1+v2), SQLite, OSM PBF, OSM XML, GeoJSON, JSON, XML, CSV/TSV, plain text; UTF-8 BOM and UTF-16 inputs handled. `unknown` otherwise. Malformed input returns `unknown` + warnings — the profiler never raises into the pipeline. Files >4 KiB are classified by token heuristics for JSON-family formats (confidence `medium`); GeoTIFF is flagged TIFF-family with a warning that tag inspection is not performed (M1 scope).

## CLI

```bash
python -m meridian eligibility [--dataset-id ID]   # policy dry-run over registry
python -m meridian acquire <dataset-id> [--root DIR] [--allow-http]
                                 [--opener file] [--url URL]
python -m meridian acquire-ogc <dataset-id> <collection-id> [--root DIR]
                                 [--limit N] [--timeout SEC] [--allow-http]
python -m meridian profile <file>...
python -m meridian archive put <file> [--root DIR]
python -m meridian archive verify [--root DIR]
```

`--opener file` enables `file://` URLs (via `--url` override or card entries) for fully offline development; the default transport performs real pinned-IP fetches.

`--url` may select a `download_urls` entry already declared on the card. An override that is not on the card is refused before any network call, so undeclared bytes cannot inherit the card's licence. Offline unit fixtures may still pass a `file://` override when `--opener file` / `allow_file=True` is set.

`acquire-ogc` and `ingest_dataset` with `ogc_collection` paginate an OGC
API Features collection declared on the dataset card. The collection id,
endpoint binding, policy gate, SSRF checks, and immutable archive snapshot
are the same fail-closed path as `meridian.acquire.ogc_features`. A
collection that is not declared on the card is refused before network.

## Tests & benchmarks

- `tests/test_pipeline.py` — policy matrix, SSRF/redirect/size negatives, archive dedup/tamper/ledger/traversal, profiler formats incl. malformed inputs, E2E with injected transport and offline `file://` ingest, registry↔policy consistency.
- `python -m unittest discover -s tests` — 122 tests, all offline.
- `benchmarks/bench_pipeline.py` → `benchmarks/RESULTS.md`.

## Known limitations (M1)

- Ledger has no external anchoring/signing; tamper-evidence is internal-consistency only. `_ledger_tail()` is O(n) per append (O(n²) bulk ingest) — fine at M1 scale.
- No resume/range requests; a failed download restarts.
- No API-key or token auth (`auth_required != "none"` denied by policy); `access_mechanism: "api"` cards are not fetchable in M1.
- `s3://` and other non-http `download_urls` are skipped by `pick_download_url`.
- DNS pinning validates the first resolved IP; multi-IP failover is not implemented.
- Profiler is header-level; no CRS/geometry extraction yet (M2 profiling depth).
- Archive is local filesystem — ADR-0006 production backend undecided.
