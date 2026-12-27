// Node test-runner tests for @meridian/sdk — mock fetch, no network.
import { test } from "node:test";
import assert from "node:assert/strict";
import { MeridianClient, MeridianError,
         MeridianTimeoutError,
         acceptHeaders, negotiate,
         applyAuthHeaders, authModeInventory, bearerHeader,
         inventoryClientBudgets, planSdkRateLimits } from "../dist/index.js";

const KEY = "mrk_d_testkey0123456789abcdef";

function jsonResponse(status, body, headers = {}) {
  return new Response(JSON.stringify(body), {
    status, headers: { "content-type": "application/json", ...headers },
  });
}

function makeFetch(impl) {
  const calls = [];
  const f = async (url, init) => {
    calls.push({ url: String(url), init });
    return impl(url, init, calls.length);
  };
  f.calls = calls;
  return f;
}

function neverResolvingBodyResponse(status = 200, headers = {}) {
  return new Response(new ReadableStream({
    pull() { /* stall — headers only */ },
  }), { status, headers: { "content-type": "application/json", ...headers } });
}

function midStreamStallResponse(firstChunk, stallAfterEnqueue = true) {
  return new Response(new ReadableStream({
  async pull(controller) {
      controller.enqueue(firstChunk);
      if (stallAfterEnqueue) {
        await new Promise(() => {});
      }
    },
  }), { status: 200, headers: { "content-type": "application/json" } });
}

function client(fetchImpl, opts = {}) {
  return new MeridianClient({
    baseUrl: "http://gw.test", apiKey: KEY,
    fetch: fetchImpl, retries: 0, ...opts,
  });
}

test("constructor validates baseUrl and key", () => {
  assert.throws(() => new MeridianClient({ baseUrl: "", apiKey: KEY }));
  assert.throws(() => new MeridianClient(
    { baseUrl: "http://x", apiKey: "bad" }));
});

test("search sends auth header and query params", async () => {
  const f = makeFetch(() => jsonResponse(200, { results: [{ name: "Bern" }] }));
  const mc = client(f);
  const r = await mc.search("bern", { limit: 3, country: "CH" });
  assert.equal(r.results[0].name, "Bern");
  const { url, init } = f.calls[0];
  assert.ok(url.includes("/v1/search"));
  assert.ok(url.includes("q=bern") && url.includes("limit=3"));
  assert.equal(init.headers.Authorization, `Bearer ${KEY}`);
});

test("catalogue 404 envelope maps to MeridianError", async () => {
  const f = makeFetch(() => jsonResponse(404, {
    error: { code: "not_found", message: "release not found", request_id: "rid-9" },
  }));
  await assert.rejects(client(f).release("nope"), (e) => {
    assert.ok(e instanceof MeridianError);
    assert.equal(e.status, 404);
    assert.equal(e.code, "not_found");
    assert.equal(e.requestId, "rid-9");
    return true;
  });
});

test("error responses map to MeridianError with code+requestId", async () => {
  const f = makeFetch(() => jsonResponse(403, {
    error: { code: "forbidden", message: "nope", request_id: "r1" },
  }));
  const mc = client(f);
  await assert.rejects(mc.search("x"), (e) => {
    assert.ok(e instanceof MeridianError);
    assert.equal(e.status, 403);
    assert.equal(e.code, "forbidden");
    assert.equal(e.requestId, "r1");
    return true;
  });
});

test("400/401/429/503 statuses surface correctly", async () => {
  for (const [status, code] of [[400, "bad_request"], [401, "unauthorized"],
                                [429, "rate_limited"], [503, "upstream_unavailable"]]) {
    const f = makeFetch(() => jsonResponse(status, {
      error: { code, message: "m" } }));
    await assert.rejects(client(f).search("x"),
      (e) => e instanceof MeridianError && e.status === status);
  }
});

test("non-JSON 200 body is returned as text", async () => {
  const f = makeFetch(() => new Response("plain", { status: 200 }));
  const mc = client(f);
  assert.equal(await mc.systemHealth(), "plain");
});

test("malformed JSON falls back to text", async () => {
  const f = makeFetch(() => new Response("{not json", { status: 200 }));
  assert.equal(await client(f).systemHealth(), "{not json");
});

test("timeout aborts slow requests", async () => {
  const f = makeFetch((_u, init) => new Promise((_res, rej) => {
    init.signal.addEventListener("abort", () =>
      rej(new DOMException("aborted", "AbortError")));
  }));
  const mc = client(f, { timeoutMs: 30 });
  await assert.rejects(mc.search("x"), MeridianTimeoutError);
});

