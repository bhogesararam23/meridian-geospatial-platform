// Browser visual + label regression for the Meridian renderer (GEO-0011 M9-F).
// Real Chromium (SwiftShader WebGL2), the real Engine, a committed real-
// coordinate fixture (fixtures/scene.pmtiles). No gateway needed.
//
//   node visual/run.mjs            # check against goldens
//   node visual/run.mjs --update   # (re)write goldens — review the diff!
//
// Geometry is compared pixel-wise against a committed PNG (tolerant of
// SwiftShader noise). Label TEXT pixels depend on the host's fonts, so labels
// are verified by invariants (no overlap, priority wins, glyphs present), never
// by a pixel golden. Not run in CI (needs a browser) — see the docs.
import http from "node:http";
import { createRequire } from "node:module";
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync, createReadStream } from "node:fs";
import { dirname, join, extname } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const UPDATE = process.argv.includes("--update");
const OUT = join(HERE, "out"); mkdirSync(OUT, { recursive: true });
const GOLD = join(HERE, "golden"); mkdirSync(GOLD, { recursive: true });

// The fixture is generated (and *.pmtiles is gitignored): build it if absent and
// require the committed hash, so the golden PNG is tied to the exact scene.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
const FIX = join(ROOT, "fixtures", "scene.pmtiles");
if (!existsSync(FIX)) {
  const py = process.env.PYTHON ?? "python3";
  const r = spawnSync(py, [join(ROOT, "fixtures", "make_scene_pmtiles.py")], { stdio: "inherit" });
  if (r.status !== 0) { console.error("cannot build fixtures/scene.pmtiles (needs: pip install pmtiles mapbox-vector-tile shapely; set PYTHON=...)"); process.exit(2); }
}
const want = readFileSync(join(ROOT, "fixtures", "scene.pmtiles.sha256"), "utf8").trim();
const got = createHash("sha256").update(readFileSync(FIX)).digest("hex");
if (want !== got) {
  console.error(`fixtures/scene.pmtiles sha256 ${got} != committed ${want}\n` +
                "the generator output changed (library versions?) — review, then update scene.pmtiles.sha256 and the golden");
  process.exit(2);
}

const MIME = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript",
               ".pmtiles": "application/octet-stream", ".png": "image/png" };
