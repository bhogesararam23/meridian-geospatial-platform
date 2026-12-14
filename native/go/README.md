# Go infrastructure (experimental)

**Status:** CURRENT scaffold. Not used by production services.

| Module | Purpose |
| --- | --- |
| `meridian-hash` | Streaming SHA-256 matching Python archive digests |
| `meridian-acquire` | Local/HTTPS ticket → content-addressed `ArchiveStore` blob layout (**v0.1.10**) |

```bash
cd native/go/meridian-hash && go test ./... && go build -o meridian-hash ./cmd/meridian-hash
cd ../meridian-acquire && go build -o meridian-acquire .
```

Ops: `publish` (file or https), `check_url`, `hash_file`, `head_url`, `verify_blob`,
`verify_blobs`, `stat_blob`, `list_blobs`, `inventory_blobs`. HTTPS tickets may set
`partial_path` for HTTP Range resume; `head_url` reports Content-Length / Accept-Ranges
after SSRF pin. `verify_blob` re-hashes one path; `verify_blobs` batches up to 256;
`stat_blob` returns size without re-hash; `list_blobs` enumerates CAS entries;
`inventory_blobs` compares ledger↔disk without re-hash. Python opt-in:
`MERIDIAN_ACQUIRE_BIN` + `MERIDIAN_ACQUIRE_USE_GO=1`; optional
`MERIDIAN_ACQUIRE_PARTIAL_DIR` for `{dataset_id}.partial` resume files.

Policy gates remain Python (SSRF SoT: `meridian/acquire/urlsafety.py`). Experimental; excluded from the product image (ADR-0019). See `docs/engineering/GO_ACQUIRE_WORKER_DESIGN.md` and `docs/engineering/NATIVE_KERNEL_DISPOSITION.md`.
