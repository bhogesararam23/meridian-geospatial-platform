// Meridian renderer core — WebGL2, independent implementation.
// Consumes Meridian PMTiles (range reads) and dynamic MVT endpoints,
// decodes MVT itself, triangulates, and draws fill/line/circle/symbol
// layers per the Meridian Style Spec v1.
//
// Coordinate flow: MVT extent units -> world-unit [0,1] (y down)
// -> screen px via camera uniforms. All geometry is emitted per frame
// in unit coords; precision is adequate to ~z16 (documented limit).

import { decodeTile } from "./mvt.js";
import { PMTilesReader, httpSource } from "./pmtiles.js";
import { tileUnitBounds, coveringTiles, clampLat, lonLatToUnit,
         unitToLonLat, fitZoomForUnitRect } from "./mercator.js";
import { validateStyle, evalFilter, resolvePaint, resolveLayout }
  from "./style.js";
import { polygonsToTriangles, linesToSegments, pointsToCoords,
         parseColor, extentToUnitFn } from "./geometry.js";
import { decodeTerrarium, hillshade, hillshadeKey,
         metersPerPixel } from "./hillshade.js";
import { textProfile } from "./text.js";
import { placeLabels, labelKey, labelPriority } from "./labels.js";
import { makeGlyphChecker } from "./fontcheck.js";
import { TILE_CACHE_MAX_DEFAULT } from "./tile_cache.js";

const TILE_CACHE_MAX = TILE_CACHE_MAX_DEFAULT;
// Leave browser connections and the gateway auth pool free for search.
// Live NL at zoom 4 started 24 PMTiles loads at once; geocode then
// aborted or returned 503 while the search process later returned 200.
export const TILE_LOAD_CONCURRENCY = 4;

const VS_SOLID = `#version 300 es
precision highp float;
uniform vec2 u_center;   // world-unit center
uniform float u_ppu;     // screen px per world unit
uniform vec2 u_view;     // viewport px
in vec2 a_pos;           // world unit
in vec4 a_color;
out vec4 v_color;
void main() {
  vec2 px = (a_pos - u_center) * u_ppu + u_view * 0.5;
  v_color = a_color;
  gl_Position = vec4(px.x / (u_view.x * 0.5) - 1.0,
                     1.0 - px.y / (u_view.y * 0.5), 0.0, 1.0);
}`;

const FS_SOLID = `#version 300 es
precision highp float;
in vec4 v_color;
out vec4 frag;
void main() { frag = v_color; }`;

const VS_TEXT = `#version 300 es
precision highp float;
uniform vec2 u_center;
uniform float u_ppu;
uniform vec2 u_view;
in vec2 a_pos;
in vec2 a_uv;
in vec4 a_color;
out vec2 v_uv;
out vec4 v_color;
void main() {
  vec2 px = (a_pos - u_center) * u_ppu + u_view * 0.5;
  v_uv = a_uv; v_color = a_color;
  gl_Position = vec4(px.x / (u_view.x * 0.5) - 1.0,
                     1.0 - px.y / (u_view.y * 0.5), 0.0, 1.0);
}`;

const FS_TEXT = `#version 300 es
precision highp float;
uniform sampler2D u_tex;
in vec2 v_uv;
in vec4 v_color;
out vec4 frag;
void main() {
  frag = texture(u_tex, v_uv) * v_color;
}`;

// textured quad (raster + hillshade layers): pos + uv, one sampler,
// per-layer paint adjustments as uniforms
const VS_TEX = `#version 300 es
precision highp float;
uniform vec2 u_center;
uniform float u_ppu;
uniform vec2 u_view;
in vec2 a_pos;
in vec2 a_uv;
out vec2 v_uv;
void main() {
  vec2 px = (a_pos - u_center) * u_ppu + u_view * 0.5;
  v_uv = a_uv;
  gl_Position = vec4(px.x / (u_view.x * 0.5) - 1.0,
                     1.0 - px.y / (u_view.y * 0.5), 0.0, 1.0);
}`;

const FS_TEX = `#version 300 es
precision highp float;
uniform sampler2D u_tex;
uniform float u_brightness;
uniform float u_contrast;
uniform float u_saturation;
uniform float u_opacity;
in vec2 v_uv;
out vec4 frag;
void main() {
  vec4 c = texture(u_tex, v_uv);
  c.rgb *= u_brightness;
  c.rgb = (c.rgb - 0.5) * u_contrast + 0.5;
  float g = dot(c.rgb, vec3(0.299, 0.587, 0.114));
  c.rgb = mix(vec3(g), c.rgb, u_saturation);
  frag = vec4(c.rgb, c.a * u_opacity);
}`;

function sh(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
    throw new Error("shader: " + gl.getShaderInfoLog(s));
  return s;
}

function program(gl, vs, fs) {
  const p = gl.createProgram();
  gl.attachShader(p, sh(gl, gl.VERTEX_SHADER, vs));
  gl.attachShader(p, sh(gl, gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS))
    throw new Error("link: " + gl.getProgramInfoLog(p));
  return p;
}