function resolvePath(url) {
  const p = decodeURIComponent(new URL(url, "http://x").pathname);
  if (p.includes("..")) return null;
  if (p === "/scene.html") return join(HERE, "scene.html");
  for (const d of ["src", "vendor", "fixtures"]) if (p.startsWith(`/${d}/`)) return join(ROOT, p);
  return null;
}
const server = http.createServer((req, res) => {
  const f = resolvePath(req.url);
  if (!f || !existsSync(f)) { res.writeHead(404); return res.end(); }
  const size = statSync(f).size;
  const m = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range ?? "");
  const h = { "Content-Type": MIME[extname(f)] ?? "application/octet-stream", "Accept-Ranges": "bytes" };
  if (m) {
    const a = +m[1], b = m[2] ? Math.min(+m[2], size - 1) : size - 1;
    res.writeHead(206, { ...h, "Content-Range": `bytes ${a}-${b}/${size}`, "Content-Length": b - a + 1 });
    createReadStream(f, { start: a, end: b }).pipe(res);
  } else {
    res.writeHead(200, { ...h, "Content-Length": size });
    createReadStream(f).pipe(res);
  }
});
await new Promise(r => server.listen(0, "127.0.0.1", r));
const BASE = `http://127.0.0.1:${server.address().port}`;

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? " — " + detail : ""}`);
};

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
async function open(view, labels, extra = "") {
  const page = await browser.newPage({ viewport: { width: 1000, height: 600 }, deviceScaleFactor: 1 });
  const errs = [];
  page.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
  page.on("pageerror", e => errs.push(String(e)));
  await page.goto(`${BASE}/scene.html?view=${view}&labels=${labels ? 1 : 0}${extra}`);
  await page.waitForFunction(() => window.__ready === true, null, { timeout: 60000 });
  return { page, errs };
}

// ---------------- alps view, geometry only: pixel golden ----------------
{
  const { page, errs } = await open("alps", false);
  const png = await page.locator("#map").screenshot();
  writeFileSync(join(OUT, "alps-geometry.png"), png);
  var geometryPng = png;
  const gpath = join(GOLD, "alps-geometry.png");
  if (UPDATE || !existsSync(gpath)) { writeFileSync(gpath, png); console.log("NOTE  wrote golden", gpath); }
  const diff = await page.evaluate(async ([a, b]) => {
    const load = async (b64) => {
      const bmp = await createImageBitmap(await (await fetch(`data:image/png;base64,${b64}`)).blob());
      const c = new OffscreenCanvas(bmp.width, bmp.height).getContext("2d");
      c.drawImage(bmp, 0, 0);
      return c.getImageData(0, 0, bmp.width, bmp.height);
    };
    const A = await load(a), B = await load(b);
    if (A.width !== B.width || A.height !== B.height) return { size: false };
    let bad = 0, max = 0;
    for (let i = 0; i < A.data.length; i += 4) {
      const d = Math.max(Math.abs(A.data[i] - B.data[i]), Math.abs(A.data[i + 1] - B.data[i + 1]), Math.abs(A.data[i + 2] - B.data[i + 2]));
      if (d > 8) bad++;
      if (d > max) max = d;
    }
    // non-background pixels prove the scene is not blank
    let ink = 0;
    for (let i = 0; i < A.data.length; i += 4) if (A.data[i] !== 16 || A.data[i + 1] !== 24) ink++;
    return { size: true, bad, max, total: A.width * A.height, ink };
  }, [png.toString("base64"), readFileSync(gpath).toString("base64")]);
  check("geometry golden: scene is not blank", diff.ink > 5000, `${diff.ink} non-background px`);
  // SwiftShader output was bit-identical across runs here (max delta 0); 25 px
  // of slack absorbs driver noise but still catches a 1.5 px road-width change (~200 px)
  check("geometry golden: matches committed PNG (<= 25 px differ by > 8)",
        diff.size && diff.bad <= 25, `${diff.bad}/${diff.total} differ, max channel delta ${diff.max}`);
  const layers = await page.evaluate(async () => {
    const r = window.__meridian.renderer;
    const shot = () => { r.render(); const c = document.getElementById("map"); const o = document.createElement("canvas");
      o.width = c.width; o.height = c.height; const x = o.getContext("2d"); x.drawImage(c, 0, 0); return x.getImageData(0, 0, o.width, o.height).data; };
    const diff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 30) n++; return n; };
    const base = shot(), out = {};
    for (const id of ["regions-fill", "regions-line", "roads", "places-pts"]) {
      r.setLayerVisible(id, false); out[id] = diff(base, shot()); r.setLayerVisible(id, true);
    }
    return out;
  });
  console.log("INFO  pixels contributed per layer:", JSON.stringify(layers));
  check("every drawing layer contributes pixels (fill, road line, points)",
        layers["regions-fill"] > 1000 && layers.roads > 100 && layers["places-pts"] > 100, JSON.stringify(layers));
  check("a LINE layer over POLYGON features draws nothing (deliberate guard, GEO-0006 review #1)",
        layers["regions-line"] === 0, `${layers["regions-line"]} px`);
  check("geometry: no console/page errors", errs.length === 0, errs.slice(0, 2).join(" | "));
  await page.close();
}

// ---------------- alps view, labels on ----------------
{
  const { page, errs } = await open("alps", true);
  const info = await page.evaluate(() => {
    const r = window.__meridian.renderer;
    const placed = r._lastPlacedLabels, cand = r._lastCandidates;
    const w = 1000, h = 600, ppu = 256 * 2 ** r.zoom;
    const box = (c) => {
      const m = r._measureLabel(c.text, c.sizePx);
      const sx = (c.ux - r.center[0]) * ppu + w / 2, sy = (c.uy - r.center[1]) * ppu + h / 2;
      return [sx - m.w / 2, sy - m.h / 2, sx + m.w / 2, sy + m.h / 2];
    };
    const ov = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
    const placedNames = new Set(placed.map(p => p.text));
    let overlaps = 0;
    for (let i = 0; i < placed.length; i++) for (let j = i + 1; j < placed.length; j++)
      if (ov(placed[i].box, placed[j].box)) overlaps++;
    const dropped = cand.filter(c => !placedNames.has(c.text));
    const placedC = cand.filter(c => placedNames.has(c.text));
    const violations = [];
    for (const d of dropped) {
      const db = box(d);
      const blocker = placedC.find(p => p.order <= d.order && ov(box(p), db) &&
        (p.priority > d.priority || (p.priority === d.priority && p.sizePx >= d.sizePx)));
      if (!blocker) violations.push(d.text);
    }
    return { candidates: cand.length, placed: placed.length, placedNames: [...placedNames],
             droppedNames: dropped.map(d => d.text), overlaps, violations,
             tiles: r.tiles.size };
  });
  check("alps: tiles decoded and labels placed", info.tiles > 0 && info.placed > 0, `tiles ${info.tiles}, ${info.placed}/${info.candidates} labels placed`);
  check("alps: no two placed labels overlap", info.overlaps === 0, `${info.overlaps} overlapping pairs`);
  check("alps: every dropped label is blocked by a placed label of >= priority",
        info.violations.length === 0, info.violations.join(", "));
  check("alps: Zürich (402k) is placed", info.placedNames.includes("Zürich"));
  check("alps: Dübendorf (28k, ~4 px from Zürich) is dropped in its favour",
        info.droppedNames.includes("Dübendorf") && !info.placedNames.includes("Dübendorf"));
  check("alps: the largest nearby place wins its cluster (Milano 1.37M placed)", info.placedNames.includes("Milano"));
  const png = await page.locator("#map").screenshot();
  writeFileSync(join(OUT, "alps-labels.png"), png);
  // text pixels really reached the canvas: the labels-on render must differ from
  // the labels-off render around Zürich, and only inside label boxes' vicinity
  const ink = await page.evaluate(async ([on, off]) => {
    const load = async (b64) => {
      const bmp = await createImageBitmap(await (await fetch(`data:image/png;base64,${b64}`)).blob());
      const c = new OffscreenCanvas(bmp.width, bmp.height).getContext("2d");
      c.drawImage(bmp, 0, 0);
      return c.getImageData(0, 0, bmp.width, bmp.height);
    };
    const A = await load(on), B = await load(off);
    const r = window.__meridian.renderer, ppu = 256 * 2 ** r.zoom;
    const ux = (8.5417 + 180) / 360, lat = 47.3769 * Math.PI / 180;
    const uy = (1 - Math.log(Math.tan(lat) + 1 / Math.cos(lat)) / Math.PI) / 2;
    const sx = Math.round((ux - r.center[0]) * ppu + 500), sy = Math.round((uy - r.center[1]) * ppu + 300);
    let changed = 0;
    for (let y = sy - 14; y < sy + 14; y++) for (let x = sx - 40; x < sx + 40; x++) {
      const i = (y * A.width + x) * 4;
      if (Math.abs(A.data[i] - B.data[i]) + Math.abs(A.data[i + 1] - B.data[i + 1]) + Math.abs(A.data[i + 2] - B.data[i + 2]) > 60) changed++;
    }
    return { sx, sy, changed };
  }, [png.toString("base64"), geometryPng.toString("base64")]);
  check("alps: label text pixels are drawn at Zürich (labels-on differs from labels-off)",
        ink.changed >= 30, `${ink.changed} changed px around (${ink.sx},${ink.sy})`);
  check("alps: no console/page errors", errs.length === 0, errs.slice(0, 2).join(" | "));
  await page.close();
}

// ---------------- dense view: more labels than the cache holds ----------------
{
  const { page, errs } = await open("alps", false);
  const dense = await page.evaluate(() => {
    const r = window.__meridian.renderer, gl = r.gl, c = document.getElementById("map");
    const shot = () => { r.render(); const o = document.createElement("canvas"); o.width = 90; o.height = 30;
      const x = o.getContext("2d"); x.drawImage(c, 0, 0, 90, 30, 0, 0, 90, 30); return x.getImageData(0, 0, 90, 30).data; };
    const ppu = 256 * 2 ** r.zoom;
    const at = (sx, sy) => { const ux = (sx - 500) / ppu + r.center[0], uy = (sy - 300) / ppu + r.center[1];
      return [ux * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * uy))) * 180 / Math.PI]; };
    const put = (sx, sy, text) => r.addOverlay({ kind: "symbol", coordinate: at(sx, sy), text, paint: { sizePx: 12 } });
    put(45, 15, "Zermatt");
    const alone = shot();
    for (let i = 0; i < 400; i++) put(30 + (i % 25) * 39, 60 + Math.floor(i / 25) * 33, `p${i}`);
    while (gl.getError()) { /* clear */ }
    const crowded = shot();
    let changed = 0;
    for (let i = 0; i < alone.length; i++) if (alone[i] !== crowded[i]) changed++;
    return { changed, glError: gl.getError(), runs: r._labelRuns.length,
             dead: r._labelRuns.filter(l => !gl.isTexture(l.tex)).length };
  });
  check("dense: 401 labels are drawn, each with its own live texture",
        dense.runs === 401 && dense.dead === 0 && dense.glError === 0, JSON.stringify(dense));
  check("dense: the first label looks the same as when it is alone", dense.changed === 0, `${dense.changed} channel values changed`);
  check("dense: no console/page errors", errs.length === 0, errs.slice(0, 2).join(" | "));
  await page.close();
}

// ---------------- built geometry is reused, and idle frames are skipped ----------------
{
  const { page, errs } = await open("alps", true);
  const got = await page.evaluate(() => {
    const r = window.__meridian.renderer, gl = r.gl, c = document.getElementById("map");
    let draws = 0, built = 0;
    const render = r.render.bind(r), emit = r._emitFeature.bind(r);
    r.render = () => { draws++; return render(); };
    r._emitFeature = (...a) => { built++; return emit(...a); };
    const pixels = () => { const o = document.createElement("canvas"); o.width = c.width; o.height = c.height;
      const x = o.getContext("2d"); x.drawImage(c, 0, 0); return x.getImageData(0, 0, o.width, o.height).data; };
    const differ = (a, b) => { let n = 0; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) n++; return n; };
    const step = (act) => { draws = built = 0; act?.(); r.renderIfNeeded(); return [draws, built > 0]; };
    // the same view drawn from nothing: every chunk rebuilt
    const fresh = () => { for (const k of [...r._chunks.keys()]) r._dropChunk(k); render(); return pixels(); };
    const [lon0, lat0] = [r.center[0] * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * r.center[1]))) * 180 / Math.PI];
    const zoom0 = r.zoom, out = {};
    step();
    const first = pixels();
    out.idle = step();
    out.idlePixels = differ(first, pixels());
    out.pan = step(() => r.setCenter(lon0 + 0.02, lat0));
    const panned = pixels();
    out.panPixels = differ(panned, fresh());
    out.zoom = step(() => r.setZoom(zoom0 + 0.25));
    const zoomed = pixels();
    out.zoomPixels = differ(zoomed, fresh());
    out.staleChunks = [...r._chunks.keys()].filter(k => k.zoom !== r.zoom || k.dpr !== r._dpr).length;
    out.hide = step(() => r.setLayerVisible("roads", false));
    out.show = step(() => r.setLayerVisible("roads", true));
    let id; out.overlay = step(() => { id = r.addOverlay({ kind: "symbol", coordinate: [lon0, lat0], text: "Here", paint: { sizePx: 12 } }); });
    out.unoverlay = step(() => r.removeOverlay(id));
    const before = pixels();
    out.resize = step(() => r.resize(c.width, c.height, 1));
    out.resizePixels = differ(before, pixels());
    // half the pixel density and one zoom closer: the same pixels per unit
    const z = r.zoom;
    r.resize(c.width, c.height, 2); r.renderIfNeeded();
    out.density = step(() => { r.resize(c.width, c.height, 1); r.setZoom(z + 1); });
    out.densityPixels = differ(pixels(), fresh());
    const bufs = [...r._chunks.keys()].filter(k => k.buf).map(k => k.buf);
    for (const ck of [...r.tiles.keys()]) r._dropTile(ck);
    out.buffers = bufs.length; out.leaked = bufs.filter(b => gl.isBuffer(b)).length + r._chunks.size;
    out.glError = gl.getError();
    return out;
  });
  const is = (v, draws, built) => v[0] === draws && v[1] === built;
  check("reuse: an unchanged view is not drawn again", is(got.idle, 0, false) && got.idlePixels === 0, JSON.stringify(got.idle));
  check("reuse: a small pan draws without rebuilding, and matches a full rebuild",
        is(got.pan, 1, false) && got.panPixels === 0, `${JSON.stringify(got.pan)}, ${got.panPixels} values differ`);
  check("reuse: a zoom rebuilds, matches a full rebuild, and frees the old scale",
        is(got.zoom, 1, true) && got.zoomPixels === 0 && got.staleChunks === 0, `${JSON.stringify(got.zoom)}, ${got.zoomPixels} differ, ${got.staleChunks} stale`);
  check("reuse: layer and overlay changes are drawn",
        [got.hide, got.show, got.overlay, got.unoverlay].every(v => v[0] === 1), JSON.stringify([got.hide, got.show, got.overlay, got.unoverlay]));
  check("reuse: a resize to the same size redraws the cleared canvas", got.resize[0] === 1 && got.resizePixels === 0, `${got.resizePixels} values differ`);
  check("reuse: a new pixel density rebuilds even at the same pixels per unit",
        is(got.density, 1, true) && got.densityPixels === 0, `${JSON.stringify(got.density)}, ${got.densityPixels} values differ`);
  check("reuse: dropping the tiles frees their buffers", got.buffers > 0 && got.leaked === 0 && got.glError === 0, `${got.buffers} buffers, ${got.leaked} leaked`);
  check("reuse: no console/page errors", errs.length === 0, errs.slice(0, 2).join(" | "));
  await page.close();
}

// ---------------- world view: multi-script label coverage ----------------
{
  const { page, errs } = await open("world", true, "&overlap=1");
  const cov = await page.evaluate(() => {
    const r = window.__meridian.renderer;
    const per = r._lastPlacedLabels.map(p => ({ text: p.text, missing: r._glyphs().check(p.text).missing.length }));
    return { rendered: r.textCoverage(), missing: r.textMissing(), per,
             probeNotdef: r._glyphs().check("\u{10FFFF}").missing.length,
             probeAscii: r._glyphs().check("Zurich").missing.length };
  });
  console.log("INFO  scripts rendered:", cov.rendered.join(","), "| missing glyphs:", cov.missing.join(",") || "none");
  console.log("INFO  labels:", cov.per.map(p => `${p.text}${p.missing ? "(TOFU)" : ""}`).join(" "));
  check("world: all 37 scene places are labelled when overlap is allowed", cov.per.length === 37, `${cov.per.length}/37`);
  check("glyph checker flags a non-existent code point and passes ASCII", cov.probeNotdef === 1 && cov.probeAscii === 0);
  // DejaVu covers these in the reference environment; others are reported, not asserted
  for (const s of ["latin", "greek", "cyrillic", "hebrew", "arabic"])
    check(`world: ${s} labels render with real glyphs`, cov.rendered.includes(s) && !cov.missing.includes(s));
  // tofu is DISCLOSED, not counted as coverage: draw a label no font can render
  const tofu = await page.evaluate(() => {
    const r = window.__meridian.renderer;
    const before = r.textMissing().length;
    r.addOverlay({ kind: "symbol", coordinate: [0, 0], text: "\u{10FFFF}\u{10FFFE}", paint: { sizePx: 14 } });
    r.setCenter(0, 0); r.setZoom(3); r.render();
    return { before, after: r.textMissing(), covered: r.textCoverage() };
  });
  check("tofu labels are reported in textMissing()", tofu.before === 0 && tofu.after.length > 0, `before ${tofu.before}, after [${tofu.after}]`);
  writeFileSync(join(OUT, "scripts.json"), JSON.stringify(cov, null, 1));
  writeFileSync(join(OUT, "world-labels.png"), await page.locator("#map").screenshot());
  check("world: no console/page errors", errs.length === 0, errs.slice(0, 2).join(" | "));
  await page.close();
}

await browser.close();
server.close();
const failed = results.filter(r => !r.ok);
writeFileSync(join(OUT, "results.json"), JSON.stringify(results, null, 1));
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
