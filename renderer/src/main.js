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

const CFG = window.MERIDIAN_CONFIG || {};
const API = (CFG.apiUrl ?? window.MERIDIAN_API_URL ?? "")
  .replace(/\/+$/, "") || "http://127.0.0.1:8800";
const API_KEY = CFG.apiKey ?? window.MERIDIAN_API_KEY ?? "";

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
};

// Debug/E2E handle — read-only-ish access to app state for tests and
// browser consoles. Not part of the public API.
window.__meridian = state;

async function api(path) {
  const r = await apiFetch(API + path);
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
  let tilesets = await api("/v1/tiles");
  tilesets = tilesets.tilesets || [];
  const active = tilesets.filter(t => t.status === "active");
  const pick = params.get("tileset") ||
    (active[0] && active[0].tileset_key) ||
    (tilesets[0] && tilesets[0].tileset_key);
  if (!pick) {
    el("status").textContent = "No tilesets registered. Build one via " +
      "`python -m meridian.ops tile build ...` first.";
    return;
  }
  const tj = await api(`/v1/tiles/${pick}/tilejson.json`);
  // MVT layer names come from the tileset manifest's entity classes,
  // surfaced as vector_layers ids (already sanitized).
  const layerParam = params.get("layers");
  const classes = layerParam ? layerParam.split(",") :
    ((tj.vector_layers || []).map(v => v.id).filter(Boolean).length
      ? tj.vector_layers.map(v => v.id)
      : ["country"]);
  const meta = { minzoom: tj.minzoom, maxzoom: tj.maxzoom,
                 vector_layers: classes.map(c => ({ id: c })) };
  // raster basemap layers (optional — raster API may be down)
  let rasterTilesets = [];
  try {
    const rr = await apiFetch(`${API}/v1/raster/tilesets` +
                           `?status=active`);
    if (rr.ok) rasterTilesets = (await rr.json()).tilesets || [];
  } catch { /* raster API optional */ }
  const style = validateStyle(buildStyle(pick, meta, rasterTilesets));

  const canvas = el("map");
  const renderer = new Renderer(canvas, style, { fetchImpl: apiFetch });
  renderer.resize(canvas.clientWidth, canvas.clientHeight,
                  window.devicePixelRatio || 1);
  // center on tileset bounds
  const b = tj.bounds || [-180, -85, 180, 85];
  renderer.setCenter((b[0] + b[2]) / 2, (b[1] + b[3]) / 2);
  renderer.setZoom(Math.min(4, tj.maxzoom ?? 14));
  state.renderer = renderer;
  state.tileset = pick;

  el("title").textContent = `Meridian Renderer — ${pick}`;
  el("meta").textContent =
    `release ${tj.release_id?.slice(0, 8)}… matrix ${tj.matrix} ` +
    `z${tj.minzoom}-${tj.maxzoom} tiles=${tj.tilejson_metadata?.tile_count}`;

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
  canvas.addEventListener("pointerdown", e => {
    dragging = true; last = [e.clientX, e.clientY];
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointerup", () => { dragging = false; });
  canvas.addEventListener("pointermove", e => {
    if (!dragging || !last) return;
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
    if (dragging) return;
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
    el("inspect").textContent = hits.length
      ? JSON.stringify(hits[hits.length - 1], null, 1).slice(0, 800)
      : "no feature";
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

  // ---- gazetteer search (GEO-0007 M5) ----
  const qInput = el("q");
  const resultsBox = el("searchresults");

  async function searchGo() {
    const q = qInput.value.trim();
    if (!q) return;
    resultsBox.textContent = "searching…";
    try {
      const r = await apiFetch(
        `${API}/v1/geocode/forward?q=${encodeURIComponent(q)}` +
        `&limit=8`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const body = await r.json();
      const hits = body.results || [];
      if (!hits.length) {
        resultsBox.textContent =
          (body.warnings || ["no results"]).join("; ");
        return;
      }
      resultsBox.textContent = "";
      for (const h of hits) {
        const row = document.createElement("div");
        row.style.cssText = "padding:4px 6px;border-bottom:1px solid " +
          "#16233a;cursor:pointer";
        row.textContent =
          `${h.name} — ${h.feature_type}/${h.precision} ` +
          `(${h.confidence})`;
        row.title = h.public_id || "";
        row.onclick = () => {
          if (h.coordinate) {
            renderer.setCenter(h.coordinate.lon, h.coordinate.lat);
            renderer.setZoom(Math.max(renderer.zoom, 8));
          }
        };
        if (h.coordinate) {
          const mkBtn = (label, key) => {
            const b = document.createElement("button");
            b.textContent = label;
            b.title = `set as ${key === "routeFrom" ? "origin" : "destination"}`;
            b.style.cssText = "margin-left:6px;padding:1px 6px;" +
              "font-size:10px;background:#22334d;color:#dbe4f0;" +
              "border:1px solid #33465e;border-radius:4px;cursor:pointer";
            b.onclick = ev => {
              ev.stopPropagation();
              state[key] = { lon: h.coordinate.lon,
                             lat: h.coordinate.lat, name: h.name };
              updateRoutePts();
            };
            return b;
          };
          row.appendChild(mkBtn("O", "routeFrom"));
          row.appendChild(mkBtn("D", "routeTo"));
        }
        resultsBox.appendChild(row);
      }
      const w = body.warnings || [];
      if (w.length) {
        const note = document.createElement("div");
        note.style.color = "#f0a6a6";
        note.textContent = w.join("; ");
        resultsBox.appendChild(note);
      }
    } catch (e) {
      resultsBox.textContent = "search failed: " + e.message +
        " (is the search API on :8790?)";
    }
  }
  el("go").onclick = searchGo;
  qInput.addEventListener("keydown", e => {
    if (e.key === "Enter") searchGo();
  });

  // ---- routing (GEO-0008/0009 M6) ----
  function updateRoutePts() {
    const fmt = p => p ? `${p.name} (${p.lat.toFixed(4)},${p.lon.toFixed(4)})` : "—";
    el("routepts").textContent =
      `origin: ${fmt(state.routeFrom)} · dest: ${fmt(state.routeTo)}`;
  }

  function clearRouteOverlays() {
    for (const id of state.routeOverlayIds) renderer.removeOverlay(id);
    state.routeOverlayIds = [];
  }

  function fmtDur(s) {
    const m = Math.round(s / 60);
    return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
  }

  function drawRoute(res) {
    const r = state.renderer;
    const legs = res.legs || [];
    // casing pass first so the colored line draws on top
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

    const km = (res.distance_m / 1000).toFixed(1);
    el("routeinfo").textContent =
      `${km} km · ${fmtDur(res.duration_s)} · ` +
      `${legs.length} leg(s) · profile ${res.profile}` +
      (res.warnings?.length ? `\nwarnings: ${res.warnings.join("; ")}` : "");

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
        if (m.coordinate) {
          row.onclick = () => {
            r.setCenter(m.coordinate[0], m.coordinate[1]);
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

    const all = legs.flatMap(l => l.geometry?.coordinates || []);
    if (all.length) r.fitBounds(all, 80);
  }

  async function routeGo() {
    const st = el("routestatus");
    st.textContent = "";
    const o = state.routeFrom, d = state.routeTo;
    if (!o || !d) {
      st.textContent = "set origin (O) and destination (D) via search results";
      return;
    }
    clearRouteOverlays();
    el("routeinfo").textContent = "";
    el("routemaneuvers").textContent = "";
    st.textContent = "routing…";
    try {
      const res = await apiFetch(`${API}/v1/routing/route`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          coordinates: [[o.lon, o.lat], [d.lon, d.lat]],
          profile: el("rprofile").value,
          objective: el("robjective").value,
          alternatives: 0,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        const detail = typeof body.detail === "string"
          ? body.detail : JSON.stringify(body.detail || body);
        throw new Error(detail);
      }
      drawRoute(body);
      st.textContent = "";
    } catch (e) {
      st.textContent = "route failed: " + e.message +
        " (is the routing API on :8791?)";
    }
  }

  el("routego").onclick = routeGo;
  el("routeclear").onclick = () => {
    clearRouteOverlays();
    state.routeFrom = null;
    state.routeTo = null;
    updateRoutePts();
    el("routeinfo").textContent = "";
    el("routestatus").textContent = "";
    el("routemaneuvers").textContent = "";
  };
  updateRoutePts();

  // render loop
  function frame() {
    const d = renderer.render();
    el("diag").textContent =
      `zoom ${renderer.zoom.toFixed(2)} tiles ${d.tilesReady}+${d.tilesPending} ` +
      `decode ${d.decodeCount} (${d.decodeMs.toFixed(0)}ms) ` +
      `frame ${d.lastFrameMs.toFixed(1)}ms`;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  window.addEventListener("resize", () => {
    renderer.resize(canvas.clientWidth, canvas.clientHeight,
                    window.devicePixelRatio || 1);
  });
}

init().catch(e => {
  el("status").textContent = "init failed: " + e.message;
  console.error(e);
});
