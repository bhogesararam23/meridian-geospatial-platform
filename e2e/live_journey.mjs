// Meridian live-stack journey — API-level checks against the REAL gateway.
//
// This is the honest increment of e2e/run.mjs for the Campaign 04
// integration fixture (fixtures/integration/, 5 hand-authored DE points).
// The full browser journey still needs a pilot-scale stack (tiles,
// raster, routing graph); this script proves the gateway path end to
// end on the tiny fixture and asserts the documented honest-coverage
// behaviours at the API boundary.
//
// Run (after docker-compose.integration.yml is up and the fixture is
// loaded — see .github/workflows/integration-stack.yml):
//   E2E_API=http://127.0.0.1:18800 MERIDIAN_API_KEY=mrk_... \
//     node e2e/live_journey.mjs
//
// No npm dependencies — Node >= 20 fetch only.

const API = process.env.E2E_API ?? "http://127.0.0.1:18800";
const KEY = process.env.MERIDIAN_API_KEY ?? "";
// The bootstrap key is publishable: gateway auth.enforce allowed_origins
// requires an Origin (or Referer) matching MERIDIAN_CORS_ORIGINS. Default
// matches .env.integration.example / integration_bootstrap.py.
const ORIGIN = process.env.E2E_ORIGIN ?? "http://127.0.0.1:18080";

// Latency budget for the 5-entity fixture search. Deliberately generous:
// this guards against pathological regressions (full scans, connection
// leaks), not against pilot-scale performance. Tighten when a real
// latency SLO exists (tracked in docs/product/MVP_REGION.md).
const SEARCH_P95_BUDGET_MS = 5000;
const SEARCH_SAMPLES = 15;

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

async function req(path, { method = "GET", body, auth = true } = {}) {
  const headers = { Accept: "application/json", Origin: ORIGIN };
  if (auth) headers.Authorization = `Bearer ${KEY}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const t0 = performance.now();
  const resp = await fetch(`${API}${path}`, {
    method, headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(30000),
  });
  const ms = performance.now() - t0;
  const text = await resp.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* non-JSON body */ }
  return { status: resp.status, json, text, ms };
}

// ---------- authenticated system health ----------
{
  const r = await req("/v1/system/health");
  check("system health ok", r.status === 200 && r.json?.ok === true,
        `HTTP ${r.status}`);
}

// ---------- honest coverage: empty families reported, not invented ----
{
  const r = await req("/v1/data/coverage");
  const d = r.json ?? {};
  const honest =
    r.status === 200 &&
    Array.isArray(d.vector_tiles) && d.vector_tiles.length === 0 &&
    Array.isArray(d.raster_tiles) && d.raster_tiles.length === 0 &&
    d.routing === null &&
    d.search && d.search.status === "active" &&
    (d.search.documents ?? 0) > 0;
  check("coverage reports empty families honestly (no tiles/routing " +
        "fabricated; search active)", honest,
        `HTTP ${r.status} search_docs=${d.search?.documents} ` +
        `vector=${d.vector_tiles?.length} raster=${d.raster_tiles?.length} ` +
        `routing=${JSON.stringify(d.routing)}`);
}

// ---------- tiles: no active tileset is an honest empty list ----------
{
  const r = await req("/v1/tiles");
  const n = r.json?.tilesets?.length;
  check("tiles endpoint reports zero tilesets (unpublished, not faked)",
        r.status === 200 && n === 0, `HTTP ${r.status} tilesets=${n}`);
}

// ---------- search: fixture place found, latency measured -------------
{
  const queries = [
    "Wilmington", "Fixture", "New Castle", "Dover", "Brandywake",
    "Wilmington", "Fixture", "New Castle", "Dover", "Brandywake",
    "Wilmington", "Fixture", "New Castle", "Dover", "Brandywake",
  ];
  // "Brandywake" is a deliberate misspelling probe: it must not error.
  const lat = [];
  let first = null;
  for (const q of queries) {
    const r = await req(`/v1/search?q=${encodeURIComponent(q)}&limit=5`);
    if (first === null) first = r;
    if (r.status === 200) lat.push(r.ms);
  }
  lat.sort((a, b) => a - b);
  const p95 = lat.length
    ? lat[Math.min(lat.length - 1, Math.ceil(0.95 * lat.length) - 1)]
    : Infinity;
  const names = (first?.json?.results ?? [])
    .map(x => x.name ?? x.label ?? "").join(" | ");
  check("search returns fixture place",
        first?.status === 200 &&
        /fixture wilmington center/i.test(names),
        `HTTP ${first?.status} hits=[${names}]`);
  check(`search p95 latency < ${SEARCH_P95_BUDGET_MS}ms (fixture)`,
        Number.isFinite(p95) && p95 < SEARCH_P95_BUDGET_MS,
        `p95=${p95.toFixed(0)}ms over ${lat.length} samples ` +
        `(min=${lat[0]?.toFixed(0)} max=${lat.at(-1)?.toFixed(0)})`);
}

// ---------- routing: honest refusal with no active graph --------------
{
  const r = await req("/v1/routing/route", {
    method: "POST",
    body: {
      coordinates: [[-75.55, 39.74], [-75.52, 39.75]],
      profile: "car", objective: "fastest",
    },
  });
  const blob = JSON.stringify(r.json ?? r.text ?? "");
  const j = r.json ?? {};
  const fabricated = j.legs !== undefined || j.geometry !== undefined ||
    j.distance_m !== undefined || j.duration_s !== undefined;
  // The routing service's {"error":"no_active_graph"} is flattened by
  // _out() into HTTP 503 {"detail":"no active routing graph generation"}
  // — the machine code does not survive the HTTP boundary today.
  check("routing refuses honestly with no active graph (no fabricated route)",
        r.status === 503 && /no active routing graph/i.test(blob) &&
        typeof j.detail === "string" && !fabricated,
        `HTTP ${r.status} body=${blob.slice(0, 160)}`);
}

// ---------- auth: unauthenticated calls are rejected -------------------
{
  const r = await req("/v1/search?q=Wilmington", { auth: false });
  check("unauthenticated search rejected", r.status === 401,
        `HTTP ${r.status}`);
}

const fails = results.filter(r => !r.ok);
console.log(`\n${results.length - fails.length}/${results.length} checks passed`);
process.exit(fails.length ? 1 : 0);