test("caller AbortSignal cancels request", async () => {
  const f = makeFetch((_u, init) => new Promise((_res, rej) => {
    init.signal.addEventListener("abort", () =>
      rej(new DOMException("aborted", "AbortError")));
  }));
  const mc = client(f, { timeoutMs: 5000 });
  const ctl = new AbortController();
  const p = mc.search("x", {}, ctl.signal);
  ctl.abort();
  await assert.rejects(p);
});

test("timeout covers stalled response body after headers", async () => {
  const f = makeFetch(() => neverResolvingBodyResponse());
  const mc = client(f, { timeoutMs: 40 });
  const t0 = Date.now();
  await assert.rejects(mc.search("x"), MeridianTimeoutError);
  assert.ok(Date.now() - t0 < 500, "body stall must not wait forever");
});

test("caller AbortSignal cancels mid body read", async () => {
  const enc = new TextEncoder();
  const f = makeFetch(() => midStreamStallResponse(enc.encode('{"par')));
  const mc = client(f, { timeoutMs: 5000 });
  const ctl = new AbortController();
  const p = mc.search("x", {}, ctl.signal);
  await new Promise((r) => setTimeout(r, 5));
  ctl.abort();
  await assert.rejects(p);
});

test("fetchBinary timeout covers stalled body stream", async () => {
  const f = makeFetch(() => neverResolvingBodyResponse(206));
  const mc = client(f, { timeoutMs: 40 });
  const resp = await mc.fetchBinary("/v1/data/artifacts/x");
  const t0 = Date.now();
  await assert.rejects(resp.arrayBuffer(), MeridianTimeoutError);
  assert.ok(Date.now() - t0 < 500);
});

test("fetchBinary caller signal cancels body read", async () => {
  const enc = new TextEncoder();
  const f = makeFetch(() => midStreamStallResponse(enc.encode("bytes")));
  const mc = client(f, { timeoutMs: 5000 });
  const ctl = new AbortController();
  const resp = await mc.fetchBinary("/v1/data/artifacts/x",
                                    { signal: ctl.signal });
  const p = resp.arrayBuffer();
  await new Promise((r) => setTimeout(r, 5));
  ctl.abort();
  await assert.rejects(p);
});

test("artifactPath and rasterTileUrl encode path segments", () => {
  const mc = client(makeFetch(() => jsonResponse(200, {})));
  assert.equal(mc.artifactPath("a/b"), "/v1/data/artifacts/a%2Fb");
  assert.equal(
    mc.rasterTileUrl("tile set", 1, 2, 3, "png"),
    "http://gw.test/v1/raster/tilesets/tile%20set/1/2/3.png",
  );
});

test("GET honours Retry-After on 429", async () => {
  let n = 0;
  const f = makeFetch(() => {
    n++;
    if (n === 1) {
      return jsonResponse(429, { error: { code: "rate_limited", message: "x" } },
                          { "Retry-After": "0" });
    }
    return jsonResponse(200, { ok: true });
  });
  const mc = client(f, { retries: 1, retryDelayMs: 60_000 });
  const t0 = Date.now();
  assert.deepEqual(await mc.search("x"), { ok: true });
  assert.equal(n, 2);
  assert.ok(Date.now() - t0 < 5_000, "Retry-After 0 must not use retryDelayMs");
});

test("GET retries on 429/503, POST never retries", async () => {
  let n = 0;
  const f = makeFetch(() => {
    n++;
    return jsonResponse(n < 3 ? 503 : 200, n < 3
      ? { error: { code: "upstream_unavailable", message: "x" } }
      : { ok: true });
  });
  const mc = client(f, { retries: 3, retryDelayMs: 1 });
  assert.deepEqual(await mc.search("x"), { ok: true });
  assert.equal(n, 3);

  let m = 0;
  const f2 = makeFetch(() => {
    m++;
    return jsonResponse(503, { error: { code: "x", message: "y" } });
  });
  const mc2 = client(f2, { retries: 3, retryDelayMs: 1 });
  await assert.rejects(mc2.route({ coordinates: [[7, 46], [8, 47]] }));
  assert.equal(m, 1);   // unsafe method: single attempt
});

