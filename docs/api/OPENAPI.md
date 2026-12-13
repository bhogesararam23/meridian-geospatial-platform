# Public API — OpenAPI

The gateway's machine-readable contract is **OpenAPI 3.1**, generated
from the live FastAPI application (`meridian.gateway.server:app`).

- **Live spec:** `GET /openapi.json` on any gateway instance, or the
  interactive docs at `/docs`.
- **Curated snapshot:** [`openapi.json`](openapi.json) — committed
  for offline review, SDK generation, and contract diffing.

## Regenerating the snapshot

```sh
python scripts/export_openapi.py
```

`tests/test_openapi.py::test_committed_snapshot_matches_app` fails if
the committed file drifts from the app — regenerate and commit in the
same change as any route modification.

## Scope notes

- First-party routes (`/v1/system/*`, `/v1/data/*`, `/v1/styles`,
  `/v1/admin/*`, `/v1/usage`, `/health`) are fully described.
- Proxied data families (`/v1/tiles`, `/v1/search`, `/v1/geocode`,
  `/v1/autocomplete`, `/v1/routing`, `/v1/raster`) appear as schema
  stand-ins so the spec covers the whole public surface; request/response
  detail lives in `docs/architecture/PUBLIC_API.md` and each family's
  own service.
- Admin endpoints (`/v1/admin/*`, `/v1/usage`, `/v1/raster/cache`)
  authenticate with `X-Admin-Token` matching `MERIDIAN_ADMIN_TOKEN`;
  they do **not** require an API key. Data endpoints require
  `data:read` (see `/v1/system/capabilities` for the live scope
  matrix).
- Errors (including FastAPI 404/422) use
  `{"error":{"code","message","request_id"}}`, not `{detail:...}`.
