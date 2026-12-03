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