test("routing methods post correct payloads", async () => {
  const f = makeFetch(() => jsonResponse(200, { route: true }));
  const mc = client(f);
  await mc.route({ coordinates: [[7.4, 46.9], [7.5, 47.0]],
                   profile: "car" });
  assert.equal(f.calls[0].init.method, "POST");
  assert.deepEqual(JSON.parse(f.calls[0].init.body).profile, "car");

  await mc.matrix({ sources: [[7, 46]], targets: [[8, 47]] });
  assert.ok(String(f.calls[1].url).includes("/v1/routing/matrix"));

  await mc.nearest(7.4, 46.9, { max_m: 100 });
  assert.ok(String(f.calls[2].url).includes("/v1/routing/nearest"));
  assert.ok(String(f.calls[2].url).includes("max_m=100"));

  await mc.isochrone({ coordinate: [7.4, 46.9], cost_s: 600 });
  assert.ok(String(f.calls[3].url).includes("/v1/routing/isochrone"));

  await mc.mapMatch({ points: [[7, 46], [7.1, 46.1]] });
  assert.ok(String(f.calls[4].url).includes("/v1/routing/map-match"));
});

test("catalogue + styles + system methods hit right paths", async () => {
  const f = makeFetch(() => jsonResponse(200, {}));
  const mc = client(f);
  await mc.systemCapabilities();
  await mc.tilesets();
  await mc.rasterTilesets();
  await mc.rasterAssets();
  await mc.datasets();
  await mc.releases("usgs-gnis");
  await mc.release("rel-x");
  await mc.styles();
  await mc.style("meridian-dark");
  const paths = f.calls.map(c => new URL(c.url).pathname);
  assert.deepEqual(paths, [
    "/v1/system/capabilities", "/v1/tiles", "/v1/raster/tilesets",
    "/v1/raster/assets", "/v1/data/datasets", "/v1/data/releases",
    "/v1/data/releases/rel-x", "/v1/styles", "/v1/styles/meridian-dark",
  ]);
  assert.ok(String(f.calls[5].url).includes("dataset_id=usgs-gnis"));
});

test("fetchBinary returns Response and forwards range header", async () => {
  const f = makeFetch(() => new Response("bytes", { status: 206 }));
  const mc = client(f);
  const r = await mc.fetchBinary("/v1/data/artifacts/abc",
                                { headers: { Range: "bytes=0-3" } });
  assert.equal(r.status, 206);
  const { url, init } = f.calls[0];
  assert.ok(url.endsWith("/v1/data/artifacts/abc"));
  assert.equal(init.headers.Range, "bytes=0-3");
  assert.equal(init.headers.Authorization, `Bearer ${KEY}`);
});

test("artifactBytes returns ArrayBuffer", async () => {
  const f = makeFetch(() => new Response(new Uint8Array([1, 2, 3])));
  const mc = client(f);
  const buf = await mc.artifactBytes("id1");
  assert.ok(buf instanceof ArrayBuffer);
  assert.equal(buf.byteLength, 3);
});

test("custom extra headers merged", async () => {
  const f = makeFetch(() => jsonResponse(200, {}));
  const mc = client(f, { headers: { "X-Client": "test" } });
  await mc.systemCapabilities();
  assert.equal(f.calls[0].init.headers["X-Client"], "test");
});

test("rasterTileUrl builds public path", () => {
  const mc = client(makeFetch(() => jsonResponse(200, {})));
  assert.equal(
    mc.rasterTileUrl("cop-dem-glo-30-pilot", 12, 2145, 1430, "terrarium"),
    "http://gw.test/v1/raster/tilesets/cop-dem-glo-30-pilot" +
    "/12/2145/1430.terrarium");
});

test("coverage, freshness and region methods hit the right paths", async () => {
  const seen = [];
  const f = makeFetch((url) => {
    seen.push(String(url));
    return jsonResponse(200, { ok: true });
  });
  const mc = client(f);
  await mc.coverageCells({ zoom: 6, bbox: "5,45,11,48" });
  await mc.coverageAttribution({ zoom: 6, limit: 5 });
  await mc.coverageGrid({ zoom: 4 });
  await mc.coverageGaps("1,2,3,4", { zoom: 4, family: "routing" });
  await mc.coverage();
  await mc.freshness();
  await mc.regions();
  await mc.rasterCatalogue();
  const path = (u) => new URL(u).pathname;
  assert.deepEqual(seen.map(path), [
    "/v1/data/coverage/cells", "/v1/data/coverage/attribution",
    "/v1/data/coverage/grid", "/v1/data/coverage/gaps",
    "/v1/data/coverage", "/v1/data/freshness", "/v1/indexes/active",
    "/v1/data/raster"]);
  const q = (u) => Object.fromEntries(new URL(u).searchParams);
  assert.deepEqual(q(seen[0]), { zoom: "6", bbox: "5,45,11,48" });
  assert.deepEqual(q(seen[1]), { zoom: "6", limit: "5" });
  assert.deepEqual(q(seen[3]), { bbox: "1,2,3,4", zoom: "4",
                                 family: "routing" });
});

