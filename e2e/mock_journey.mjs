// Mock-gateway browser checks for the map shell.
// Does not prove a live Meridian deployment. Run from the repo root:
//   node e2e/mock_journey.mjs
import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { cpSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";

const E2E = dirname(fileURLToPath(import.meta.url));
const ROOT = join(E2E, "..", "renderer");
// The shell uses site-root absolute paths (/app.css, /importmap.json,
// /vendor/earcut.js), so serve a dist-shaped tree — same layout as
// renderer/scripts/build.mjs — not the renderer source root.
const SITE = join(E2E, ".mocksite");
rmSync(SITE, { recursive: true, force: true });
mkdirSync(SITE, { recursive: true });
for (const d of ["src", "vendor"]) {
  cpSync(join(ROOT, d), join(SITE, d), { recursive: true });
}
for (const f of readdirSync(join(ROOT, "public"))) {
  cpSync(join(ROOT, "public", f), join(SITE, f), { recursive: true });
}
// Chromium does not apply the external importmap (/importmap.json) in
// this harness — same reason renderer/visual/scene.html inlines its
// map. Inline it into the served copy so "earcut" resolves.
{
  const mapPath = join(SITE, "importmap.json");
  const map = JSON.parse(readFileSync(mapPath, "utf8"));
  const idxPath = join(SITE, "index.html");
  const html = readFileSync(idxPath, "utf8").replace(
    /<script type="importmap" src="\/importmap\.json"><\/script>/,
    `<script type="importmap">${JSON.stringify(map)}</script>`);
  writeFileSync(idxPath, html);
}
// config.js is generated (gitignored) in real deploys; the mock serves a
// fixed one carrying a dummy key so the share-link check below proves the
// key never leaks into URLs even when one is configured.
writeFileSync(join(SITE, "config.js"),
  'window.MERIDIAN_CONFIG = { apiUrl: "http://127.0.0.1:8800",' +
  ' apiKey: "mrk_d_mockjourney000000000000000000" };\n');
const APP = "http://127.0.0.1:8096/index.html";
const results = [];
function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? " — " + detail : ""}`);
}

const tile = {
  tilesets: [{ tileset_key: "pilot", status: "active", matrix_id: "webmerc" }],
};
const tilejson = {
  tiles: ["http://127.0.0.1:8800/v1/tiles/pilot/{z}/{x}/{y}.mvt"],
  minzoom: 0, maxzoom: 6, bounds: [5, 45, 11, 48],
  vector_layers: [{ id: "city" }],
  matrix: "webmerc",
};
const zurich = {
  name: "Zurich", feature_type: "locality", country_code: "CH",
  admin1: "Zurich", population: 402000, confidence: "high",
  coordinate: { lon: 8.54, lat: 47.37 },
};
let tilesMode = "ok";

function fulfill(route, status, body) {
  return route.fulfill({
    status, contentType: "application/json", body: JSON.stringify(body),
  });
}

const server = spawn("python", ["-m", "http.server", "8096"], { cwd: SITE, stdio: "ignore" });
for (let i = 0; i < 50; i++) {
  try {
    const r = await fetch("http://127.0.0.1:8096/index.html");
    if (r.ok) break;
  } catch { /* not up yet */ }
  await new Promise(r => setTimeout(r, 200));
}

const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});
try {
  // clipboard permissions so the share-link check can read what "Copy map
  // link" actually puts on the clipboard.
  const context = await browser.newContext({
    viewport: { width: 1200, height: 800 },
    permissions: ["clipboard-read", "clipboard-write"],
  });
  const page = await context.newPage();
  await page.route("http://127.0.0.1:8800/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname === "/v1/tiles") {
      return fulfill(route, 200, tilesMode === "empty" ? { tilesets: [] } : tile);
    }
    if (url.pathname.endsWith("/tilejson.json")) return fulfill(route, 200, tilejson);
    if (url.pathname === "/v1/autocomplete") {
      return fulfill(route, 200, { suggestions: [zurich], warnings: [] });
    }
    if (url.pathname === "/v1/geocode/forward") {
      return fulfill(route, 200, { results: [zurich, { ...zurich, name: "Zurichberg" }], warnings: [] });
    }
    if (url.pathname === "/v1/data/coverage") {
      return fulfill(route, 200, {
        vector_tiles: [{ tileset_key: "pilot", min_zoom: 0, max_zoom: 6, tile_count: 12,
          bounds: { west: 5, south: 45, east: 11, north: 48 } }],
        routing: { node_count: 10, edge_count: 12 },
        search: { documents: 3, scope: "ch" },
        raster_tiles: [],
      });
    }
    if (url.pathname === "/v1/routing/route") {
      const body = route.request().postDataJSON();
      return fulfill(route, 200, {
        distance_m: 1200, duration_s: 400, profile: body.profile,
        warnings: ["estimated"],
        legs: [{
          geometry: { coordinates: [[body.coordinates[0][0], body.coordinates[0][1]],
            [body.coordinates[1][0], body.coordinates[1][1]]] },
          maneuvers: [{ instruction: "Head north", distance_to_next_m: 1200,
            coordinate: body.coordinates[1] }],
        }],
        waypoints: [
          { position: body.coordinates[0] },
          { position: body.coordinates[1] },
        ],
        alternatives: [{
          distance_m: 1800, duration_s: 600,
          legs: [{
            geometry: { coordinates: [[body.coordinates[0][0], body.coordinates[0][1]],
              [body.coordinates[1][0] + 0.1, body.coordinates[1][1]]] },
            maneuvers: [{ instruction: "Head east", distance_to_next_m: 1800 }],
          }],
        }],
      });
    }
    if (url.pathname.startsWith("/v1/raster")) return fulfill(route, 200, { tilesets: [] });
    return fulfill(route, 404, { detail: "not mocked" });
  });

  tilesMode = "empty";
  page.on("pageerror", err => console.log("PAGEERROR", String(err)));
  page.on("console", msg => {
    if (msg.type() === "error") console.log("CONSOLE", msg.text());
  });
  await page.goto(APP);
  await page.waitForTimeout(1500);
  console.log("STATUS", await page.locator("#status").textContent());
  await page.fill("#q", "Zurich");
  await page.press("#q", "Enter");
  await page.waitForSelector("#searchresults div");
  check("search works with no tileset",
    (await page.locator("#searchresults div").count()) > 0);

  tilesMode = "ok";
  await page.goto(APP);
  await page.waitForTimeout(800);
  await page.fill("#q", "Zu");
  await page.waitForSelector("#suggest [role=option]");
  await page.press("#q", "ArrowDown");
  await page.press("#q", "Enter");
  const place = await page.locator("#placename").textContent();
  check("suggestion opens a place card", place === "Zurich", place || "");
  await page.click("#saveplace");
  await page.waitForSelector("#savedplaces div");
  check("place can be saved locally",
    (await page.locator("#savedplaces div").count()) === 1);

  await page.click("#setfrom");
  await page.click("#setto");
  await page.click("#routego");
  await page.waitForSelector("#routealts div");
  const before = await page.evaluate(() => window.__meridian.routeOverlayIds.length);
  const primary = await page.locator("#routeinfo").innerText();
  await page.locator("#routealts div").nth(1).click();
  const after = await page.evaluate(() => window.__meridian.routeOverlayIds.length);
  const altText = await page.locator("#routeinfo").innerText();
  check("alternative replaces the route summary", /1\.8 km/.test(altText) && !/1\.2 km/.test(altText),
    altText.slice(0, 80));
  check("alternative does not accumulate overlays", after <= before,
    `${before} -> ${after}; primary ${primary.slice(0, 40)}`);
  await page.click("#saveroute");
  check("route can be saved", (await page.locator("#savedroutes div").count()) === 1);
  const cov = await page.locator("#coverage").innerText();
  check("coverage does not claim the whole world", /not complete world coverage/i.test(cov), cov.slice(0, 80));
  // Honest-coverage: the mocked route carries warnings:["estimated"] and
  // the shell must surface them next to the summary, not swallow them.
  const routeInfo = await page.locator("#routeinfo").innerText();
  check("route warnings are shown", /estimated/.test(routeInfo),
    routeInfo.slice(0, 80));
  // Honest-coverage: share links carry view state only — never the
  // configured API key (config.js above sets a dummy mrk_ key).
  await page.click("#share");
  await page.waitForTimeout(300);
  const clip = await page.evaluate(() => navigator.clipboard.readText());
  check("share link contains no API key",
    /mrk_|api_?key/i.test(clip) === false && /[?&]lon=/.test(clip),
    clip.slice(0, 120));

  await page.setViewportSize({ width: 390, height: 700 });
  const overflow = await page.evaluate(() =>
    document.documentElement.scrollWidth <= window.innerWidth + 1);
  check("narrow layout does not overflow sideways", overflow);
} catch (err) {
  check("mock journey", false, String(err));
} finally {
  await browser.close();
  server.kill();
  // Windows: the killed server may still hold SITE as its cwd — the
  // directory is gitignored, so a failed cleanup is harmless.
  try { rmSync(SITE, { recursive: true, force: true }); } catch { /* ignore */ }
}

const failed = results.filter(r => !r.ok);
process.exit(failed.length ? 1 : 0);
