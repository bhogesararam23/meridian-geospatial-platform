// Meridian renderer demo app — wires Renderer to DOM, tile server,
// layer toggles, diagnostics, and feature inspection.

import { Renderer } from "./engine.js";
import { validateStyle } from "./style.js";
import { lonLatToUnit, unitToLonLat } from "./mercator.js";

const TILE_API = window.MERIDIAN_TILE_API || "http://localhost:8787";
const SEARCH_API = window.MERIDIAN_SEARCH_API || "http://localhost:8790";

const state = {
  tileset: null,
  renderer: null,
  layerVisibility: {},
};

async function api(path) {
  const r = await fetch(TILE_API + path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

function el(id) { return document.getElementById(id); }

function buildStyle(tilesetKey, meta) {
  const layers = [];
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
                    "text-allow-overlap": false },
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
      ts: { type: "pmtiles",
            url: `${TILE_API}/tiles/${tilesetKey}/archive.pmtiles`,
            minzoom: meta?.minzoom ?? 0, maxzoom: meta?.maxzoom ?? 14 },
    },
    layers,
  };
}

async function init() {
  const params = new URLSearchParams(location.search);
  let tilesets = await api("/tiles");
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
  const tj = await api(`/tiles/${pick}/tilejson.json`);
  // MVT layer names come from the tileset manifest's entity classes,
  // surfaced as vector_layers ids (already sanitized).
  const layerParam = params.get("layers");
  const classes = layerParam ? layerParam.split(",") :
    ((tj.vector_layers || []).map(v => v.id).filter(Boolean).length
      ? tj.vector_layers.map(v => v.id)
      : ["country"]);
  const meta = { minzoom: tj.minzoom, maxzoom: tj.maxzoom,
                 vector_layers: classes.map(c => ({ id: c })) };
  const style = validateStyle(buildStyle(pick, meta));

  const canvas = el("map");
  const renderer = new Renderer(canvas, style);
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
      for (const ml of tile.decoded.layers || []) {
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
      const r = await fetch(
        `${SEARCH_API}/v1/geocode/forward?q=${encodeURIComponent(q)}` +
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