test("region option is forwarded by search, autocomplete, geocode, reverse", async () => {
  const f = makeFetch(() => jsonResponse(200, { results: [] }));
  const mc = client(f);
  await mc.search("tokyo", { region: "jp" });
  await mc.autocomplete("to", { region: "jp", country: "JP" });
  await mc.geocodeForward("tokyo", { region: "jp" });
  await mc.geocodeReverse(35.7, 139.7, { region: "jp" });
  for (const c of f.calls) {
    assert.equal(new URL(c.url).searchParams.get("region"), "jp", c.url);
  }
});

test("region package methods hit the right paths", async () => {
  const seen = [];
  const f = makeFetch((url) => { seen.push(String(url));
    return jsonResponse(200, { regions: [] }); });
  const mc = client(f);
  await mc.regionPackages();
  await mc.regionPackage("ch alps");
  assert.deepEqual(seen.map((u) => new URL(u).pathname),
    ["/v1/data/regions", "/v1/data/regions/ch%20alps"]);
  assert.equal(mc.regionPackagePath("ch"), "/v1/data/regions/ch/package");
});

test("mapMatchQc and isGatewayDraining helpers", () => {
  assert.equal(MeridianClient.mapMatchQc({ qc: { match_fraction: 1 } })
    .match_fraction, 1);
  assert.equal(MeridianClient.mapMatchQc({ matched: 2 }), null);
  assert.equal(MeridianClient.isGatewayDraining(
    new MeridianError(503, "gateway_draining", "draining")), true);
  assert.equal(MeridianClient.isGatewayDraining(
    new MeridianError(500, "boom", "x")), false);
});

test("routeAlternativesSummary helper", () => {
  const s = MeridianClient.routeAlternativesSummary({
    alternatives: [
      { stretch: 1.1, shared_fraction: 0.4 },
      { stretch: 1.3, shared_fraction: 0.6 },
    ],
  });
  assert.equal(s?.alternative_count, 2);
  assert.equal(s?.stretch_min, 1.1);
  assert.equal(s?.diversity_score, 0.5);
  assert.equal(MeridianClient.routeAlternativesSummary({}), null);
});

test("mapMatchSummary counts transition breaks", () => {
  const s = MeridianClient.mapMatchSummary({
    matches: [
      { edge_id: 1, from_node: 0, to_node: 1 },
      { edge_id: 9, from_node: 8, to_node: 9 },
    ],
  });
  assert.equal(s?.edge_transition_break_count, 1);
  assert.equal(s?.matched_count, 2);
  assert.equal(
    MeridianClient.mapMatchSummary({
      qc: { match_fraction: 1, edge_transition_break_count: 0 },
    })?.edge_transition_break_count,
    0,
  );
});

test("geocode hits preserve entity_class and admin names", async () => {
  const hit = {
    entity_id: "e1", public_id: "mer:entity/e1", name: "Utrecht",
    entity_class: "boundary", admin1: "Utrecht", admin2: "Utrecht",
    feature_type: "region", country_code: "NL",
  };
  const f = makeFetch(() => jsonResponse(200, { results: [hit] }));
  const r = await client(f).geocodeForward("Utrecht", { country: "NL" });
  assert.equal(r.results[0].entity_class, "boundary");
  assert.equal(r.results[0].admin1, "Utrecht");
  assert.equal(r.results[0].admin2, "Utrecht");
});

test("geocode hits preserve matched_name object", async () => {
  const hit = {
    entity_id: "e-athens", public_id: "mer:entity/e-athens",
    name: "Athens", country_code: "GR",
    matched_name: { name: "Αθήνα", kind: "alt", lang: "und", script: "grek" },
  };
  const f = makeFetch(() => jsonResponse(200, { results: [hit] }));
  const r = await client(f).geocodeForward("Αθήνα", { country: "GR" });
  assert.equal(r.results[0].name, "Athens");
  assert.equal(r.results[0].matched_name.name, "Αθήνα");
});

