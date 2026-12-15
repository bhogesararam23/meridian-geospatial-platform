// Meridian browser E2E — real Chromium, real gateway, real services.
// Run:  node e2e/run.mjs   (expects app on :8090, gateway on :8800)
// Artifacts (screenshots) -> e2e/artifacts/ (gitignored).
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const APP = process.env.E2E_APP ?? "http://127.0.0.1:8090";
const API = process.env.E2E_API ?? "http://127.0.0.1:8800";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
const OUT = join(dirname(fileURLToPath(import.meta.url)), "artifacts");
mkdirSync(OUT, { recursive: true });

const results = [];
function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? " — " + detail : ""}`);
}

const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});

async function newPage(viewport) {
  const page = await browser.newPage({ viewport });
  const net = { hosts: new Set(), api: [], consoleErrors: [], pageErrors: [] };
  page.on("console", m => {
    if (m.type() === "error") net.consoleErrors.push(m.text());
  });
  page.on("pageerror", e => net.pageErrors.push(String(e)));
  page.on("request", r => {
    try { net.hosts.add(new URL(r.url()).host); } catch {}
    if (r.url().includes(":8800/v1/")) net.api.push(r.url());
  });
  page.on("response", r => {
    if (r.url().includes(":8800/v1/")) {
      net.api.push(`${r.status()} ${r.url()}`);
    }
  });
  return { page, net };
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

// Mirrors deploy/nginx.conf map default for index.html (#20).
const MERIDIAN_CSP =
  "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; " +
  "script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; " +
  "font-src 'self'; worker-src 'self'; form-action 'self'";

async function armDeployCsp(page) {
  await page.addInitScript(() => {
    globalThis.__meridianCspViolations = [];
    document.addEventListener("securitypolicyviolation", (e) => {
      globalThis.__meridianCspViolations.push(
        `${e.violatedDirective}: ${e.blockedURI || e.sourceFile || ""}`);
    });
  });
  await page.route("**/*", async (route) => {
    const req = route.request();
    if (req.resourceType() !== "document") {
      await route.continue();
      return;
    }
    const resp = await route.fetch();
    const headers = { ...resp.headers(), "content-security-policy": MERIDIAN_CSP };
    await route.fulfill({
      status: resp.status(),
      headers,
      body: await resp.body(),
    });
  });
}

// The pilot archive covers z0-8 (GEO-0011/A fixed the assembly bug
// that shipped z8-only). World-view checks run at the app's initial
// zoom; detail checks use the Swiss pilot AOI at z>=8.
async function waitBoot(page) {
  for (let i = 0; i < 80; i++) {
    const ok = await page.evaluate(() =>
      !!window.__meridian?.renderer);
    if (ok) return true;
    await sleep(250);
  }
  return false;
}
async function zoomToSwiss(page, z = 9) {
  await page.evaluate(zz => {
    const r = window.__meridian.renderer;
    r.setCenter(8.54, 47.37); r.setZoom(zz);
  }, z);
}
async function waitTiles(page, re = /tiles [1-9]/) {
  for (let i = 0; i < 60; i++) {
    const d = await page.evaluate(() =>
      document.getElementById("diag")?.textContent ?? "");
    if (re.test(d)) return d;
    await sleep(500);
  }
  return await page.evaluate(() =>
    document.getElementById("diag")?.textContent ?? "");
}
// SwiftShader decode of the multi-zoom archive saturates the page's
// main thread for tens of seconds; DOM updates (e.g. search results)
// starve until decoding drains. Wait for the cumulative decode-ms
// counter in #diag to stop growing before UI interaction.
async function waitDecodeIdle(page) {
  let prev = -1, stable = 0, last = "";
  for (let i = 0; i < 160; i++) {
    last = await page.evaluate(() =>
      document.getElementById("diag")?.textContent ?? "");
    const m = last.match(/decode (\d+)/);
    const dec = m ? +m[1] : 0;
    if (dec === prev) { if (++stable >= 5) return last; }
    else { stable = 0; prev = dec; }
    await sleep(500);
  }
  return last;
}

// ---------- desktop ----------
{
  const { page, net } = await newPage({ width: 1400, height: 900 });
  await armDeployCsp(page);
  await page.goto(`${APP}/index.html`, { waitUntil: "load" });
  check("app loads", await page.title() !== "");
  check("renderer boots", await waitBoot(page));

  // GEO-0011/A: archive now contains z0-8 — vector tiles must render
  // at the initial world view (zoom ~4) without any navigation.
  const diagWorld = await waitTiles(page);
  check("vector tiles render at world zoom",
        /tiles [1-9]/.test(diagWorld), diagWorld);

  // search first (world view), then jump to pilot coverage — wait for
  // tile decode to drain or the results DOM starves on SwiftShader.
  await waitDecodeIdle(page);
  await page.fill("#q", "zurich");
  await page.press("#q", "Enter");
  await page.waitForSelector("#searchresults div", { timeout: 15000 });
  const nres = await page.locator("#searchresults div").count();
  check("search returns results", nres > 0, `${nres} hits`);
  await page.locator("#searchresults div").first()
    .dispatchEvent("click");
  await sleep(800);
  const zAfterSearch = await page.evaluate(
    () => window.__meridian?.renderer?.zoom ?? 0);
  check("search result moves/zooms map", zAfterSearch >= 8,
        `zoom ${zAfterSearch}`);

  const diag = await waitTiles(page);
  check("vector tiles render", /tiles [1-9]/.test(diag), diag);
  check("WebGL render loop running", diag.includes("frame"), diag);

  const pmtiles = net.api.filter(u => u.includes("archive.pmtiles"));
  check("pmtiles archive fetched via gateway",
        pmtiles.length > 0, `${pmtiles.length} reqs`);

  // raster + DEM: centre on pilot AOI (8.05-8.55E, 46.35-46.75N)
  await page.evaluate(() => {
    const r = window.__meridian.renderer;
    r.setCenter(8.3, 46.55); r.setZoom(11);
  });
  // net.api holds both bare request URLs and "<status> <url>" response
  // entries; edge tiles outside the pilot extent legitimately 404.
  // Poll: raster decode is CPU-heavy under swiftshader and 200s for
  // in-extent tiles arrive after the initial wave of edge 404s.
  const rasterStat = () => {
    const resp = net.api.filter(u => /^\d{3} /.test(u) &&
      /raster\/tilesets\/[^/]+\/\d+\/\d+\/\d+\.(png|webp|terrarium)/
        .test(u));
    return {
      ok: resp.filter(u => u.startsWith("200")).length,
      bad: resp.filter(u => !u.startsWith("200") &&
                          !u.startsWith("404")).length,
      total: resp.length,
    };
  };
  let rs = { ok: 0, bad: 0, total: 0 };
  for (let i = 0; i < 40; i++) {
    rs = rasterStat();
    if (rs.ok > 0 || rs.bad > 0) break;
    await sleep(1000);
  }
  check("raster tile responses ok",
        rs.ok > 0 && rs.bad === 0,
        `${rs.ok} ok, ${rs.total - rs.ok} edge-404, ${rs.bad} errors`);

  // hillshade/terrain: engine derives hillshade from dem tiles —
  // terrarium decode is CPU-heavy under swiftshader; poll for it.
  let demReady = -1;
  for (let i = 0; i < 60; i++) {
    demReady = await page.evaluate(() => {
      const t = window.__meridian?.renderer?.tiles;
      if (!t) return -1;
      let n = 0;
      for (const v of t.values()) if (v.kind === "dem") n++;
      return n;
    });
    if (demReady > 0) break;
    await sleep(1000);
  }
  check("DEM elevation decoded for hillshade", demReady > 0,
        `${demReady} dem tiles`);

  // routing through gateway (Delaware pilot coords)
  const routeResp = await page.evaluate(async () => {
    const r = await fetch("http://127.0.0.1:8800/v1/routing/route", {
      method: "POST",
      headers: { "Content-Type": "application/json",
                 "Authorization": "Bearer " +
                   window.MERIDIAN_CONFIG.apiKey },
      body: JSON.stringify({
        coordinates: [[-75.55, 39.74], [-75.52, 39.75]],
        profile: "car", objective: "fastest" }),
    });
    return { status: r.status, body: await r.json().catch(() => null) };
  });
  check("routing API via gateway", routeResp.status === 200 &&
        routeResp.body, `HTTP ${routeResp.status}`);

  // layer visibility controls exist
  const layers = await page.locator("#layers li").count();
  check("layer list populated", layers > 0, `${layers} layers`);

  // zoom/pan smoke: wheel + drag change zoom/center
  const c0 = await page.evaluate(() =>
    [...window.__meridian.renderer.center]);
  await page.mouse.move(700, 450);
  await page.mouse.wheel(0, -400);
  await sleep(600);
  const z2 = await page.evaluate(() => window.__meridian.renderer.zoom);
  check("wheel zoom works", z2 !== zAfterSearch,
        `zoom now ${z2?.toFixed?.(2)}`);

  // resize
  await page.setViewportSize({ width: 900, height: 700 });
  await sleep(400);
  const diag2 = await page.evaluate(() =>
    document.getElementById("diag")?.textContent ?? "");
  check("resize keeps render loop", diag2.includes("frame"), diag2);

  // no third-party hosts
  const third = [...net.hosts].filter(h =>
    !h.startsWith("127.0.0.1") && !h.startsWith("localhost"));
  check("no third-party requests", third.length === 0,
        third.join(",") || "none");

  const cspViolations = await page.evaluate(
    () => globalThis.__meridianCspViolations ?? []);
  // Local E2E calls the gateway on :8800 while the app is on :8090; production
  // uses same-origin /v1/*. Assert renderer shell compliance (no inline
  // script/style) — not connect-src in this harness.
  const shellCsp = cspViolations.filter(v =>
    /^(script-src|style-src|default-src)\b/.test(v));
  check("no renderer shell CSP violations", shellCsp.length === 0,
        shellCsp.slice(0, 2).join(" | "));

  // console/page errors (filter benign)
  // raster edge tiles outside the pilot extent legitimately 404 —
  // those surface as resource-load console errors, not app errors.
  const errs = [...net.consoleErrors, ...net.pageErrors]
    .filter(e => !/favicon|net::|Deprecation|status of 404/i.test(e));
  check("no unhandled app errors", errs.length === 0,
        errs.slice(0, 2).join(" | "));

  await page.screenshot({ path: join(OUT, "desktop.png"), fullPage: false });
  await page.close();
}

// ---------- raster outage resilience ----------
{
  const { page, net } = await newPage({ width: 1200, height: 800 });
  await page.route("**/v1/raster/tilesets/*/*/*.png", r => r.abort());
  await page.route("**/v1/raster/tilesets/*/*/*.terrarium", r => r.abort());
  await page.goto(`${APP}/index.html`, { waitUntil: "load" });
  await waitBoot(page);
  await zoomToSwiss(page);
  const diag = await waitTiles(page);
  check("vector renders when raster API fails", /tiles [1-9]/.test(diag), diag);
  await page.screenshot({ path: join(OUT, "raster-down.png") });
  await page.close();
}

// ---------- mobile viewport ----------
{
  const { page, net } = await newPage({ width: 390, height: 844 });
  await page.goto(`${APP}/index.html`, { waitUntil: "load" });
  await waitBoot(page);
  await zoomToSwiss(page);
  const diag = await waitTiles(page);
  check("mobile viewport renders", /tiles [1-9]/.test(diag), diag);
  await page.screenshot({ path: join(OUT, "mobile.png") });
  await page.close();
}

await browser.close();
const fails = results.filter(r => !r.ok);
console.log(`\n${results.length - fails.length}/${results.length} checks passed`);
process.exit(fails.length ? 1 : 0);
