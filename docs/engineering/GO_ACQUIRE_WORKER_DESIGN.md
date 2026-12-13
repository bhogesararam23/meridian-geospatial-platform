# Go acquisition worker — design note (PROPOSED)

**Status:** PROPOSED. Not implemented as a service.  
**Depends on:** `native/go/meridian-hash` (SHA-256 parity landed).

## Problem

Python `meridian.acquire` is correct and policy-aware but process-heavy when
fan-out across many URLs. Go is a candidate for long-running download workers.

## Non-negotiable contracts (must match Python)

1. Dataset card + `licence_domain` / `evaluation_only` gates (fail closed for OSM).
2. URL safety / allow_http / allow_file policy.
3. Content-addressed archive blob named by lowercase hex SHA-256.
4. Manifest fields: url, sha256, size_bytes, fetched_at, fetcher identity.
5. Never mutate an existing blob with different bytes.

## Proposed split

| Concern | Language |
| --- | --- |
| Policy decision (card load, deny) | Python (retain) — emits a job ticket JSON |
| Parallel fetch + hash + store | Go worker |
| Canonical DB writes | Python workflow stage after worker success |

## Ticket schema (draft)

```json
{
  "ticket_version": 1,
  "dataset_id": "…",
  "url": "https://…",
  "max_bytes": 2147483648,
  "timeout_s": 120,
  "archive_root": "data/archive",
  "expected_sha256": null
}
```

Worker result:

```json
{
  "ok": true,
  "sha256": "…",
  "size_bytes": 123,
  "path": "data/archive/ab/cd/…",
  "fetcher": "meridian-acquire-go/0.1"
}
```

## First implementation slice

1. `meridian-hash` already exists.
2. Add `meridian-acquire` binary: read ticket from stdin/file, GET url, stream to temp, hash, atomic publish into archive layout matching Python `ArchiveStore`.
3. Parity test: same URL fixture → identical sha256 and byte size as Python acquire.
4. Only then register a workflow stage that shells out / gRPC-calls the worker.

## Explicitly deferred

- Replacing Python policy engine.
- gRPC until one worker binary proves checksum parity.
- Kubernetes autoscaling stories.
