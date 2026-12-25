// Meridian live-stack rate-limit burst check (#145).
//
// Runs against the nginx front door of the integration stack (NOT the
// gateway port): the point is to prove the deployed front-door limits do
// not reject a realistic interactive-map tile burst, while invalid keys
// are still throttled.
//
// Run (after docker-compose.integration.yml is up, web included):
//   E2E_WEB=http://127.0.0.1:18080 MERIDIAN_API_KEY=mrk_... \
//     node e2e/live_burst.mjs
//
// Acceptance (#145):
//   1. >= 200 Range requests issued in 2 s from one client on /v1/tiles/...
//      are all answered with no 429/503 (the integration fixture has no
//      active tileset, so the honest upstream status is 404; 200/206/304
//      are accepted if a tileset is ever added). Issuance is what the
//      acceptance bounds; completion has a separate generous cap.
//   2. A burst of invalid-key requests on the same tile path is still
//      throttled by the gateway auth-failure limiter (429, code
//      rate_limited, "too many failed authentication attempts").
//
// No npm dependencies — Node >= 20 fetch only.

const WEB = process.env.E2E_WEB ?? "http://127.0.0.1:18080";
const KEY = process.env.MERIDIAN_API_KEY ?? "";
const ORIGIN = process.env.E2E_ORIGIN ?? "http://127.0.0.1:18080";

// Tile path only: must hit the meridian_tiles zone (100 r/s, burst 300,
// limit_conn 64). The fixture has no activated tileset, so 404 from the
// tile service is the expected honest response after passing nginx,
// gateway auth/rate-limit, and the upstream proxy.
const TILE_PATH = "/v1/tiles/integration-fixture/archive.pmtiles";
const RANGE = "bytes=0-1023";

const VALID_REQUESTS = 200;
const VALID_BUDGET_MS = 2000;
// 52 concurrent requests stays under nginx limit_conn 64 and needs only
// four waves for 200 requests (48 needed five), so every request is
// issued inside the 2 s window even when a CI runner is slow.
const VALID_CONCURRENCY = 52;
// Issuance is what #145 bounds; completion only needs a generous cap so
// a hung request cannot pass silently.
const COMPLETION_BUDGET_MS = 10000;
const VALID_STATUSES = new Set([200, 206, 304, 404]);

// Worst-case fixed-window split (gateway failed_auth uses 60 s windows):
// 130 invalid attempts split across a window boundary still exceed the
// default 60/60 s cap on both sides, so at least one 429 is deterministic.
const INVALID_REQUESTS = 130;
const INVALID_CONCURRENCY = 20;

