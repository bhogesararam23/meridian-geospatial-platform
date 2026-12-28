// Meridian renderer demo app — wires Renderer to DOM, tile server,
// layer toggles, diagnostics, and feature inspection.
//
// GEO-0010: all data calls go through the public API gateway — one
// origin, one auth boundary. Runtime config:
//   window.MERIDIAN_CONFIG = {
//     apiUrl:  "https://maps.example.com",   // gateway origin ("" = same origin)
//     apiKey:  "mrk_d_...",                  // optional restricted browser key
//     style:   "meridian-dark",              // default basemap style id
//     tileset: "rel-m5-pilot-01-webmerc",    // optional pinned tileset
//     raster:  "all" | "key1,key2",          // optional raster selection
//   }
// Legacy per-service overrides still honoured for dev:
//   MERIDIAN_API_URL (origin override; apiKey only via config/global —
//   never in URLs).

import { Renderer } from "./engine.js";
import { validateStyle } from "./style.js";
import { lonLatToUnit, unitToLonLat } from "./mercator.js";
import {
  formatPlace, formatSearchHit, suggestionText, describeCoverage, rememberSearch,
  summarizeCells, openingView,
} from "./place.js";
import {
  loadStore, savePlace, saveRoute, removePlace, removeRoute, clearKind,
  parseShare, shareQuery, dragIsClick, isCurrent, STORAGE_KEY,
} from "./session.js";

const CFG = window.MERIDIAN_CONFIG || {};
const API = (CFG.apiUrl ?? window.MERIDIAN_API_URL ?? "")
  .replace(/\/+$/, "") || "http://127.0.0.1:8800";
const API_KEY = CFG.apiKey ?? window.MERIDIAN_API_KEY ?? "";
// Measured live NL: an 8 s abort fired while gateway geocode was still
// in flight; the search process later returned 200 for the same query.
const SEARCH_TIMEOUT_MS = 20000;

function apiHeaders(extra = {}) {
  const h = { ...extra };
  if (API_KEY) h["Authorization"] = `Bearer ${API_KEY}`;
  return h;
}

// fetch used for ALL data paths (search, routing, pmtiles ranges,
// raster/dem tile images) — injects the browser key when configured.
async function apiFetch(url, init = {}) {
  const headers = apiHeaders(
    init.headers instanceof Headers ? Object.fromEntries(init.headers)
      : (init.headers || {}));
  return fetch(url, { ...init, headers });
}

const state = {
  tileset: null,
  renderer: null,
  layerVisibility: {},
  routeFrom: null,     // {lon, lat, name}
  routeTo: null,
  routeOverlayIds: [],
  selected: null,
  alternatives: [],
  coverage: null,
  dataExtents: {},
};

// Debug/E2E handle — read-only-ish access to app state for tests and
// browser consoles. Not part of the public API.
window.__meridian = state;

