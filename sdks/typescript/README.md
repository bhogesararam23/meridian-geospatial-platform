# @meridian/sdk — TypeScript client for the Meridian public API

Typed client for the GEO-0010 gateway (`/v1`). **Private package — not
published to npm.** Works in Node 18+ and browsers (global `fetch`,
injectable).

## Install / build (from repo)

```bash
cd sdks/typescript
npm install
npm run build      # tsc -> dist/
npm test           # build + node --test (15 tests, mock fetch)
```

## Usage

```ts
import { MeridianClient } from "@meridian/sdk";

const mc = new MeridianClient({
  baseUrl: "http://127.0.0.1:8800",   // gateway origin
  apiKey: "mrk_d_...",                // browser-safe restricted key
});

await mc.systemCapabilities();
const { results } = await mc.search("bern", { limit: 5 });
const fwd = await mc.geocodeForward("Bern", { country: "CH" });
// fwd.results[0].entity_class / admin1 / admin2 when the search service supplies them
const rev = await mc.geocodeReverse(46.95, 7.45);
const route = await mc.route({
  coordinates: [[7.44, 46.95], [7.45, 46.96]],
  profile: "car", objective: "fastest",
});
const tiles = await mc.tilesets();
const raster = await mc.rasterTilesets();   // status=active only
const ds = await mc.datasets();
const rel = await mc.release("rel-m5-pilot-01");
const buf = await mc.artifactBytes(rel.artifacts[0].artifact_id);

// binary/range
const res = await mc.fetchBinary("/v1/data/artifacts/<id>",
  { headers: { Range: "bytes=0-1023" } });
```

## Behaviour

- Auth: `Authorization: Bearer mrk_...` on every request; keys never
  appear in URLs.
- Errors: `MeridianError` carries `status`, `code`, `requestId`;
  `MeridianTimeoutError` on timeout.
- Timeouts: `timeoutMs` (default 30 s) via AbortController.
- Cancellation: pass `{ signal }` to any method or `fetchBinary`.
- Retries: idempotent GET/HEAD only, on 429/503, exponential backoff
  (`retries`, `retryDelayMs`). POSTs are never retried.
- Extra headers via `headers` option (e.g. `X-Client`).

See `examples/search-route.mjs` for a runnable demo.

## Regions, coverage and freshness (GEO-0011 / M9)

```ts
const mc = new MeridianClient({ baseUrl, apiKey });

// Which regional search generations are active (one per scope)?
const { regions } = await mc.regions();

// Federated by default; pin one region when you know it:
await mc.search("東京", { region: "jp" });

// Measured coverage: staged vs served features per Web-Mercator cell,
// and a ranked "promote next" list of unserved countries.
const cells = await mc.coverageCells({ zoom: 6, bbox: "5,45,11,48" });
const gaps  = await mc.coverageAttribution({ zoom: 6, limit: 20 });

// Source freshness per dataset.
const fresh = await mc.freshness();
const cov = await mc.coverage();
// cov.freshness.cadence / cov.freshness.snapshots; missing snapshot probes stay unknown
// cov.dimensions.provenance.independently_verified_datasets is not licence verified
```

`coverageCells` / `coverageAttribution` need the `data:read` scope.
`coverageGrid` / `coverageGaps` are the older, conservative bounds-based
views and over-report coverage.

This SDK does not call operator endpoints. `/v1/admin/*`, `/v1/usage`,
and `/v1/raster/cache` authenticate with `X-Admin-Token` alone
(`MERIDIAN_ADMIN_TOKEN`); they do not accept an API key as a substitute.
