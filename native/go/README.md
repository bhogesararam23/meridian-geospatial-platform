# Go infrastructure (experimental)

**Status:** CURRENT scaffold. Not used by production services.

| Module | Purpose |
| --- | --- |
| `meridian-hash` | Streaming SHA-256 matching Python archive digests |
| `meridian-acquire` | Local-file ticket → content-addressed `ArchiveStore` blob layout |

```bash
cd native/go/meridian-hash && go test ./... && go build -o meridian-hash ./cmd/meridian-hash
cd ../meridian-acquire && go build -o meridian-acquire .
```

HTTP/URL fetch and policy gates remain Python. See `docs/engineering/GO_ACQUIRE_WORKER_DESIGN.md`.