test("autocomplete suggestions preserve entity_class and admin1", async () => {
  const f = makeFetch(() => jsonResponse(200, {
    suggestions: [{
      name: "Utrecht", entity_class: "first_order_admin",
      admin1: "Utrecht", country_code: "NL",
    }],
  }));
  const r = await client(f).autocomplete("Utr", { country: "NL",
                                                  proximity: "5.1,52.1" });
  assert.equal(r.suggestions[0].entity_class, "first_order_admin");
  assert.equal(r.suggestions[0].admin1, "Utrecht");
  assert.equal(Object.hasOwn(r.suggestions[0], "admin2"), false);
  assert.ok(String(f.calls[0].url).includes("proximity=5.1%2C52.1"));
});

test("datasets keep independently_verified false when licence is verified", async () => {
  const f = makeFetch(() => jsonResponse(200, {
    datasets: [{
      dataset_id: "pdok-bestuurlijke-gebieden",
      licence: { verification: { status: "verified" } },
      independently_verified: false,
      known_limitations: ["NOT independently reviewed"],
    }],
  }));
  const ds = (await client(f).datasets()).datasets[0];
  assert.equal(ds.licence?.verification?.status, "verified");
  assert.equal(ds.independently_verified, false);
});

test("coverage preserves search scope and dimension states", async () => {
  const f = makeFetch(() => jsonResponse(200, {
    search: { status: "active", documents: 20, scope: "nl", scopes: ["nl"] },
    dimensions: {
      administrative: { state: "api_available", entity_count: 342 },
      streets_and_addresses: { state: "unavailable", address_count: 0 },
      provenance: {
        state: "incomplete",
        published_datasets: 2,
        independently_verified_datasets: 0,
      },
    },
    known_gaps: ["No street-address points published in this stack."],
    freshness: {
      cadence: { status: "aging", datasets: [{ probe: "not_performed" }] },
      snapshots: { status: "unknown", datasets: [] },
    },
  }));
  const cov = await client(f).coverage();
  assert.equal(cov.search?.scope, "nl");
  assert.equal(cov.dimensions?.administrative?.state, "api_available");
  assert.equal(cov.dimensions?.streets_and_addresses?.state, "unavailable");
  assert.equal(cov.dimensions?.provenance?.state, "incomplete");
  assert.equal(cov.dimensions?.provenance?.independently_verified_datasets, 0);
  assert.equal(cov.freshness?.cadence?.status, "aging");
  assert.equal(cov.freshness?.snapshots?.status, "unknown");
});

test("public types declare live geocode, dataset, and coverage fields", async () => {
  const { readFile } = await import("node:fs/promises");
  const src = await readFile(new URL("../src/index.ts", import.meta.url), "utf8");
  for (const field of ["entity_class", "admin1", "admin2",
                       "independently_verified", "dimensions",
                       "streets_and_addresses", "buildings", "AutocompleteResponse",
                       "CoverageFreshness", "independently_verified_datasets",
                       "snapshots", "MatchedName", "matched_name"]) {
    assert.ok(src.includes(field), field);
  }
});

test("api version negotiate helpers", () => {
  const h = acceptHeaders(1);
  assert.equal(h["Accept-Version"], "1");
  const ok = negotiate({
    clientMajor: 1,
    capabilities: { api_versions: [1], version: "1.0.0" },
  });
  assert.equal(ok.ok, true);
  assert.equal(ok.agreedMajor, 1);
  const bad = negotiate({
    clientMajor: 1,
    capabilities: { api_versions: [2] },
  });
  assert.equal(bad.ok, false);
});

test("auth helpers do not invent credentials", () => {
  assert.equal(bearerHeader("mrk_x").Authorization, "Bearer mrk_x");
  const inv = authModeInventory();
  assert.equal(inv.credentialsInvented, false);
  const merged = applyAuthHeaders({ "X-Trace": "1" }, "abc");
  assert.equal(merged.Authorization, "Bearer abc");
  assert.equal(merged["X-Trace"], "1");
});

test("rate limit helpers keep gateway reserve default 1", () => {
  const inv = inventoryClientBudgets();
  assert.equal(inv.gatewayReserveDefault, 1);
  assert.equal(inv.productionReserveMutable, false);
  const plan = planSdkRateLimits({ endpoints: ["search"], multiply: 2 });
  assert.equal(plan.endpointCount, 1);
  assert.equal(plan.endpoints[0].suggestedRps, 10);
  assert.equal(plan.executed, false);
});