const results = [];
function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? " — " + detail : ""}`);
}

if (!KEY) {
  console.error("MERIDIAN_API_KEY is required (bootstrap via " +
    "scripts/integration_bootstrap.py)");
  process.exit(2);
}

async function tileRequest(path, key) {
  const headers = {
    Accept: "application/json",
    Origin: ORIGIN,
    Range: RANGE,
    Authorization: `Bearer ${key}`,
  };
  const t0 = performance.now();
  try {
    const resp = await fetch(`${WEB}${path}`, {
      headers,
      signal: AbortSignal.timeout(15000),
    });
    const body = await resp.text();
    let json = null;
    try { json = JSON.parse(body); } catch { /* non-JSON body */ }
    return {
      status: resp.status,
      family: resp.headers.get("x-meridian-family"),
      ms: performance.now() - t0,
      text: body,
      json,
    };
  } catch (err) {
    return {
      status: 0,
      family: null,
      ms: performance.now() - t0,
      text: String(err),
      json: null,
    };
  }
}

async function runPool(count, concurrency, fn) {
  const out = new Array(count);
  let next = 0;
  async function worker() {
    for (;;) {
      const i = next++;
      if (i >= count) return;
      out[i] = await fn(i);
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(concurrency, count) }, () => worker()),
  );
  return out;
}

function histogram(statuses) {
  const h = {};
  for (const s of statuses) h[s] = (h[s] ?? 0) + 1;
  return h;
}

// ---------- 1. valid-key tile Range burst through nginx ----------------
{
  const t0 = performance.now();
  const issuedAt = new Array(VALID_REQUESTS);
  const responses = await runPool(
    VALID_REQUESTS, VALID_CONCURRENCY, (i) => {
      issuedAt[i] = performance.now() - t0;
      return tileRequest(TILE_PATH, KEY);
    },
  );
  const elapsed = performance.now() - t0;
  const issueElapsed = Math.max(...issuedAt);
  const statuses = responses.map(r => r.status);
  const hist = histogram(statuses);
  const bad = responses.filter(r => r.status === 429 || r.status === 503);
  const unexpected = responses.filter(r => !VALID_STATUSES.has(r.status));
  const throughGateway = responses.filter(r => r.family === "tiles").length;

  check(`tile burst: ${VALID_REQUESTS} Range requests issued`,
        responses.length === VALID_REQUESTS, `issued=${responses.length}`);
  check(`tile burst: all ${VALID_REQUESTS} requests issued within ` +
        `${VALID_BUDGET_MS} ms`,
        issueElapsed <= VALID_BUDGET_MS,
        `issued_in=${issueElapsed.toFixed(0)}ms ` +
        `concurrency=${VALID_CONCURRENCY}`);
  check("tile burst: no 429/503 on the tile path",
        bad.length === 0,
        `429/503=${bad.length} statuses=${JSON.stringify(hist)}`);
  check("tile burst: all responses are honest tile/service statuses",
        unexpected.length === 0,
        unexpected.length
          ? `unexpected=${JSON.stringify(histogram(
              unexpected.map(r => r.status)))}`
          : `statuses=${JSON.stringify(hist)}`);
  check("tile burst: every response traversed the gateway tiles family",
        throughGateway === VALID_REQUESTS,
        `x-meridian-family=tiles ${throughGateway}/${VALID_REQUESTS}`);
  check(`tile burst completed within ${COMPLETION_BUDGET_MS} ms`,
        elapsed <= COMPLETION_BUDGET_MS,
        `elapsed=${elapsed.toFixed(0)}ms`);
  const maxMs = Math.max(...responses.map(r => r.ms));
  console.log(`INFO  tile burst issued_in=${issueElapsed.toFixed(0)}ms ` +
    `elapsed=${elapsed.toFixed(0)}ms max_latency=${maxMs.toFixed(0)}ms ` +
    `statuses=${JSON.stringify(hist)}`);
}

// Let the nginx tile leaky bucket drain before the auth-failure probe so
// the two limits are observed independently (burst 300, drain 100/s).
await new Promise(resolve => setTimeout(resolve, 1500));

// ---------- 2. invalid-key burst is still throttled --------------------
{
  // Valid key shape (mrk_d_ + 40 charset chars) so the gateway reaches
  // its auth-failure limiter instead of rejecting on shape alone.
  const invalidKey = "mrk_d_" + "x".repeat(40);
  const responses = await runPool(
    INVALID_REQUESTS, INVALID_CONCURRENCY,
    () => tileRequest(TILE_PATH, invalidKey),
  );
  const statuses = responses.map(r => r.status);
  const hist = histogram(statuses);
  const throttled = responses.filter(r => r.status === 429);
  const gatewayThrottled = throttled.filter(r =>
    typeof r.json?.error?.message === "string" &&
    /failed authentication/i.test(r.json.error.message));
  const nginxThrottled = throttled.length - gatewayThrottled.length;
  const unauthorized = responses.filter(r => r.status === 401);
  const other = responses.filter(r =>
    r.status !== 401 && r.status !== 429);

  check("invalid-key burst is throttled with 429",
        gatewayThrottled.length >= 1,
        `429=${throttled.length} gateway_auth_429=${gatewayThrottled.length} ` +
        `statuses=${JSON.stringify(hist)}`);
  check("invalid-key throttle is the gateway auth-failure limiter " +
        "(not the nginx tile zone)",
        nginxThrottled === 0,
        `non_auth_429=${nginxThrottled}`);
  check("invalid-key burst: 401 then 429 throttle, no other statuses",
        unauthorized.length >= 1 && other.length === 0,
        `401=${unauthorized.length} other=${other.length}`);
  if (gatewayThrottled.length) {
    const sample = gatewayThrottled[0].json?.error;
    console.log(`INFO  gateway throttle sample: ${JSON.stringify(sample)}`);
  }
}

const fails = results.filter(r => !r.ok);
console.log(`\n${results.length - fails.length}/${results.length} checks passed`);
process.exit(fails.length ? 1 : 0);