export class Renderer {
  /**
   * @param {HTMLCanvasElement} canvas
   * @param {object} style    Meridian Style Spec v1 (validated)
   * @param {object} opts     {pmtilesBase?: string, fetchImpl?}
   */
  constructor(canvas, style, opts = {}) {
    this.canvas = canvas;
    this.style = validateStyle(style);
    this.opts = opts;
    // preserveDrawingBuffer: lets tests/diagnostics readPixels after
    // compositing; negligible cost at prototype scale
    this.gl = canvas.getContext("webgl2", { antialias: true,
                                            preserveDrawingBuffer: true });
    if (!this.gl) throw new Error("WebGL2 unavailable");
    this.gl.pixelStorei(this.gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);

    // camera: center in world-unit coords, zoom = "slippy zoom"
    this.center = [0.5, 0.5];
    this.zoom = 1.5;
    this._bounds = null;   // optional constraint [w,s,e,n] unit coords

    // sources
    this.sources = new Map();
    for (const [name, src] of Object.entries(this.style.sources)) {
      this.sources.set(name, this._makeSource(name, src));
    }
    // label text is rasterized per-label through Canvas2D (see
    // _labelBitmap) — the platform text engine provides grapheme
    // clustering, bidi reordering, ligatures, and complex-script
    // shaping for free; the ASCII bitmap atlas was retired in GEO-0009/G

    // programs + buffers
    const gl = this.gl;
    this.progSolid = program(gl, VS_SOLID, FS_SOLID);
    this.progText = program(gl, VS_TEXT, FS_TEXT);
    this.progTex = program(gl, VS_TEX, FS_TEX);
    this.bufSolid = gl.createBuffer();
    this.bufText = gl.createBuffer();
    this.bufTex = gl.createBuffer();
    this.vaoSolid = gl.createVertexArray();
    this.vaoText = gl.createVertexArray();
    this.vaoTex = gl.createVertexArray();
    this._setupVAOs();

    // tile cache: key -> {decoded, bounds, lastUsed, status}
    this.tiles = new Map();
    this._inflight = new Set();
    this._diag = { decodeMs: 0, decodeCount: 0, lastFrameMs: 0 };

    // client-side overlays (routes, isochrones, markers): drawn above
    // all tile layers, never persisted, keyed by caller-supplied id
    this.overlays = new Map();
    this._overlaySeq = 0;
  }

  // ---------------- overlays ----------------
  // spec: {kind:"line", coordinates:[[lon,lat],...],
  //        paint:{color,widthPx,opacity}}
  //   | {kind:"circle", coordinate:[lon,lat],
  //        paint:{color,radiusPx,strokeColor,strokeWidthPx}}
  //   | {kind:"symbol", coordinate:[lon,lat], text,
  //        paint:{color,sizePx}}
  // Coordinates are CRS84 lon/lat; antimeridian-spanning lines are not
  // supported (documented prototype limit).

  addOverlay(spec) {
    const id = spec.id || `ov-${++this._overlaySeq}`;
    this.overlays.set(id, { ...spec });
    return id;
  }

  removeOverlay(id) { return this.overlays.delete(id); }
  clearOverlays() { this.overlays.clear(); }

  // layer visibility management (style order preserved)
  setLayerVisible(id, visible) {
    const l = this.style.layers.find(x => x.id === id);
    if (l) l._hidden = !visible;
    return !!l;
  }
  layerVisibility() {
    return this.style.layers.map(l => ({ id: l.id, type: l.type,
                                        visible: !l._hidden }));
  }

