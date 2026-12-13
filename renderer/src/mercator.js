// Web-Mercator tile math for the renderer.
// World pixel space: at zoom Z the world is 256*2^Z px square,
// origin top-left, x east, y south (standard slippy-map convention).

export const TILE_PX = 256;
export const MAX_LAT = 85.05112878;

export function lonToWorldX(lon, zoom) {
  return (lon + 180) / 360 * TILE_PX * 2 ** zoom;
}

export function latToWorldY(lat, zoom) {
  const s = Math.sin(lat * Math.PI / 180);
  const y = 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI);
  return y * TILE_PX * 2 ** zoom;
}

export function worldXToLon(x, zoom) {
  return x / (TILE_PX * 2 ** zoom) * 360 - 180;
}

export function worldYToLat(y, zoom) {
  const n = Math.PI - 2 * Math.PI * y / (TILE_PX * 2 ** zoom);
  return 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

export function lonLatToWorld(lon, lat, zoom) {
  return [lonToWorldX(lon, zoom), latToWorldY(lat, zoom)];
}

// tile (z,x,y) -> world-pixel rect at its own zoom, expressed in
// "global pixel" space of zoom ZMAX=32-free: use zoom-independent
// mercator meters instead — simpler: work in "unit world" [0,1]^2.
export function lonLatToUnit(lon, lat) {
  const x = (lon + 180) / 360;
  const s = Math.sin(Math.max(-MAX_LAT, Math.min(MAX_LAT, lat)) * Math.PI / 180);
  const y = 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI);
  return [x, y];
}

export function unitToLonLat(x, y) {
  const lon = x * 360 - 180;
  const n = Math.PI - 2 * Math.PI * y;
  const lat = 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
  return [lon, lat];
}

// covering tiles for a viewport rect in unit coords at integer zoom z
export function coveringTiles(z, left, top, right, bottom) {
  const n = 2 ** z;
  const tx0 = Math.max(0, Math.min(n - 1, Math.floor(left * n)));
  const tx1 = Math.max(0, Math.min(n - 1, Math.floor(right * n)));
  const ty0 = Math.max(0, Math.min(n - 1, Math.floor(top * n)));
  const ty1 = Math.max(0, Math.min(n - 1, Math.floor(bottom * n)));
  const out = [];
  for (let x = tx0; x <= tx1; x++)
    for (let y = ty0; y <= ty1; y++) out.push([z, x, y]);
  return out;
}

/**
 * Covering tiles expanded by ``marginTiles`` (integer) on each side.
 * Pure CPU prefetch planner — does not fetch or touch WebGL.
 */
export function prefetchCoveringTiles(
  z, left, top, right, bottom, marginTiles = 1,
) {
  const n = 2 ** z;
  const m = Math.max(0, Math.floor(Number(marginTiles) || 0));
  const core = coveringTiles(z, left, top, right, bottom);
  if (m === 0 || core.length === 0) {
    return {
      z: z | 0,
      margin_tiles: m,
      tiles: core,
      keys: core.map(([zz, x, y]) => `${zz}/${x}/${y}`),
      note: "Prefetch plan only — no network or GPU work",
    };
  }
  let x0 = n, x1 = -1, y0 = n, y1 = -1;
  for (const [, x, y] of core) {
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  x0 = Math.max(0, x0 - m);
  x1 = Math.min(n - 1, x1 + m);
  y0 = Math.max(0, y0 - m);
  y1 = Math.min(n - 1, y1 + m);
  const tiles = [];
  for (let x = x0; x <= x1; x++)
    for (let y = y0; y <= y1; y++) tiles.push([z | 0, x, y]);
  return {
    z: z | 0,
    margin_tiles: m,
    tiles,
    keys: tiles.map(([zz, x, y]) => `${zz}/${x}/${y}`),
    core_count: core.length,
    note: "Prefetch plan only — no network or GPU work",
  };
}

// unit-rect of tile (z,x,y)
export function tileUnitBounds(z, x, y) {
  const n = 2 ** z;
  return [x / n, y / n, (x + 1) / n, (y + 1) / n];
}

// Lon/lat AABB (west, south, east, north) for XYZ tile — parity with
// meridian.region.subset.tile_bounds_deg / meridian-geo tile-bounds.
export function tileLonLatBounds(z, x, y) {
  const n = 2 ** z;
  if (x < 0 || y < 0 || x >= n || y >= n) return null;
  const west = x / n * 360 - 180;
  const east = (x + 1) / n * 360 - 180;
  const lat = (ty) =>
    180 / Math.PI * Math.atan(Math.sinh(Math.PI * (1 - 2 * ty / n)));
  return [west, Math.max(lat(y + 1), -MAX_LAT),
          east, Math.min(lat(y), MAX_LAT)];
}

// clamp latitude into mercator range (for camera only — data is never
// clamped; polar features live in polar matrices, not this renderer path)
export function clampLat(lat) {
  return Math.max(-MAX_LAT, Math.min(MAX_LAT, lat));
}

// Zoom at which a unit-space rect [x0,y0,x1,y1] fits inside a css-px
// viewport with `padCss` padding on each side. Pure helper so camera
// fitting is unit-testable without WebGL.
export function fitZoomForUnitRect(x0, y0, x1, y1, viewW, viewH,
                                   padCss = 48) {
  const w = Math.max(1e-6, x1 - x0), h = Math.max(1e-6, y1 - y0);
  const aw = Math.max(64, viewW - 2 * padCss);
  const ah = Math.max(64, viewH - 2 * padCss);
  const z = Math.log2(Math.min(aw / (TILE_PX * w),
                             ah / (TILE_PX * h)));
  return Math.max(0, Math.min(18, z));
}
