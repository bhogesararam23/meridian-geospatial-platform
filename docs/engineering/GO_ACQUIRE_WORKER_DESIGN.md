# Go acquisition worker — design note

**Status:** IN PROGRESS (local-file + HTTPS ticket path landed; opt-in engine bridge).  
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

## Split (current)

| Concern | Language |
| --- | --- |
| Policy decision (card load, deny) | Python (retain) |
| Opt-in byte fetch + hash + store | Go `meridian-acquire` when `MERIDIAN_ACQUIRE_USE_GO=1` |
| Archive ledger + manifest | Python `ArchiveStore.acknowledge_external_blob` |
| Canonical DB writes | Python workflow |

Default path remains pure Python. Go never decides licence/policy.

## Ticket schema (v1)

```json
{
  "ticket_version": 1,
  "dataset_id": "…",
  "source_path": "…",
  "url": "https://…",
  "max_bytes": 2147483648,
  "timeout_s": 120,
  "archive_root": "data/archive",
  "fetcher": "meridian/acquire/go_worker"
}
```

Either `source_path` or `url` (https only).

## Landed

1. `meridian-hash` SHA-256 parity.
2. `meridian-acquire` local-file + HTTPS GET into ArchiveStore blob layout.
3. SSRF guard: refuse private/loopback/link-local literals and resolved addresses;
   re-check on redirects (≤5). Dial pins to a validated public IP (TLS SNI keeps
   the hostname) — same TOCTOU class as Python `_open_pinned`.
4. Python opt-in: `MERIDIAN_ACQUIRE_BIN` + `MERIDIAN_ACQUIRE_USE_GO=1` in `engine.acquire`.
5. Optional resume: ticket `partial_path` (acquire ≥0.1.2) or env
   `MERIDIAN_ACQUIRE_PARTIAL_DIR` → `{dir}/{dataset_id}.partial` for HTTPS Range.
6. `head_url` (acquire ≥0.1.3): SSRF-pinned HTTPS HEAD for Content-Length /
   Accept-Ranges before committing to a Range resume.
7. `verify_blob` (acquire ≥0.1.4): re-hash `blobs/sha256/<hh>/<rest>` and
   confirm the digest matches the path-derived SHA (worker integrity without
   a full ledger walk).
8. `list_blobs` (acquire ≥0.1.5): walk `blobs/sha256/` and return sha/size/path
   listing (inventory without ledger parse).
9. `stat_blob` (acquire ≥0.1.6): `os.Stat` a path-derived blob without re-hash
   (fast size check; use `verify_blob` for integrity).
10. `inventory_blobs` (acquire ≥0.1.7): parse `ledger.jsonl` put/acquire SHAs vs
    on-disk listing; report missing/unreferenced/tmp leftovers (no re-hash).
11. `verify_blobs` (acquire ≥0.1.8): batch re-hash up to 256 digests; per-sha
    results with verified/failed counts.
12. `has_blob` (acquire ≥0.1.9): existence check without re-hash (`exists` bool;
    missing is not an error). Parity with `ArchiveStore.has` / `archive has` CLI.
13. `purge_tmp` (acquire ≥0.1.10): delete `.tmp-` crash leftovers under `blobs/`
    (`dry_run` lists only). Never touches completed CAS objects.
14. `worker` mode (acquire ≥0.1.11): long-lived stdin line protocol with
    bounded concurrency (`--concurrency` / `MERIDIAN_ACQUIRE_CONCURRENCY`);
    ready banner; `quit` drains in-flight. Policy still Python.

## HTTPS safety (2026-12-13)

- DNS-pinned dial + private/loopback/link-local/CGNAT refusal.
- Redirects re-checked; max 5 hops.
- When `max_bytes` is omitted/≤0 on HTTPS tickets, default **512 MiB**
  cap applies (defense-in-depth; Python policy should still set budgets).

## Explicitly deferred

- Replacing Python policy engine.
- Full pinned-IP transport parity with `downloader._PinnedHTTPSConnection`.
- gRPC until fan-out measurements justify it.
- Kubernetes autoscaling stories.
