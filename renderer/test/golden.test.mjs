// Golden rendering check — deterministic software rasterizer.
// Replicates the engine's decode -> unit-space -> triangulate path and
// rasterizes fills/lines/points into a fixed-size bitmap, then hashes
// the pixels. This is the "equivalent reproducible visual check" for
// environments without GPU/browser (CI). The hash is a golden value:
// any change in decoding, projection, triangulation or style output
// that alters pixels fails the test.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { decodeTile } from "../src/mvt.js";
import { polygonsToTriangles, linesToSegments, pointsToCoords,
         extentToUnitFn } from "../src/geometry.js";
import { tileUnitBounds } from "../src/mercator.js";

const W = 64, H = 64;

function rasterize(tileBuf, zxy, styleLayers) {
  const px = new Uint8Array(W * H * 4);
  const bg = [16, 24, 40, 255];
  for (let i = 0; i < W * H; i++)
    px.set(bg, i * 4);
  const d = decodeTile(tileBuf);
  const bounds = tileUnitBounds(...zxy);
  const [bx0, by0, bx1, by1] = bounds;
  const toPx = (ux, uy) => [
    Math.round((ux - bx0) / (bx1 - bx0) * (W - 1)),
    Math.round((uy - by0) / (by1 - by0) * (H - 1))];
  const blend = (x, y, r, g, b, a) => {
    if (x < 0 || y < 0 || x >= W || y >= H) return;
    const o = (y * W + x) * 4;
    px[o] = Math.round(px[o] * (1 - a) + r * a);
    px[o + 1] = Math.round(px[o + 1] * (1 - a) + g * a);
    px[o + 2] = Math.round(px[o + 2] * (1 - a) + b * a);
    px[o + 3] = 255;
  };
  for (const layer of d.layers) {
    const sl = styleLayers.find(s => s["source-layer"] === layer.name);
    if (!sl) continue;
    const toUnit = extentToUnitFn(bounds, layer.extent);
    for (const f of layer.features) {
      const paint = sl.paint;
      if (sl.type === "fill" && f.type === "POLYGON") {
        const col = hex(paint["fill-color"]);
        const op = paint["fill-opacity"] ?? 1;
        const tris = polygonsToTriangles(f.geometry, toUnit);
        for (let i = 0; i + 5 < tris.length; i += 6) {
          const t = [[tris[i], tris[i+1]], [tris[i+2], tris[i+3]],
                     [tris[i+4], tris[i+5]]].map(p => toPx(...p));
          fillTri(px, W, H, t, col, op, blend);
        }
      } else if (sl.type === "line" && f.type === "LINESTRING") {
        const col = hex(paint["line-color"]);
        for (const [ax, ay, bx, by] of linesToSegments(f.geometry, toUnit)) {
          const [x0, y0] = toPx(ax, ay), [x1, y1] = toPx(bx, by);
          drawLine(px, W, H, x0, y0, x1, y1, col,
                   (paint["line-opacity"] ?? 1));
        }
      } else if (sl.type === "circle" && f.type === "POINT") {
        const col = hex(paint["circle-color"]);
        const r = paint["circle-radius"] ?? 3;
        for (const [ux, uy] of pointsToCoords(f.geometry, toUnit)) {
          const [cx, cy] = toPx(ux, uy);
          for (let dy = -r; dy <= r; dy++)
            for (let dx = -r; dx <= r; dx++)
              if (dx * dx + dy * dy <= r * r) blend(cx + dx, cy + dy,
                col[0], col[1], col[2], paint["circle-opacity"] ?? 1);
        }
      }
    }
  }
  return px;
}

function hex(c) {
  const n = parseInt(String(c).slice(1), 16);
  return [(n >> 16 & 255), (n >> 8 & 255), (n & 255)];
}

function fillTri(px, W, H, t, col, op, blend) {
  const [a, b, c] = t;
  const minX = Math.max(0, Math.min(a[0], b[0], c[0]));
  const maxX = Math.min(W - 1, Math.max(a[0], b[0], c[0]));
  const minY = Math.max(0, Math.min(a[1], b[1], c[1]));
  const maxY = Math.min(H - 1, Math.max(a[1], b[1], c[1]));
  const d = (p, q, r) => (p[0] - r[0]) * (q[1] - r[1]) -
                        (q[0] - r[0]) * (p[1] - r[1]);
  const area = d(a, b, c);
  if (area === 0) return;
  for (let y = minY; y <= maxY; y++)
    for (let x = minX; x <= maxX; x++) {
      const p = [x + 0.5, y + 0.5];
      const w0 = d(b, c, p) / area, w1 = d(c, a, p) / area,
            w2 = d(a, b, p) / area;
      if (w0 >= 0 && w1 >= 0 && w2 >= 0)
        blend(x, y, col[0], col[1], col[2], op);
    }
}

function drawLine(px, W, H, x0, y0, x1, y1, col, op) {
  const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const x = Math.round(x0 + (x1 - x0) * t),
          y = Math.round(y0 + (y1 - y0) * t);
    if (x >= 0 && y >= 0 && x < W && y < H) {
      const o = (y * W + x) * 4;
      px[o] = Math.round(px[o] * (1 - op) + col[0] * op);
      px[o + 1] = Math.round(px[o + 1] * (1 - op) + col[1] * op);
      px[o + 2] = Math.round(px[o + 2] * (1 - op) + col[2] * op);
      px[o + 3] = 255;
    }
  }
}

const buf = readFileSync(new URL("../fixtures/sample.mvt",
                                 import.meta.url));

const STYLE = [
  { type: "fill", "source-layer": "country",
    paint: { "fill-color": "#3d5a80", "fill-opacity": 0.55 } },
  { type: "line", "source-layer": "country",
    paint: { "line-color": "#98c1d9", "line-width": 1.2 } },
  { type: "circle", "source-layer": "country",
    paint: { "circle-radius": 4, "circle-color": "#ee6c4d" } },
];

// tile (z,x,y)=(1,0,0): unit bounds [0,0,.5,.5] — sample tile coords
// (100..3900 of 4096) land inside this tile's upper-right area
const px = rasterize(buf, [1, 0, 0], STYLE);
const hash = createHash("sha256").update(px).digest("hex");

test("golden raster hash is stable", () => {
  // pinned golden value — regenerate only with a documented reason
  assert.equal(hash,
    "0cde28aa4842f7135b8e1c54241b8b0ce3081d1e643a26805603050e95065760");
});

test("raster is not blank and has expected ink coverage", () => {
  let ink = 0;
  for (let i = 0; i < px.length; i += 4)
    if (px[i] !== 16 || px[i + 1] !== 24 || px[i + 2] !== 40) ink++;
  assert.ok(ink > 50, `only ${ink} inked px`);
  assert.ok(ink < W * H * 0.9, `suspicious coverage ${ink}`);
});
