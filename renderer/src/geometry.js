// Decoded-MVT geometry -> render primitives in world-unit coords.
// All output is plain JS arrays the engine streams into GPU buffers.

// earcut is vendored at the site root (/vendor/earcut.js, copied into
// dist/ by scripts/build.mjs). Browsers only implement INLINE import
// maps, and the deploy CSP (script-src 'self') forbids inline ones — so
// we import the vendored ESM file directly instead of a bare specifier.
import earcut from "../vendor/earcut.js";

// MVT extent coords -> unit coords via tile bounds closure
export function extentToUnitFn(tileBounds, extent = 4096) {
  const [x0, y0, x1, y1] = tileBounds;
  const sx = (x1 - x0) / extent, sy = (y1 - y0) / extent;
  return (ex, ey) => [x0 + ex * sx, y0 + ey * sy];
}

// polygons: decoded = [polygon, ...]; polygon = [ring, ...]; ring=[[x,y]..]
// returns flat triangle position list [x,y,x,y,x,y,...] in unit coords
export function polygonsToTriangles(polys, toUnit) {
  const out = [];
  for (const poly of polys) {
    const flat = [];
    const holes = [];
    poly.forEach((ring, ri) => {
      if (ri > 0) holes.push(flat.length / 2);
      for (const [ex, ey] of ring) {
        const [ux, uy] = toUnit(ex, ey);
        flat.push(ux, uy);
      }
    });
    if (flat.length < 6) continue;
    const tris = earcut(flat, holes, 2);
    for (let i = 0; i < tris.length; i += 3) {
      for (const vi of [tris[i], tris[i + 1], tris[i + 2]]) {
        out.push(flat[vi * 2], flat[vi * 2 + 1]);
      }
    }
  }
  return out;
}

// lines: decoded may be single line or array of lines (multi)
// returns array of segments [[x1,y1,x2,y2],...] in unit coords
export function linesToSegments(lines, toUnit) {
  const segs = [];
  // decoded shapes: single line [[x,y],..] or multi [[[x,y]..],..]
  const lineList = typeof lines[0]?.[0] === "number" ? [lines] : lines;
  for (const line of lineList) {
    for (let i = 0; i + 1 < line.length; i++) {
      const [ax, ay] = toUnit(line[i][0], line[i][1]);
      const [bx, by] = toUnit(line[i + 1][0], line[i + 1][1]);
      segs.push([ax, ay, bx, by]);
    }
  }
  return segs;
}

// points: decoded [x,y] or [[x,y],...]
export function pointsToCoords(pts, toUnit) {
  const list = typeof pts[0] === "number" ? [pts] : pts;
  return list.map(([ex, ey]) => toUnit(ex, ey));
}

// ---- screen-space helpers used by engine ----

export function parseColor(c) {
  if (typeof c !== "string") return [0, 0, 0, 1];
  c = c.trim();
  if (c.startsWith("#")) {
    let h = c.slice(1);
    if (h.length === 3) h = h.split("").map(x => x + x).join("");
    if (h.length === 4) h = h.split("").map(x => x + x).join("");
    const n = parseInt(h.slice(0, 6), 16);
    const a = h.length >= 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1;
    return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255,
            (n & 255) / 255, a];
  }
  const m = c.match(/rgba?\(([^)]+)\)/);
  if (m) {
    const p = m[1].split(",").map(Number);
    return [p[0] / 255, p[1] / 255, p[2] / 255,
            p.length > 3 ? p[3] : 1];
  }
  const NAMED = { white: [1, 1, 1, 1], black: [0, 0, 0, 1],
                  red: [1, 0, 0, 1], green: [0, .5, 0, 1],
                  blue: [0, 0, 1, 1], yellow: [1, 1, 0, 1],
                  gray: [.5, .5, .5, 1], grey: [.5, .5, .5, 1],
                  orange: [1, .65, 0, 1], purple: [.5, 0, .5, 1],
                  pink: [1, .75, .8, 1], brown: [.6, .4, .2, 1],
                  cyan: [0, 1, 1, 1], magenta: [1, 0, 1, 1],
                  transparent: [0, 0, 0, 0] };
  return NAMED[c.toLowerCase()] || [0, 0, 0, 1];
}