async function api(path) {
  const r = await apiFetch(API + path, { signal: AbortSignal.timeout(8000) });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

function el(id) { return document.getElementById(id); }

function buildStyle(tilesetKey, meta, rasterTilesets = []) {
  const layers = [];
  const rasterSources = {};
  const params = new URLSearchParams(location.search);
  const rasterSel = params.get("raster");   // comma keys or "all"/absent
  const wanted = rasterSel ? rasterSel.split(",")
    : rasterTilesets.map(t => t.tileset_key);
  for (const rt of rasterTilesets) {
    if (!wanted.includes(rt.tileset_key) && rasterSel !== "all") continue;
    const fmt = (rt.config?.format === "terrarium") ? "terrarium" : "png";
    const sname = `raster-${rt.tileset_key.replace(/[^A-Za-z0-9_-]/g, "_")}`;
    rasterSources[sname] = {
      type: fmt === "terrarium" ? "dem" : "raster",
      tiles: [`${API}/v1/raster/tilesets/${rt.tileset_key}` +
              `/{z}/{x}/{y}.${fmt}`],
      minzoom: rt.min_zoom ?? 0, maxzoom: rt.max_zoom ?? 14,
      attribution: rt.attribution ||
        rt.manifest?.asset_key || rt.tileset_key,
    };
    const zmin = rt.min_zoom ?? 0, zmax = rt.max_zoom ?? 14;
    if (fmt === "terrarium") {
      layers.push({ id: `${sname}-hillshade`, type: "hillshade",
                    source: sname, minzoom: zmin, maxzoom: zmax,
                    paint: { "hillshade-opacity": 0.6 } });
    } else {
      layers.push({ id: `${sname}-img`, type: "raster", source: sname,
                    minzoom: zmin, maxzoom: zmax,
                    paint: { "raster-opacity": 0.85 } });
    }
  }
  const classes = meta?.vector_layers || [];
  // generic style: fill+line for polygon-ish classes, circle+labels for points
  // we can't know geometry types ahead — emit all three layer types and let
  // the renderer skip mismatched geometry (it already does per feature type
  // vs layer.type? NO — layer.type drives emission; mismatched geom ignored)
  // So we emit one layer per entity class discovered in tile metadata, with
  // type chosen by a heuristic param ?geom=fill|circle|line or auto below.
  const geomHint = new URLSearchParams(location.search).get("geom") || "auto";
  for (const vl of classes) {
    const cls = vl.id;
    const lname = cls.replace(/[^A-Za-z0-9_-]/g, "_");
    let type = geomHint;
    if (type === "auto") type = cls === "place" || cls === "city" ?
      "circle" : "fill";
    if (type === "fill") {
      layers.push(
        { id: `${lname}-fill`, type: "fill", source: "ts",
          "source-layer": lname, minzoom: 0, maxzoom: 14,
          paint: { "fill-color": "#3d5a80", "fill-opacity": 0.55 } },
        { id: `${lname}-line`, type: "line", source: "ts",
          "source-layer": lname, minzoom: 0, maxzoom: 14,
          paint: { "line-color": "#98c1d9", "line-width": 1.2,
                   "line-opacity": 0.9 } });
    } else if (type === "circle") {
      layers.push(
        { id: `${lname}-pts`, type: "circle", source: "ts",
          "source-layer": lname, minzoom: 0, maxzoom: 14,
          paint: { "circle-radius": ["interpolate", "linear", ["zoom"],
                    0, 2, 8, 3, 14, 6],
                   "circle-color": "#ee6c4d" } },
        { id: `${lname}-labels`, type: "symbol", source: "ts",
          "source-layer": lname, minzoom: 4, maxzoom: 14,
          layout: { "text-field": ["get", "name"], "text-size": 11,
                    "text-allow-overlap": false,
                    // bigger places win label collisions
                    "text-priority": ["get", "population"] },
          paint: { "text-color": "#1b263b",
                   "text-halo-color": "#ffffff",
                   "text-halo-width": 1.5 } });
    } else {
      layers.push(
        { id: `${lname}-lines`, type: "line", source: "ts",
          "source-layer": lname, minzoom: 0, maxzoom: 14,
          paint: { "line-color": "#415a77", "line-width": 2 } });
    }
  }
  return {
    version: 1, name: `meridian-demo-${tilesetKey}`,
    background: "#101828",
    sources: {
      ...rasterSources,
      ts: { type: "pmtiles",
            url: `${API}/v1/tiles/${tilesetKey}/archive.pmtiles`,
            minzoom: meta?.minzoom ?? 0, maxzoom: meta?.maxzoom ?? 14 },
    },
    layers,
  };
}

async function init() {
  const params = new URLSearchParams(location.search);
  let renderer = null;
  try {
  bindUi();
  // raster basemap layers are optional: ask early, and never let a raster
  // service that does not answer keep the map from starting
  const rasterReply = api("/v1/raster/tilesets?status=active")
    .then(r => r.tilesets || [], () => []);
  let tilesets = await api("/v1/tiles");
  tilesets = tilesets.tilesets || [];
  const active = tilesets.filter(t => t.status === "active");
  const pick = params.get("tileset") ||
    (active[0] && active[0].tileset_key) ||
    (tilesets[0] && tilesets[0].tileset_key);
  if (!pick) {
    el("status").textContent =
      "No map tiles are published yet. Search, saved places, and directions still work when those services are up.";
    return;
  }
  const tj = await api(`/v1/tiles/${pick}/tilejson.json`);
  // whichever of the two arrives last paints the final coverage text
  state.dataExtents = { [pick]: tj.tilejson_metadata?.data_extent };
  state.paintCoverage?.();
  // MVT layer names come from the tileset manifest's entity classes,
  // surfaced as vector_layers ids (already sanitized).
  const layerParam = params.get("layers");
  const classes = layerParam ? layerParam.split(",") :
    ((tj.vector_layers || []).map(v => v.id).filter(Boolean).length
      ? tj.vector_layers.map(v => v.id)
      : ["country"]);
  const meta = { minzoom: tj.minzoom, maxzoom: tj.maxzoom,
                 vector_layers: classes.map(c => ({ id: c })) };
  const style = validateStyle(buildStyle(pick, meta, await rasterReply));

  const canvas = el("map");
  renderer = new Renderer(canvas, style, { fetchImpl: apiFetch });
  renderer.resize(canvas.clientWidth, canvas.clientHeight,
                  window.devicePixelRatio || 1);
  const open = openingView(tj);
  renderer.setCenter(open.lon, open.lat);
  renderer.setZoom(open.zoom);
  const shared = state.pendingShare;
  if (shared?.center) renderer.setCenter(shared.center.lon, shared.center.lat);
  if (shared?.zoom != null) renderer.setZoom(shared.zoom);
  state.renderer = renderer;
  state.tileset = pick;
  el("status").textContent = "";
  el("meta").textContent =
    `${pick} · zoom ${tj.minzoom}–${tj.maxzoom}` +
    (Number.isFinite(tj.tilejson_metadata?.tile_count)
      ? ` · ${tj.tilejson_metadata.tile_count} tiles` : "");

  // layer toggles
  const ul = el("layers");
  for (const l of style.layers) {
    const li = document.createElement("li");
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.checked = true;
    cb.onchange = () => { l._hidden = !cb.checked; };
    li.append(cb, document.createTextNode(" " + l.id));
    ul.appendChild(li);
  }

  // interactions
  let dragging = false, last = null;
  let pointerStart = null;
  let pointerMoved = false;
  canvas.addEventListener("pointerdown", e => {
    dragging = true;
    pointerMoved = false;
    pointerStart = [e.clientX, e.clientY];
    last = [e.clientX, e.clientY];
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointerup", () => { dragging = false; });
  canvas.addEventListener("pointermove", e => {
    if (!dragging || !last) return;
    if (pointerStart && !dragIsClick(
      e.clientX - pointerStart[0], e.clientY - pointerStart[1])) {
      pointerMoved = true;
    }
    const dx = e.clientX - last[0], dy = e.clientY - last[1];
    last = [e.clientX, e.clientY];
    const [clon, clat] = renderer.getCenterLonLat();
    const u = lonLatToUnit(clon, clat);
    const ppuCss = 256 * 2 ** renderer.zoom;
    u[0] -= dx / ppuCss; u[1] -= dy / ppuCss;
    const [nlon, nlat] = unitToLonLat(u[0], u[1]);
    renderer.setCenter(nlon, nlat);
  });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    renderer.setZoom(renderer.zoom + (e.deltaY < 0 ? 0.5 : -0.5));
  }, { passive: false });
  canvas.addEventListener("dblclick", e => {
    const r = canvas.getBoundingClientRect();
    const [w, h] = renderer.view;
    const dpr = window.devicePixelRatio || 1;
    const ppu = 256 * 2 ** renderer.zoom * dpr;
    const px = (e.clientX - r.left) * dpr, py = (e.clientY - r.top) * dpr;
    const ux = renderer.center[0] + (px - w / 2) / ppu;
    const uy = renderer.center[1] + (py - h / 2) / ppu;
    const [lon, lat] = unitToLonLat(ux, uy);
    renderer.setCenter(lon, lat);
    renderer.zoomIn(0.7);
  });
  canvas.addEventListener("click", e => {
    if (pointerMoved) return;
    inspect(e);
  });

  function inspect(e) {
    // hit-test against decoded tiles: report topmost feature props
    const r = canvas.getBoundingClientRect();
    const [w, h] = renderer.view;
    const dpr = window.devicePixelRatio || 1;
    const ppu = 256 * 2 ** renderer.zoom * dpr;
    const px = (e.clientX - r.left) * dpr, py = (e.clientY - r.top) * dpr;
    const ux = renderer.center[0] + (px - w / 2) / ppu;
    const uy = renderer.center[1] + (py - h / 2) / ppu;
    const hits = [];
    for (const [ck, tile] of renderer.tiles) {
      if (tile.status !== "ready") continue;
      for (const ml of tile.decoded?.layers || []) {
        for (const f of ml.features) {
          const b = tile.bounds;
          // cheap bbox precheck in unit space
          let inside = false;
          const g = f.geometry;
          // point-in-polygon for polygons; distance for lines; radius pts
          inside = hitTest(g, f.type, b, ux, uy, ml.extent);
          if (inside) hits.push({ layer: ml.name, props: f.properties });
        }
      }
    }
    if (!hits.length) {
      el("inspect").textContent = "Nothing at that point.";
      return;
    }
    const hit = hits[hits.length - 1];
    const view = formatPlace(hit);
    const [hitLon, hitLat] = unitToLonLat(ux, uy);
    state.selected = {
      coordinate: { lon: hitLon, lat: hitLat },
      name: view.name, raw: hit, note: "click",
    };
    renderPlace(view);
    el("inspect").textContent = JSON.stringify(hit, null, 1).slice(0, 1200);
    openSheet();
  }

  function hitTest(g, type, bounds, ux, uy, extent) {
    const [x0, y0, x1, y1] = bounds;
    const toU = (ex, ey) => [x0 + ex / extent * (x1 - x0),
                            y0 + ey / extent * (y1 - y0)];
    const px = ux, py = uy;
    if (type === "POLYGON") {
      // decoded: g = [poly,...]; poly = [ring,...]; ring = [[x,y]..]
      for (const poly of g) {
        const rings = poly.map(r => r.map(p => toU(p[0], p[1])));
        if (pointInRings(rings, px, py)) return true;
      }
      return false;
    }
    if (type === "LINESTRING") {
      const lines = typeof g[0]?.[0] === "number" ? [g] : g;
      for (const line of lines) {
        for (let i = 0; i + 1 < line.length; i++) {
          const [ax, ay] = toU(line[i][0], line[i][1]);
          const [bx, by] = toU(line[i + 1][0], line[i + 1][1]);
          if (distToSeg(px, py, ax, ay, bx, by) < 4 / (256 * 2 ** renderer.zoom))
            return true;
        }
      }
      return false;
    }
    if (type === "POINT") {
      const pts = typeof g[0] === "number" ? [g] : g;
      for (const p of pts) {
        const [ax, ay] = toU(p[0], p[1]);
        if (Math.hypot(px - ax, py - ay) < 6 / (256 * 2 ** renderer.zoom))
          return true;
      }
    }
    return false;
  }
  function pointInRings(rings, x, y) {
    // rings[0]=exterior, rest holes (approximation of decoder grouping)
    if (!rings.length) return false;
    if (!pointInRing(rings[0], x, y)) return false;
    for (let i = 1; i < rings.length; i++)
      if (pointInRing(rings[i], x, y)) return false;
    return true;
  }
  function pointInRing(ring, x, y) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) &&
          x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }
  function distToSeg(px, py, ax, ay, bx, by) {
    const dx = bx - ax, dy = by - ay;
    const l2 = dx * dx + dy * dy;
    let t = l2 ? ((px - ax) * dx + (py - ay) * dy) / l2 : 0;
    t = Math.max(0, Math.min(1, t));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }

  // ---- search, directions, saved places (do not require a map) ----
  function bindUi() {
  const qInput = el("q");
  const resultsBox = el("searchresults");
  const suggestBox = el("suggest");
  let suggestItems = [];
  let suggestIndex = -1;
  let suggestTimer = null;
  const RECENT_KEY = "meridian.recent";

  function readRecent() {
    try { return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]"); }
    catch { return []; }
  }
  function writeRecent(list) {
    localStorage.setItem(RECENT_KEY, JSON.stringify(list));
    paintRecent();
  }
  function paintRecent() {
    const box = el("recent");
    if (!box) return;
    const items = readRecent();
    box.replaceChildren();
    if (!items.length) return;
    const label = document.createElement("div");
    label.style.color = "#5c6b7a";
    label.textContent = "Recent";
    box.appendChild(label);
    for (const q of items) {
      const row = document.createElement("div");
      row.append(bdi(q));
      row.onclick = () => { qInput.value = q; searchGo(); };
      box.appendChild(row);
    }
  }
  paintRecent();

  // Names keep their own direction inside an English line.
  function bdi(text) {
    const node = document.createElement("bdi");
    node.textContent = text;
    return node;
  }

  function renderPlace(view) {
    const card = el("place");
    if (!card) return;
    card.hidden = false;
    el("placename").replaceChildren(bdi(view.name));
    const dl = el("placefacts");
    dl.replaceChildren();
    for (const fact of view.facts) {
      const dt = document.createElement("dt");
      dt.textContent = fact.label;
      const dd = document.createElement("dd");
      dd.append(bdi(fact.value));
      dl.append(dt, dd);
    }
    if (!view.facts.length) {
      const dt = document.createElement("dt");
      dt.textContent = "Details";
      const dd = document.createElement("dd");
      dd.textContent = "No further attributes were published for this feature.";
      dl.append(dt, dd);
    }
  }

  function flyTo(lon, lat, name) {
    state.selected = {
      coordinate: { lon, lat },
      name: name || "Selected place",
      note: "place",
    };
    if (!renderer) {
      el("status").textContent = "That place is selected. The map has no tiles to move.";
      return;
    }
    el("status").textContent = "";
    renderer.setCenter(lon, lat);
    renderer.setZoom(Math.max(renderer.zoom, 8));
  }

  function useHit(h) {
    const view = formatSearchHit(h);
    renderPlace(view);
    el("inspect").textContent = JSON.stringify(h, null, 1).slice(0, 1200);
    if (h.coordinate) flyTo(h.coordinate.lon, h.coordinate.lat, view.name);
    openSheet();
  }

  let searchToken = 0;
  let suggestToken = 0;
  async function searchGo() {
    const q = qInput.value.trim();
    if (!q) return;
    const token = ++searchToken;
    hideSuggest();
    resultsBox.textContent = "Searching…";
    writeRecent(rememberSearch(readRecent(), q));
    try {
      const r = await apiFetch(
        `${API}/v1/geocode/forward?q=${encodeURIComponent(q)}&limit=8`,
        { signal: AbortSignal.timeout(SEARCH_TIMEOUT_MS) });
      if (!isCurrent(token, searchToken)) return;
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const body = await r.json();
      const hits = body.results || [];
      resultsBox.replaceChildren();
      if (!hits.length) {
        resultsBox.textContent = (body.warnings && body.warnings.length)
          ? body.warnings.join("; ")
          : "No places matched that search.";
        return;
      }
      for (const h of hits) {
        const row = document.createElement("div");
        const label = suggestionText({
          name: h.name, feature_type: h.feature_type,
          entity_class: h.entity_class,
          admin1: h.admin1 || h.hierarchy?.admin1_name,
          admin2: h.admin2 || h.hierarchy?.admin2_name,
          hierarchy: h.hierarchy,
          country_code: h.country_code, matched_name: h.matched_name,
        });
        row.append(bdi(label.title));
        if (label.matched) row.append(" (matched ", bdi(label.matched), ")");
        if (label.detail) row.append(` — ${label.detail}`);
        row.onclick = () => useHit(h);
        resultsBox.appendChild(row);
      }
      if (hits.length > 1) {
        const note = document.createElement("div");
        note.style.color = "#5c6b7a";
        note.style.cursor = "default";
        note.textContent = "Several places share this name. Choose one.";
        resultsBox.appendChild(note);
      }
    } catch (e) {
      resultsBox.textContent = "Search is unavailable right now.";
    }
  }

  function hideSuggest() {
    suggestItems = [];
    suggestIndex = -1;
    if (!suggestBox) return;
    suggestBox.hidden = true;
    suggestBox.replaceChildren();
    qInput.setAttribute("aria-expanded", "false");
  }

  function paintSuggest(warnings) {
    suggestBox.replaceChildren();
    if (!suggestItems.length) {
      suggestBox.hidden = false;
      suggestBox.textContent = (warnings && warnings.length)
        ? warnings.join("; ") : "No suggestions.";
      return;
    }
    suggestItems.forEach((s, i) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", i === suggestIndex ? "true" : "false");
      const text = suggestionText(s);
      btn.append(bdi(text.title));
      if (text.matched) btn.append(" (matched ", bdi(text.matched), ")");
      if (text.detail) {
        const d = document.createElement("span");
        d.className = "detail";
        d.textContent = text.detail;
        btn.append(d);
      }
      btn.onclick = () => chooseSuggestion(s);
      suggestBox.appendChild(btn);
    });
  }

  async function chooseSuggestion(s) {
    hideSuggest();
    qInput.value = s.display_name || s.name || qInput.value;
    if (s.coordinate) {
      useHit(s);
      resultsBox.replaceChildren();
      const row = document.createElement("div");
      row.textContent = qInput.value;
      row.onclick = () => useHit(s);
      resultsBox.appendChild(row);
      return;
    }
    await searchGo();
  }

  async function loadSuggest() {
    const q = qInput.value.trim();
    if (!suggestBox) return;
    if (q.length < 2) { hideSuggest(); return; }
    const token = ++suggestToken;
    suggestBox.hidden = false;
    suggestBox.textContent = "Looking…";
    qInput.setAttribute("aria-expanded", "true");
    try {
      const r = await apiFetch(
        `${API}/v1/autocomplete?q=${encodeURIComponent(q)}&limit=6`,
        { signal: AbortSignal.timeout(SEARCH_TIMEOUT_MS) });
      if (!isCurrent(token, suggestToken) || qInput.value.trim() !== q) return;
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const body = await r.json();
      suggestItems = body.suggestions || [];
      suggestIndex = -1;
      paintSuggest(body.warnings || []);
    } catch {
      if (!isCurrent(token, suggestToken)) return;
      suggestBox.textContent = "Suggestions are unavailable.";
    }
  }

  el("searchbar").addEventListener("submit", e => {
    e.preventDefault();
    searchGo();
  });
  qInput.addEventListener("input", () => {
    clearTimeout(suggestTimer);
    suggestTimer = setTimeout(loadSuggest, 220);
  });
  qInput.addEventListener("keydown", e => {
    if (e.key === "Escape") { hideSuggest(); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!suggestItems.length) return;
      e.preventDefault();
      const dir = e.key === "ArrowDown" ? 1 : -1;
      suggestIndex = (suggestIndex + dir + suggestItems.length) % suggestItems.length;
      paintSuggest([]);
      return;
    }
    if (e.key === "Enter" && suggestIndex >= 0) {
      e.preventDefault();
      chooseSuggestion(suggestItems[suggestIndex]);
    }
  });

  // ---- routing (GEO-0008/0009 M6) ----
  function updateRoutePts() {
    const fmt = p => p ? `${p.name} (${p.lat.toFixed(4)},${p.lon.toFixed(4)})` : "—";
    el("routepts").textContent =
      `origin: ${fmt(state.routeFrom)} · dest: ${fmt(state.routeTo)}`;
  }

  function clearRouteOverlays() {
    const r = state.renderer;
    if (r) {
      for (const id of state.routeOverlayIds) r.removeOverlay(id);
    }
    state.routeOverlayIds = [];
  }

  function fmtDur(s) {
    const m = Math.round(s / 60);
    return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
  }

  function drawRoute(res) {
    clearRouteOverlays();
    const r = state.renderer;
    const legs = res.legs || [];
    if (!r) {
      el("routeinfo").textContent = routeSummary(res) +
        "\nThe route was calculated. The map has no tiles, so the line is not drawn.";
    } else {
    for (const leg of legs) {
      const c = leg.geometry?.coordinates;
      if (c?.length > 1) {
        state.routeOverlayIds.push(r.addOverlay({
          kind: "line", coordinates: c,
          paint: { color: "#ffffff", widthPx: 8, opacity: 0.85 } }));
      }
    }
    for (const leg of legs) {
      const c = leg.geometry?.coordinates;
      if (c?.length > 1) {
        state.routeOverlayIds.push(r.addOverlay({
          kind: "line", coordinates: c,
          paint: { color: "#e63946", widthPx: 4.5, opacity: 0.95 } }));
      }
    }
    const wps = res.waypoints || [];
    const mkMarker = (wp, color, glyph) => {
      if (!wp?.position) return;
      state.routeOverlayIds.push(r.addOverlay({
        kind: "circle", coordinate: wp.position,
        paint: { color, radiusPx: 8, strokeColor: "#ffffff",
                 strokeWidthPx: 2.5 } }));
      state.routeOverlayIds.push(r.addOverlay({
        kind: "symbol", coordinate: wp.position, text: glyph,
        paint: { color: "#ffffff", sizePx: 11 } }));
    };
    mkMarker(wps[0], "#2a9d5c", "A");
    mkMarker(wps[wps.length - 1], "#e63946", "B");
    const all = legs.flatMap(l => l.geometry?.coordinates || []);
    if (all.length) r.fitBounds(all, 80);
    el("routeinfo").textContent = routeSummary(res);
    }
    const mv = el("routemaneuvers");
    mv.textContent = "";
    let mi = 0, shown = 0;
    for (const leg of legs) {
      for (const m of leg.maneuvers || []) {
        mi++;
        if (shown >= 300) continue;
        shown++;
        const row = document.createElement("div");
        const md = m.distance_to_next_m ?? m.distance_m;
        row.textContent =
          `${mi}. ${m.instruction || m.type}` +
          (md ? ` — ${(md / 1000).toFixed(2)} km` : "");
        if (m.coordinate && r) {
          const coord = m.coordinate;
          row.onclick = () => {
            r.setCenter(coord[0], coord[1]);
            r.setZoom(Math.max(r.zoom, 13));
          };
        }
        mv.appendChild(row);
      }
    }
    if (mi > shown) {
      const note = document.createElement("div");
      note.style.color = "#5f7391";
      note.textContent = `… ${mi - shown} more maneuvers not shown`;
      mv.appendChild(note);
    }
  }

  function routeSummary(res) {
    const km = (Number(res.distance_m) / 1000).toFixed(1);
    const legs = res.legs || [];
    return `${km} km · about ${fmtDur(res.duration_s)} · ${res.profile || "route"}` +
      (res.warnings?.length ? `\n${res.warnings.join("; ")}` : "") +
      (legs.length ? "" : "");
  }

  async function routeGo() {
    const st = el("routestatus");
    st.textContent = "";
    const o = state.routeFrom, d = state.routeTo;
    if (!o || !d) {
      st.textContent = "Choose a start and an end from search results, or from a selected place.";
      return;
    }
    clearRouteOverlays();
    el("routeinfo").textContent = "";
    el("routemaneuvers").textContent = "";
    st.textContent = "routing…";
    try {
      const res = await apiFetch(`${API}/v1/routing/route`, {
        method: "POST",
        signal: AbortSignal.timeout(20000),
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          coordinates: [[o.lon, o.lat], [d.lon, d.lat]],
          profile: el("rprofile").value,
          objective: el("robjective").value,
          alternatives: 2,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        const detail = typeof body.detail === "string"
          ? body.detail : JSON.stringify(body.detail || body);
        throw new Error(detail);
      }
      drawRoute(body);
      paintAlternatives(body);
      st.textContent = "";
    } catch (e) {
      const msg = String(e.message || "");
      st.textContent = /no path|no_route|unsupported/i.test(msg)
        ? "No route was found between those places. The published road network may not cover them."
        : "Directions are unavailable right now.";
    }
  }

  function paintAlternatives(body) {
    const box = el("routealts");
    if (!box) return;
    box.replaceChildren();
    const alts = body.alternatives || [];
    state.alternatives = alts;
    if (!alts.length) return;
    const note = document.createElement("div");
    note.style.color = "#5c6b7a";
    note.style.cursor = "default";
    note.textContent = "Other routes found. These are different road choices, not traffic options.";
    box.appendChild(note);
    alts.forEach((alt, i) => {
      const row = document.createElement("div");
      const km = (alt.distance_m / 1000).toFixed(1);
      row.textContent = `Route ${i + 2}: ${km} km · ${fmtDur(alt.duration_s)}`;
      row.onclick = () => drawRoute({
        ...alt, profile: body.profile, warnings: body.warnings, waypoints: body.waypoints,
      });
      box.appendChild(row);
    });
  }

  el("routego").onclick = routeGo;
  el("routeclear").onclick = () => {
    clearRouteOverlays();
    state.routeFrom = null;
    state.routeTo = null;
    state.alternatives = [];
    updateRoutePts();
    el("routeinfo").textContent = "";
    el("routestatus").textContent = "";
    el("routemaneuvers").textContent = "";
    const alts = el("routealts");
    if (alts) alts.replaceChildren();
  };
  const swap = el("swaproute");
  if (swap) swap.onclick = () => {
    const tmp = state.routeFrom;
    state.routeFrom = state.routeTo;
    state.routeTo = tmp;
    updateRoutePts();
  };
  function setEndpoint(key) {
    const sel = state.selected;
    const c = sel?.coordinate || (sel?.raw?.coordinate);
    if (!c) {
      el("routestatus").textContent = "This place has no published coordinates.";
      return;
    }
    state[key] = { lon: c.lon, lat: c.lat, name: sel.name || "Selected place" };
    updateRoutePts();
    openSheet();
  }
  const setFrom = el("setfrom");
  const setTo = el("setto");
  if (setFrom) setFrom.onclick = () => setEndpoint("routeFrom");
  if (setTo) setTo.onclick = () => setEndpoint("routeTo");
  updateRoutePts();

  function openSheet() {
    document.body.classList.add("sheet-open");
    const btn = el("sheetbtn");
    if (btn) btn.setAttribute("aria-expanded", "true");
  }
  const sheetBtn = el("sheetbtn");
  if (sheetBtn) sheetBtn.onclick = () => {
    const open = document.body.classList.toggle("sheet-open");
    sheetBtn.setAttribute("aria-expanded", open ? "true" : "false");
  };
  const zin = el("zoomin"), zout = el("zoomout");
  if (zin) zin.onclick = () => { if (renderer) renderer.zoomIn(0.5); };
  if (zout) zout.onclick = () => { if (renderer) renderer.setZoom(renderer.zoom - 0.5); };
  const locate = el("locate");
  if (locate) locate.onclick = () => {
    if (!navigator.geolocation) {
      el("status").textContent = "This browser cannot share your location.";
      return;
    }
    el("status").textContent = "Finding your location…";
    navigator.geolocation.getCurrentPosition(pos => {
      if (!renderer) {
        el("status").textContent = "Location found, but the map has no tiles to move.";
        return;
      }
      renderer.setCenter(pos.coords.longitude, pos.coords.latitude);
      renderer.setZoom(Math.max(renderer.zoom, 12));
      el("status").textContent = "";
    }, () => {
      el("status").textContent = "Location was not available.";
    }, { enableHighAccuracy: false, timeout: 8000 });
  };
  const share = el("share");
  if (share) share.onclick = async () => {
    const center = renderer ? renderer.getCenterLonLat() : null;
    const q = shareQuery({
      center: center ? { lon: center[0], lat: center[1] } : null,
      zoom: renderer ? renderer.zoom : null,
      from: state.routeFrom,
      to: state.routeTo,
      profile: el("rprofile")?.value,
      objective: el("robjective")?.value,
    });
    const url = new URL(location.pathname, location.origin);
    url.search = q.toString();
    try {
      await navigator.clipboard.writeText(url.toString());
      el("status").textContent = "Link copied.";
    } catch {
      el("status").textContent = url.toString();
    }
  };
  const clearRecent = el("clearrecent");
  if (clearRecent) clearRecent.onclick = () => {
    localStorage.removeItem(RECENT_KEY);
    paintRecent();
  };

  function paintCoverage() {
    const box = el("coverage");
    if (!box || !state.coverage) return;
    const view = describeCoverage(state.coverage, state.dataExtents);
    box.replaceChildren();
    for (const line of [view.headline, ...view.lines]) {
      const p = document.createElement("p");
      p.textContent = line;
      box.appendChild(p);
    }
  }
  state.paintCoverage = paintCoverage;

  async function loadCoverage() {
    const box = el("coverage");
    if (!box) return;
    try {
      const r = await apiFetch(`${API}/v1/data/coverage`,
        { signal: AbortSignal.timeout(8000) });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      state.coverage = await r.json();
      paintCoverage();
    } catch {
      box.textContent = "Coverage could not be loaded. The map may still draw if tiles are already open.";
    }
  }
  const savePlaceBtn = el("saveplace");
  if (savePlaceBtn) savePlaceBtn.onclick = () => {
    const c = state.selected?.coordinate;
    if (!c) {
      el("status").textContent = "Select a place before saving it.";
      return;
    }
    writeSession(savePlace(readSession(), {
      name: state.selected.name, lon: c.lon, lat: c.lat,
      note: state.selected.note === "click" ? "click" : "place",
    }));
    el("status").textContent = "Place saved in this browser.";
  };
  const saveRouteBtn = el("saveroute");
  if (saveRouteBtn) saveRouteBtn.onclick = () => {
    if (!state.routeFrom || !state.routeTo) {
      el("routestatus").textContent = "Set a start and an end before saving a route.";
      return;
    }
    writeSession(saveRoute(readSession(), {
      from: state.routeFrom, to: state.routeTo,
      profile: el("rprofile").value,
      objective: el("robjective").value,
    }));
    el("routestatus").textContent = "Route saved in this browser. Opening it calculates it again.";
  };
  const clearPlaces = el("clearplaces");
  if (clearPlaces) clearPlaces.onclick = () => writeSession(clearKind(readSession(), "places"));
  const clearRoutes = el("clearroutes");
  if (clearRoutes) clearRoutes.onclick = () => writeSession(clearKind(readSession(), "routes"));

  async function showMeasuredCells() {
    const box = el("coverage");
    if (!renderer) {
      box.textContent = "Move the map first. Measured cells are requested for the area on screen.";
      return;
    }
    const [lon, lat] = renderer.getCenterLonLat();
    const span = Math.min(40, 80 / Math.max(renderer.zoom, 1));
    const bbox = [lon - span, Math.max(-85, lat - span), lon + span, Math.min(85, lat + span)];
    try {
      const r = await apiFetch(
        `${API}/v1/data/coverage/cells?zoom=3&bbox=${bbox.map(n => n.toFixed(4)).join(",")}`,
        { signal: AbortSignal.timeout(8000) });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const view = summarizeCells(await r.json(), 200);
      for (const id of state.cellOverlayIds || []) renderer.removeOverlay(id);
      state.cellOverlayIds = [];
      for (const cell of view.rings) {
        state.cellOverlayIds.push(renderer.addOverlay({
          kind: "line", coordinates: cell.ring,
          paint: { color: cell.served ? "#0f6e6e" : "#c47b2b", widthPx: 1.5, opacity: 0.9 },
        }));
      }
      const note = document.createElement("p");
      const s = view.summary || {};
      note.textContent = view.total
        ? `Measured cells at zoom ${view.zoom}: ${s.served_cells ?? "?"} with indexed places, ${s.unserved_cells ?? "?"} staged but not indexed. Showing ${view.shown}${view.truncated ? " (list capped)" : ""}. Teal outlines are served; amber are unserved. This is a cell count, not a promise that every place in the square is published.`
        : "No measured coverage cells in this area. The index has not been built, or this view has no staged points.";
      box.appendChild(note);
    } catch {
      const p = document.createElement("p");
      p.textContent = "Measured cells could not be loaded.";
      box.appendChild(p);
    }
  }

  loadCoverage();
  const showCellsBtn = el("showcells");
  if (showCellsBtn) showCellsBtn.onclick = showMeasuredCells;
  paintSaved();
  applyShare(params);

  function readSession() {
    try { return loadStore(localStorage.getItem(STORAGE_KEY)); }
    catch { return loadStore(null); }
  }
  function writeSession(store) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    paintSaved();
  }
  function paintSaved() {
    const places = el("savedplaces");
    const routes = el("savedroutes");
    const store = readSession();
    if (places) {
      places.replaceChildren();
      for (const p of store.places) {
        const row = document.createElement("div");
        row.textContent = `${p.name} (${p.lat.toFixed(2)}, ${p.lon.toFixed(2)})` +
          (p.note === "click" ? " — map click" : "");
        row.onclick = () => flyTo(p.lon, p.lat, p.name);
        const rm = document.createElement("button");
        rm.type = "button";
        rm.textContent = "Remove";
        rm.onclick = ev => {
          ev.stopPropagation();
          writeSession(removePlace(readSession(), p.id));
        };
        row.appendChild(rm);
        places.appendChild(row);
      }
    }
    if (routes) {
      routes.replaceChildren();
      for (const r of store.routes) {
        const row = document.createElement("div");
        row.textContent = r.label;
        row.onclick = () => {
          state.routeFrom = r.from;
          state.routeTo = r.to;
          if (el("rprofile")) el("rprofile").value = r.profile;
          if (el("robjective")) el("robjective").value = r.objective;
          updateRoutePts();
          routeGo();
        };
        const rm = document.createElement("button");
        rm.type = "button";
        rm.textContent = "Remove";
        rm.onclick = ev => {
          ev.stopPropagation();
          writeSession(removeRoute(readSession(), r.id));
        };
        row.appendChild(rm);
        routes.appendChild(row);
      }
    }
  }
  function applyShare(search) {
    const share = parseShare(search);
    if (share.profile && el("rprofile")) el("rprofile").value = share.profile;
    if (share.objective && el("robjective")) el("robjective").value = share.objective;
    if (share.from) state.routeFrom = share.from;
    if (share.to) state.routeTo = share.to;
    updateRoutePts();
    state.pendingShare = share;
    if (share.from && share.to) routeGo();
  }
  }

  // render loop
  function frame() {
    const d = renderer.renderIfNeeded();
    el("diag").textContent =
      `zoom ${renderer.zoom.toFixed(2)} tiles ${d.tilesReady}+${d.tilesPending} ` +
      `decode ${d.decodeCount} (${d.decodeMs.toFixed(0)}ms) ` +
      `frame ${d.lastFrameMs.toFixed(1)}ms`;
    requestAnimationFrame(frame);
  }
  if (renderer) {
  requestAnimationFrame(frame);
  window.addEventListener("resize", () => {
    renderer.resize(canvas.clientWidth, canvas.clientHeight,
                    window.devicePixelRatio || 1);
  });
  }
  } catch (err) {
    el("status").textContent =
      "Map tiles are unavailable. Search, saved places, and directions still try their own requests.";
    console.error(err);
  }
}

init().catch(e => {
  el("status").textContent =
    "The map service is not reachable. Search, tiles, and coverage need the Meridian gateway.";
  const box = el("coverage");
  if (box && /Loading/.test(box.textContent || "")) {
    box.textContent = "Coverage could not be loaded because the gateway did not respond.";
  }
  console.error(e);
});
