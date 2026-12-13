# Go infrastructure (experimental)

**Status:** CURRENT scaffold. Not used by production services.

| Module | Purpose |
| --- | --- |
| `meridian-hash` | Streaming SHA-256 matching Python archive digests |

```bash
cd native/go/meridian-hash
go test ./...
go build -o meridian-hash ./cmd/meridian-hash
```

See `docs/architecture/LANGUAGE_STRATEGY.md`.