  // Fit the camera so all given [lon,lat] pairs are visible.
  fitBounds(lonlats, padCss = 48) {
    if (!lonlats || !lonlats.length) return;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const c of lonlats) {
      const [x, y] = lonLatToUnit(c[0], clampLat(c[1]));
      x0 = Math.min(x0, x); y0 = Math.min(y0, y);
      x1 = Math.max(x1, x); y1 = Math.max(y1, y);
    }
    const [w, h] = this._cssW && this._cssH
      ? [this._cssW, this._cssH]
      : [this.canvas.width || 800, this.canvas.height || 600];
    this.center = [(x0 + x1) / 2, (y0 + y1) / 2];
    this.zoom = fitZoomForUnitRect(x0, y0, x1, y1, w, h, padCss);
  }

  _makeSource(name, src) {
    const rt = { name, spec: src, reader: null, tiles: new Map() };
    if (src.type === "pmtiles") {
      const url = src.url;
      const getBytes = httpSource(url, { fetchImpl: this.opts.fetchImpl });
      PMTilesReader.open(getBytes).then(r => { rt.reader = r; });
    }
    return rt;
  }

  _setupVAOs() {
    const gl = this.gl;
    // solid: pos(2f) + color(4f) = 6 floats
    gl.bindVertexArray(this.vaoSolid);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufSolid);
    const pS = this.progSolid;
    const aPos = gl.getAttribLocation(pS, "a_pos");
    const aCol = gl.getAttribLocation(pS, "a_color");
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 24, 0);
    gl.enableVertexAttribArray(aCol);
    gl.vertexAttribPointer(aCol, 4, gl.FLOAT, false, 24, 8);
    // text: pos(2) + uv(2) + color(4) = 8 floats
    gl.bindVertexArray(this.vaoText);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufText);
    const pT = this.progText;
    const tPos = gl.getAttribLocation(pT, "a_pos");
    const tUV = gl.getAttribLocation(pT, "a_uv");
    const tCol = gl.getAttribLocation(pT, "a_color");
    gl.enableVertexAttribArray(tPos);
    gl.vertexAttribPointer(tPos, 2, gl.FLOAT, false, 32, 0);
    gl.enableVertexAttribArray(tUV);
    gl.vertexAttribPointer(tUV, 2, gl.FLOAT, false, 32, 8);
    gl.enableVertexAttribArray(tCol);
    gl.vertexAttribPointer(tCol, 4, gl.FLOAT, false, 32, 16);
    // tex: pos(2) + uv(2) = 4 floats
    gl.bindVertexArray(this.vaoTex);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufTex);
    const pX = this.progTex;
    const xPos = gl.getAttribLocation(pX, "a_pos");
    const xUV = gl.getAttribLocation(pX, "a_uv");
    gl.enableVertexAttribArray(xPos);
    gl.vertexAttribPointer(xPos, 2, gl.FLOAT, false, 16, 0);
    gl.enableVertexAttribArray(xUV);
    gl.vertexAttribPointer(xUV, 2, gl.FLOAT, false, 16, 8);
    gl.bindVertexArray(null);
  }

  // ---------------- camera ----------------

  setCenter(lon, lat) {
    this.center = lonLatToUnit(lon, clampLat(lat));
  }

  getCenterLonLat() {
    return unitToLonLat(this.center[0], this.center[1]);
  }

  zoomIn(d = 1) { this.zoom = Math.min(18, this.zoom + d); }
  zoomOut(d = 1) { this.zoom = Math.max(0, this.zoom - d); }
  setZoom(z) { this.zoom = Math.max(0, Math.min(18, z)); }

  resize(cssW, cssH, dpr = 1) {
    this._cssW = cssW; this._cssH = cssH; this._dpr = dpr;
    this.canvas.width = Math.round(cssW * dpr);
    this.canvas.height = Math.round(cssH * dpr);
    this.view = [this.canvas.width, this.canvas.height];
    this.gl.viewport(0, 0, this.canvas.width, this.canvas.height);
  }

  // ---------------- tiles ----------------

  _tileZoomFor(src) {
    const z = Math.round(this.zoom);
    return Math.max(src.minzoom ?? 0, Math.min(src.maxzoom ?? 14, z));
  }

  _visibleUnitRect() {
    const [w, h] = this.view || [this.canvas.width, this.canvas.height];
    const scale = 256 * 2 ** this.zoom * (this._dpr || 1); // canvas px/unit
    const halfW = w / scale / 2, halfH = h / scale / 2;
    return [this.center[0] - halfW, this.center[1] - halfH,
            this.center[0] + halfW, this.center[1] + halfH];
  }

  async _ensureTiles() {
    const rect = this._visibleUnitRect();
    const needed = new Set();
    for (const [sname, rt] of this.sources) {
      const spec = rt.spec;
      // skip sources the camera can't see: below minzoom the source
      // would need thousands of parent tiles; above maxzoom the
      // clamped tiles still cover the (small) viewport fine.
      const sMin = spec.minzoom ?? spec.min_zoom ?? 0;
      const sMax = spec.maxzoom ?? spec.max_zoom ?? 14;
      if (this.zoom < sMin || this.zoom > sMax + 2) continue;
      const tz = this._tileZoomFor(spec);
      for (const [z, x, y] of coveringTiles(tz, rect[0], rect[1],
                                            rect[2], rect[3])) {
        needed.add(`${sname}:${z}/${x}/${y}`);
        const ck = `${sname}:${z}/${x}/${y}`;
        if (this.tiles.has(ck)) { this.tiles.get(ck).lastUsed = now(); continue; }
        if (this._inflight.has(ck)) continue;
        if (this._inflight.size >= TILE_LOAD_CONCURRENCY) continue;
        this._inflight.add(ck);
        this._loadTile(rt, sname, z, x, y, ck).finally(() =>
          this._inflight.delete(ck));
      }
    }
    // LRU evict — drop GL resources via _dropTile (not Map.delete alone).
    this._evictTilesIfNeeded();
  }

  _evictTilesIfNeeded() {
    if (this.tiles.size <= TILE_CACHE_MAX) return;
    const byAge = [...this.tiles.entries()]
      .sort((a, b) => a[1].lastUsed - b[1].lastUsed);
    for (const [k] of byAge.slice(0, this.tiles.size - TILE_CACHE_MAX))
      this._dropTile(k);
  }

  // remove a tile entry and release any GL resources it holds
  _dropTile(ck) {
    const t = this.tiles.get(ck);
    if (!t) return;
    if (t.texture) this.gl.deleteTexture(t.texture);
    if (t.hill) for (const h of Object.values(t.hill))
      this.gl.deleteTexture(h.tex);
    if (t.image && typeof t.image.close === "function") t.image.close();
    this.tiles.delete(ck);
  }

  async _loadTile(rt, sname, z, x, y, ck) {
    const t0 = performance.now();
    try {
      let data = null;
      if (rt.spec.type === "pmtiles") {
        if (!rt.reader) {
          // archive still opening — don't cache; next frame retries
          this._dropTile(ck);
          return;
        }
        const t = await rt.reader.getTile(z, x, y);
        data = t ? t.data : null;
      } else if (rt.spec.type === "raster" || rt.spec.type === "dem") {
        const tpl = rt.spec.tiles[0]
          .replace("{z}", z).replace("{x}", x).replace("{y}", y);
        const res = await (this.opts.fetchImpl || fetch)(tpl);
        if (!res.ok) { this.tiles.set(ck, { status: "empty" }); return; }
        const bmp = await createImageBitmap(await res.blob());
        if (rt.spec.type === "dem") {
          // extract elevation once (terrarium PNG -> Float32 metres);
          // hillshade textures are derived per style params at render
          const cv = document.createElement("canvas");
          cv.width = bmp.width; cv.height = bmp.height;
          const cx = cv.getContext("2d",
                                   { willReadFrequently: true });
          cx.drawImage(bmp, 0, 0);
          bmp.close();
          const img = cx.getImageData(0, 0, cv.width, cv.height);
          this.tiles.set(ck, {
            status: "ready", kind: "dem",
            elev: decodeTerrarium(img.data, img.width, img.height),
            demW: img.width, demH: img.height,
            bounds: tileUnitBounds(z, x, y), lastUsed: now() });
        } else {
          this.tiles.set(ck, { status: "ready", image: bmp,
                               kind: "raster",
                               bounds: tileUnitBounds(z, x, y),
                               lastUsed: now() });
        }
        this._diag.decodeMs += performance.now() - t0;
        this._diag.decodeCount++;
        return;
      } else {
        const tpl = rt.spec.tiles[0]
          .replace("{z}", z).replace("{x}", x).replace("{y}", y);
        const res = await (this.opts.fetchImpl || fetch)(tpl);
        if (res.ok) data = new Uint8Array(await res.arrayBuffer());
      }
      if (!data) { this.tiles.set(ck, { status: "empty" }); return; }
      const decoded = decodeTile(data);
      const bounds = tileUnitBounds(z, x, y);
      this.tiles.set(ck, { status: "ready", decoded, bounds,
                           lastUsed: now() });
      this._diag.decodeMs += performance.now() - t0;
      this._diag.decodeCount++;
    } catch (e) {
      // transient failures (network, corrupt tile) must not poison the
      // cache — drop the entry so the next frame retries
      this._dropTile(ck);
      this._diag.lastError = String(e);
      this._diag.errors = (this._diag.errors || 0) + 1;
    }
  }

  // ---------------- frame ----------------

  render() {
    const gl = this.gl;
    const t0 = performance.now();
    this._ensureTiles();

    const bg = parseColor(this.style.background || "#ffffff");
    gl.clearColor(bg[0], bg[1], bg[2], bg[3]);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    const [w, h] = this.view || [this.canvas.width, this.canvas.height];
    const dpr = this._dpr || 1;
    const ppu = 256 * 2 ** this.zoom * dpr;   // canvas px per unit
    const zoom = this.zoom;

    const solidVerts = [];
    const textVerts = [];
    const labels = [];   // {ax,ay(unit), text, sizePx, color, halo, order}
    const imagery = [];  // ordered raster/hillshade passes w/ solid marks

    // iterate style layers bottom->top for correct paint order
    let layerIdx = 0;
    for (const layer of this.style.layers) {
      if (layer._hidden) continue;
      const zMin = layer["minzoom"] ?? 0, zMax = layer["maxzoom"] ?? 14;
      if (zoom < zMin || zoom > zMax) { layerIdx++; continue; }
      const rt = this.sources.get(layer.source);
      if (!rt) { layerIdx++; continue; }
      const tz = this._tileZoomFor(rt.spec);
      const rect = this._visibleUnitRect();
      if (layer.type === "raster" || layer.type === "hillshade") {
        imagery.push({ layer, rt, tz, rect,
                       solidMark: solidVerts.length });
        layerIdx++;
        continue;
      }
      outer:
      for (const [z, x, y] of coveringTiles(tz, rect[0], rect[1],
                                            rect[2], rect[3])) {
        const ck = `${layer.source}:${z}/${x}/${y}`;
        const tile = this.tiles.get(ck);
        if (!tile || tile.status !== "ready") continue;
        const mvtLayer = (tile.decoded.layers || [])
          .find(l => l.name === (layer["source-layer"] || l.name));
        if (!mvtLayer) continue;
        const toUnit = extentToUnitFn(tile.bounds, mvtLayer.extent);
        for (const feat of mvtLayer.features) {
          const props = feat.properties || {};
          if (!evalFilter(layer.filter, props, zoom)) continue;
          const paint = resolvePaint(layer, props, zoom);
          const layout = resolveLayout(layer, props, zoom);
          this._emitFeature(layer, layer.type, paint, layout, feat,
                            toUnit, ppu, solidVerts, textVerts, labels,
                            layerIdx);
        }
      }
      layerIdx++;
    }

    // client overlays draw above every tile layer
    this._emitOverlays(solidVerts, labels, ppu);

    // resolve label collisions in screen space, emit survivors
    this._emitLabels(labels, textVerts, ppu);

    // upload + draw in style order: vector segments interleaved with
    // imagery passes at their recorded positions; text always last
    let prev = 0;
    for (const im of imagery) {
      this._drawSolidRange(solidVerts, prev, im.solidMark, ppu, w, h);
      this._drawImageryLayer(im, ppu, w, h);
      prev = im.solidMark;
    }
    this._drawSolidRange(solidVerts, prev, solidVerts.length, ppu, w, h);

    gl.useProgram(this.progText);
    this._setCamUniforms(this.progText, w, h, ppu);
    gl.activeTexture(gl.TEXTURE0);
    if (!this._uTexLoc)
      this._uTexLoc = gl.getUniformLocation(this.progText, "u_tex");
    gl.uniform1i(this._uTexLoc, 0);
    gl.bindVertexArray(this.vaoText);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufText);
    const text = new Float32Array(textVerts);
    gl.bufferData(gl.ARRAY_BUFFER, text, gl.DYNAMIC_DRAW);
    if (text.length) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      for (const run of this._labelRuns || []) {
        gl.bindTexture(gl.TEXTURE_2D, run.tex);
        gl.drawArrays(gl.TRIANGLES, run.start, run.count);
      }
    }
    gl.bindVertexArray(null);

    this._diag.lastFrameMs = performance.now() - t0;
    this._diag.tilesReady = [...this.tiles.values()]
      .filter(t => t.status === "ready").length;
    this._diag.tilesPending = this._inflight.size;
    return this._diag;
  }

  _setCamUniforms(prog, w, h, ppu) {
    const gl = this.gl;
    gl.uniform2f(gl.getUniformLocation(prog, "u_center"),
                 this.center[0], this.center[1]);
    gl.uniform1f(gl.getUniformLocation(prog, "u_ppu"), ppu);
    gl.uniform2f(gl.getUniformLocation(prog, "u_view"), w, h);
  }

  _drawSolidRange(solidVerts, from, to, ppu, w, h) {
    if (to <= from) return;
    const gl = this.gl;
    gl.useProgram(this.progSolid);
    this._setCamUniforms(this.progSolid, w, h, ppu);
    gl.bindVertexArray(this.vaoSolid);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufSolid);
    const solid = new Float32Array(solidVerts.slice(from, to));
    gl.bufferData(gl.ARRAY_BUFFER, solid, gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.TRIANGLES, 0, solid.length / 6);
  }

  // ---------------- raster / terrain (style v2) ----------------

  _rasterTexture(tile) {
    if (!tile.texture) {
      const gl = this.gl;
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA,
                    gl.UNSIGNED_BYTE, tile.image);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER,
                       gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER,
                       gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S,
                       gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T,
                       gl.CLAMP_TO_EDGE);
      tile.texture = tex;
    }
    return tile.texture;
  }

  _hillTexture(tile, layer, tz) {
    const paint = resolvePaint(layer, {}, this.zoom);
    // ground resolution: Web-Mercator isotropic metres/px at tile
    // centre latitude (corrects the old fixed cellDeg approximation)
    const [bx0, by0, bx1, by1] = tile.bounds;
    const [, clat] = unitToLonLat((bx0 + bx1) / 2, (by0 + by1) / 2);
    const mpp = metersPerPixel(clat, tz, tile.demW);
    const cellDegOverride = paint["hillshade-cell-deg"];
    const params = {
      azimuthDeg: paint["hillshade-azimuth"] ?? 315,
      altitudeDeg: paint["hillshade-altitude"] ?? 45,
      exaggeration: paint["hillshade-exaggeration"] ?? 1,
      metersPerPixel: cellDegOverride !== undefined
        ? cellDegOverride * 111319.490793 *
          Math.cos(clat * Math.PI / 180)
        : mpp,
      shadowColor: _rgb255(paint["hillshade-shadow-color"]),
      highlightColor: _rgb255(paint["hillshade-highlight-color"]),
      accentColor: _rgb255(paint["hillshade-accent-color"]),
    };
    const key = hillshadeKey(params);
    tile.hill ||= {};
    let h = tile.hill[key];
    if (!h) {
      const gl = this.gl;
      const sh = hillshade(tile.elev, tile.demW, tile.demH, params);
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA,
                    gl.UNSIGNED_BYTE,
                    new ImageData(sh.data, sh.w, sh.h));
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER,
                       gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER,
                       gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S,
                       gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T,
                       gl.CLAMP_TO_EDGE);
      h = { tex };
      tile.hill[key] = h;
    }
    return h.tex;
  }

  _drawImageryLayer(im, ppu, w, h) {
    const gl = this.gl;
    const layer = im.layer;
    const isHill = layer.type === "hillshade";
    const paint = resolvePaint(layer, {}, this.zoom);
    gl.useProgram(this.progTex);
    this._setCamUniforms(this.progTex, w, h, ppu);
    const u = n => gl.getUniformLocation(this.progTex, n);
    gl.uniform1f(u("u_brightness"),
                 isHill ? 1 : (paint["raster-brightness"] ?? 1));
    gl.uniform1f(u("u_contrast"),
                 isHill ? 1 : (paint["raster-contrast"] ?? 1));
    gl.uniform1f(u("u_saturation"),
                 isHill ? 1 : (paint["raster-saturation"] ?? 1));
    gl.uniform1f(u("u_opacity"),
                 (isHill ? paint["hillshade-opacity"]
                  : paint["raster-opacity"]) ?? 1);
    gl.uniform1i(u("u_tex"), 0);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindVertexArray(this.vaoTex);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bufTex);
    for (const [z, x, y] of coveringTiles(im.tz, im.rect[0], im.rect[1],
                                          im.rect[2], im.rect[3])) {
      const ck = `${layer.source}:${z}/${x}/${y}`;
      const tile = this.tiles.get(ck);
      if (!tile || tile.status !== "ready" || !tile.bounds) continue;
      const tex = isHill ? this._hillTexture(tile, layer, im.tz)
                         : this._rasterTexture(tile);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      const [x0, y0, x1, y1] = tile.bounds;
      // two triangles; uv flipped vertically (textures uploaded with
      // UNPACK_FLIP_Y so v=1 is the tile's north edge)
      const v = [
        x0, y0, 0, 1,  x1, y0, 1, 1,  x1, y1, 1, 0,
        x0, y0, 0, 1,  x1, y1, 1, 0,  x0, y1, 0, 0,
      ];
      gl.bufferData(gl.ARRAY_BUFFER,
                    new Float32Array(v), gl.DYNAMIC_DRAW);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    gl.bindVertexArray(null);
  }

  _emitFeature(layer, type, paint, layout, feat, toUnit, ppu,
                solidVerts, textVerts, labels, layerIdx) {
    const geom = feat.geometry;
    // geometry-type guard: a layer must only consume matching geometry.
    // Without this, a line layer fed polygons silently draws ring
    // outlines and circle/symbol on polygons emits garbage anchors.
    const want = { fill: "POLYGON", line: "LINESTRING",
                   circle: "POINT", symbol: "POINT" }[type];
    if (want && feat.type !== want) return;
    const col = (c, aMul = 1) => {
      const c4 = parseColor(c ?? "#000");
      return [c4[0], c4[1], c4[2], (c4[3] ?? 1) * aMul];
    };
    const pushTri = (verts, color) => {
      for (let i = 0; i < verts.length; i += 2) {
        solidVerts.push(verts[i], verts[i + 1], color[0], color[1],
                        color[2], color[3]);
      }
    };
    if (type === "fill" && geom) {
      // decoded polygon: [polygon,...]; polygon=[ring,...]; ring=[[x,y]..]
      const polys = Array.isArray(geom) && Array.isArray(geom[0]) &&
        Array.isArray(geom[0][0]) && typeof geom[0][0][0] === "number"
        ? [geom]                                   // single polygon
        : geom;                                    // multipolygon list
      const tris = polygonsToTriangles(polys, toUnit);
      const color = col(paint["fill-color"], paint["fill-opacity"] ?? 1);
      for (let i = 0; i + 5 < tris.length; i += 6) {
        solidVerts.push(tris[i], tris[i + 1], ...color,
                        tris[i + 2], tris[i + 3], ...color,
                        tris[i + 4], tris[i + 5], ...color);
      }
      return;
    }
    if (type === "line" && geom) {
      const segs = linesToSegments(geom, toUnit);
      const wPx = paint["line-width"] ?? 1;
      const wUnit = wPx / ppu;
      const opacity = paint["line-opacity"] ?? 1;
      const color = col(paint["line-color"], opacity);
      for (const [ax, ay, bx, by] of segs) {
        const dx = bx - ax, dy = by - ay;
        const len = Math.hypot(dx, dy);
        if (len === 0) continue;
        const nx = -dy / len * wUnit / 2, ny = dx / len * wUnit / 2;
        // quad: a+n, b+n, a-n, b-n, b+n? two triangles
        const v = [
          ax + nx, ay + ny, bx + nx, by + ny, ax - nx, ay - ny,
          bx + nx, by + ny, bx - nx, by - ny, ax - nx, ay - ny,
        ];
        for (let i = 0; i < v.length; i += 2)
          solidVerts.push(v[i], v[i + 1], ...color);
      }
      return;
    }
    if (type === "circle" && geom) {
      const pts = pointsToCoords(geom, toUnit);
      const rPx = paint["circle-radius"] ?? 3;
      const rUnit = rPx / ppu;
      const fill = col(paint["circle-color"], paint["circle-opacity"] ?? 1);
      const strokeW = paint["circle-stroke-width"] ?? 0;
      const stroke = col(paint["circle-stroke-color"] ?? "#000",
                         paint["circle-stroke-opacity"] ?? 1);
      const N = 12;
      for (const [cx, cy] of pts) {
        const ring = [];
        for (let i = 0; i < N; i++) {
          const a = i / N * Math.PI * 2;
          ring.push([cx + Math.cos(a) * rUnit, cy + Math.sin(a) * rUnit]);
        }
        // fan triangles center->ring (fill)
        for (let i = 0; i < N; i++) {
          const [x1, y1] = ring[i], [x2, y2] = ring[(i + 1) % N];
          solidVerts.push(cx, cy, ...fill, x1, y1, ...fill, x2, y2, ...fill);
        }
        if (strokeW > 0) {
          const sw = strokeW / ppu;
          for (let i = 0; i < N; i++) {
            const [x1, y1] = ring[i], [x2, y2] = ring[(i + 1) % N];
            // cheap stroke: outer ring scaled — draw as thin quad strip
            const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
            const ox = (mx - cx), oy = (my - cy);
            const ol = Math.hypot(ox, oy) || 1;
            const ex1 = x1 + ox / ol * sw, ey1 = y1 + oy / ol * sw;
            const ex2 = x2 + ox / ol * sw, ey2 = y2 + oy / ol * sw;
            const ix1 = cx + (x1 - cx) * (1 - sw / rUnit);
            const iy1 = cy + (y1 - cy) * (1 - sw / rUnit);
            const ix2 = cx + (x2 - cx) * (1 - sw / rUnit);
            const iy2 = cy + (y2 - cy) * (1 - sw / rUnit);
            solidVerts.push(
              ix1, iy1, ...stroke, ex1, ey1, ...stroke, ix2, iy2, ...stroke,
              ex1, ey1, ...stroke, ex2, ey2, ...stroke, ix2, iy2, ...stroke);
          }
        }
      }
      return;
    }
    if (type === "symbol" && geom) {
      const pts = pointsToCoords(geom, toUnit);
      const field = layout["text-field"];
      if (field === undefined || field === null || field === "") return;
      const text = String(field);
      if (!text) return;
      const sizePx = layout["text-size"] ?? 12;
      const allowOverlap = !!layout["text-allow-overlap"];
      const color = parseColor(paint["text-color"] ?? "#000");
      const haloW = paint["text-halo-width"] ?? 0;
      const halo = parseColor(paint["text-halo-color"] ?? "#fff");
      // higher text-priority wins a collision. Population alone let
      // ADM2 "Gemeente Amsterdam" suppress the PPLC city label.
      const pr = Number(layout["text-priority"]);
      const population = Number.isFinite(pr) ? pr : 0;
      const priority = labelPriority(feat.properties?.feature_code,
                                     population);
      for (const [ux, uy] of pts) {
        labels.push({ ux, uy, text, sizePx, color, halo, haloW,
                      allowOverlap, order: layerIdx, priority });
      }
    }
  }

  _emitOverlays(solidVerts, labels, ppu) {
    const dpr = this._dpr || 1;
    for (const ov of this.overlays.values()) {
      const paint = ov.paint || {};
      if (ov.kind === "line" && ov.coordinates?.length > 1) {
        const pts = ov.coordinates.map(
          c => lonLatToUnit(c[0], clampLat(c[1])));
        const wUnit = (paint.widthPx ?? 4) * dpr / ppu;
        const c = parseColor(paint.color ?? "#e63946");
        const color = [c[0], c[1], c[2], (c[3] ?? 1) *
                       (paint.opacity ?? 1)];
        for (let i = 0; i + 1 < pts.length; i++) {
          const [ax, ay] = pts[i], [bx, by] = pts[i + 1];
          const dx = bx - ax, dy = by - ay;
          const len = Math.hypot(dx, dy);
          if (len === 0) continue;
          const nx = -dy / len * wUnit / 2, ny = dx / len * wUnit / 2;
          const v = [ax + nx, ay + ny, bx + nx, by + ny,
                     ax - nx, ay - ny,
                     bx + nx, by + ny, bx - nx, by - ny,
                     ax - nx, ay - ny];
          for (let j = 0; j < v.length; j += 2)
            solidVerts.push(v[j], v[j + 1], ...color);
        }
      } else if (ov.kind === "circle" && ov.coordinate) {
        const [ux, uy] = lonLatToUnit(ov.coordinate[0],
                                      clampLat(ov.coordinate[1]));
        const rUnit = (paint.radiusPx ?? 6) * dpr / ppu;
        const c = parseColor(paint.color ?? "#e63946");
        const fill = [c[0], c[1], c[2],
                      (c[3] ?? 1) * (paint.opacity ?? 1)];
        const N = 16;
        const ring = [];
        for (let i = 0; i < N; i++) {
          const a = i / N * Math.PI * 2;
          ring.push([ux + Math.cos(a) * rUnit,
                     uy + Math.sin(a) * rUnit]);
        }
        for (let i = 0; i < N; i++) {
          const [x1, y1] = ring[i], [x2, y2] = ring[(i + 1) % N];
          solidVerts.push(ux, uy, ...fill, x1, y1, ...fill,
                          x2, y2, ...fill);
        }
        const sw = (paint.strokeWidthPx ?? 0) * dpr / ppu;
        if (sw > 0 && rUnit > sw) {
          const sc = parseColor(paint.strokeColor ?? "#ffffff");
          const stroke = [sc[0], sc[1], sc[2], sc[3] ?? 1];
          const ro = 1 + sw / rUnit, ri = 1 - sw / rUnit;
          for (let i = 0; i < N; i++) {
            const j = (i + 1) % N;
            const [x1, y1] = ring[i], [x2, y2] = ring[j];
            const o1x = ux + (x1 - ux) * ro, o1y = uy + (y1 - uy) * ro;
            const o2x = ux + (x2 - ux) * ro, o2y = uy + (y2 - uy) * ro;
            const i1x = ux + (x1 - ux) * ri, i1y = uy + (y1 - uy) * ri;
            const i2x = ux + (x2 - ux) * ri, i2y = uy + (y2 - uy) * ri;
            solidVerts.push(
              i1x, i1y, ...stroke, o1x, o1y, ...stroke,
              i2x, i2y, ...stroke,
              o1x, o1y, ...stroke, o2x, o2y, ...stroke,
              i2x, i2y, ...stroke);
          }
        }
      } else if (ov.kind === "symbol" && ov.coordinate && ov.text) {
        const [ux, uy] = lonLatToUnit(ov.coordinate[0],
                                      clampLat(ov.coordinate[1]));
        const c = parseColor(paint.color ?? "#ffffff");
        labels.push({ ux, uy, text: String(ov.text),
                      sizePx: paint.sizePx ?? 13,
                      color: c, halo: [0, 0, 0, 1], haloW: 2,
                      allowOverlap: true, order: 9999 });
      }
    }
  }

  // ---- label rasterization (GEO-0009/G) ----
  // Labels are rasterized through Canvas2D: the platform text engine
  // provides grapheme clustering, bidi reordering, ligatures, and
  // complex-script (Arabic/Indic/...) shaping — none of which a
  // hand-rolled glyph pipeline can do honestly. Each unique
  // (text,size,color,halo) is rasterized once into a cached texture.

  _labelCtx2d() {
    if (!this._lctx) {
      const c = document.createElement("canvas");
      this._lctx = c.getContext("2d");
    }
    return this._lctx;
  }

  _labelFont(sizePx) {
    const fpx = Math.max(1, Math.round(sizePx * (this._dpr || 1)));
    return { fpx, font: `${fpx}px system-ui, -apple-system, "Segoe UI", ` +
                          `sans-serif` };
  }

  _measureLabel(text, sizePx) {
    const dpr = this._dpr || 1;
    const ctx = this._labelCtx2d();
    const { fpx, font } = this._labelFont(sizePx);
    ctx.font = font;
    const m = ctx.measureText(text);
    const asc = m.actualBoundingBoxAscent ?? fpx * 0.8;
    const desc = m.actualBoundingBoxDescent ?? fpx * 0.2;
    return { w: m.width / dpr, h: (asc + desc) / dpr };
  }

  _labelBitmap(text, sizePx, color, halo, haloW) {
    const gl = this.gl;
    const dpr = this._dpr || 1;
    const { fpx, font } = this._labelFont(sizePx);
    const fg = _cssColor(color), hg = _cssColor(halo);
    const hw = haloW ?? 0;
    const key = labelKey(text, fpx, fg, hg, hw);
    const cache = this._labelCache || (this._labelCache = new Map());
    const hit = cache.get(key);
    if (hit) return hit;
    const ctx = this._labelCtx2d();
    ctx.font = font;
    const m = ctx.measureText(text);
    const asc = m.actualBoundingBoxAscent ?? fpx * 0.8;
    const desc = m.actualBoundingBoxDescent ?? fpx * 0.2;
    const pad = Math.ceil(hw * dpr) + 2;
    const w = Math.max(1, Math.ceil(m.width) + pad * 2);
    const h = Math.max(1, Math.ceil(asc + desc) + pad * 2);
    const cv = document.createElement("canvas");
    cv.width = w; cv.height = h;
    const c2 = cv.getContext("2d");
    c2.font = font;
    c2.textBaseline = "alphabetic";
    const bx = pad, by = pad + asc;
    if (hw > 0) {
      c2.lineJoin = "round";
      c2.lineWidth = hw * dpr;
      c2.strokeStyle = hg;
      c2.strokeText(text, bx, by);
    }
    c2.fillStyle = fg;
    c2.fillText(text, bx, by);
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA,
                  gl.UNSIGNED_BYTE, cv);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const bmp = { tex, w, h };
    cache.set(key, bmp);
    if (cache.size > 256) {           // bounded LRU-ish eviction
      const oldest = cache.keys().next().value;
      gl.deleteTexture(cache.get(oldest).tex);
      cache.delete(oldest);
    }
    return bmp;
  }

  _emitLabels(labels, textVerts, ppu) {
    this._labelRuns = [];
    if (!labels.length) return;
    const [w, h] = this.view;
    const dpr = this._dpr || 1;
    const placed = placeLabels(
      labels, (t, s) => this._measureLabel(t, s),
      { center: this.center, zoom: this.zoom,
        viewCssW: w / dpr, viewCssH: h / dpr });
    // introspection for tests/diagnostics (small: one entry per candidate)
    this._lastPlacedLabels = placed.map(p => ({ text: p.label.text,
                                                box: p.box }));
    this._lastCandidates = labels.map(l => ({ text: l.text, ux: l.ux, uy: l.uy,
      sizePx: l.sizePx, priority: l.priority ?? 0, order: l.order }));
    for (const { label: lb } of placed) {
      // coverage disclosure: a script counts as rendered only if its glyphs
      // exist in the host fonts — tofu boxes are reported separately
      const gm = this._glyphs().check(lb.text);
      for (const s of textProfile(lb.text).scripts) {
        if (gm.scripts.includes(s)) (this._missingScripts ??= new Set()).add(s);
        else (this._seenScripts ??= new Set()).add(s);
      }
      // one textured quad per label, centered on the anchor; halo and
      // color are baked into the rasterized bitmap
      const bmp = this._labelBitmap(lb.text, lb.sizePx, lb.color,
                                    lb.halo, lb.haloW);
      const qw = bmp.w / ppu, qh = bmp.h / ppu;
      const x0 = lb.ux - qw / 2, x1 = lb.ux + qw / 2;
      const y0 = lb.uy - qh / 2, y1 = lb.uy + qh / 2;
      const start = textVerts.length / 8;
      const c = [1, 1, 1, 1];
      textVerts.push(
        x0, y0, 0, 0, ...c,  x1, y0, 1, 0, ...c,  x1, y1, 1, 1, ...c,
        x0, y0, 0, 0, ...c,  x1, y1, 1, 1, ...c,  x0, y1, 0, 1, ...c);
      this._labelRuns.push({ tex: bmp.tex, start, count: 6 });
    }
  }

  _glyphs() {
    return this._glyphChecker ??= makeGlyphChecker(
      (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; });
  }

  /** Scripts whose label glyphs were absent from the host fonts (rendered as
   *  tofu boxes). Not included in textCoverage(). */
  textMissing() {
    return [...(this._missingScripts ?? new Set())].sort();
  }

  /** Sorted list of scripts observed in rendered labels (G coverage). */
  textCoverage() {
    return [...(this._seenScripts ?? new Set())].sort();
  }
}

function _cssColor(c) {
  if (!c) return "#000";
  const r = Math.round(Math.min(255, Math.max(0, (c[0] ?? 0) * 255)));
  const g = Math.round(Math.min(255, Math.max(0, (c[1] ?? 0) * 255)));
  const b = Math.round(Math.min(255, Math.max(0, (c[2] ?? 0) * 255)));
  const a = c.length > 3 ? c[3] : 1;
  return a >= 1 ? `rgb(${r},${g},${b})`
                : `rgba(${r},${g},${b},${Math.max(0, Math.min(1, a))})`;
}

function now() { return Date.now(); }

// style color string -> [r,g,b] 0-255 for hillshade.js, or null
function _rgb255(c) {
  if (c === undefined || c === null) return null;
  const p = parseColor(c);
  return [Math.round(p[0] * 255), Math.round(p[1] * 255),
          Math.round(p[2] * 255)];
}
