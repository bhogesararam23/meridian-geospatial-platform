# Go infrastructure (experimental)

**Status:** CURRENT scaffold. Not used by production services.

| Module | Purpose |
| --- | --- |
| `meridian-hash` | Streaming SHA-256 matching Python archive digests |
| `meridian-acquire` | Local/HTTPS ticket → content-addressed `ArchiveStore` blob layout (v0.1.2) |

```bash
cd native/go/meridian-hash && go test ./... && go build -o meridian-hash ./cmd/meridian-hash
cd ../meridian-acquire && go build -o meridian-acquire .
```

Ops: `publish` (file or https), `check_url`, `hash_file`. HTTPS tickets may set
`partial_path` for HTTP Range resume. Python opt-in:
`MERIDIAN_ACQUIRE_BIN` + `MERIDIAN_ACQUIRE_USE_GO=1`; optional
`MERIDIAN_ACQUIRE_PARTIAL_DIR` for `{dataset_id}.partial` resume files.

Policy gates remain Python. See `docs/engineering/GO_ACQUIRE_WORKER_DESIGN.md`.
