// Bounded tile-cache helpers (no WebGL). Used by the engine LRU path
// and by CPU benches that estimate draw/upload pressure.

export const TILE_CACHE_MAX_DEFAULT = 300;

/**
 * Lightweight LRU facade over a Map of `{ lastUsed, … }` entries.
 * Tracks hit/miss counters for benches — not a GPU measurement.
 */
export class TileCache {
  constructor(max = TILE_CACHE_MAX_DEFAULT, now = () => Date.now()) {
    this.max = max;
    this.now = now;
    this.map = new Map();
    this.hits = 0;
    this.misses = 0;
  }

  get size() {
    return this.map.size;
  }

  touch(key, value = {}) {
    const entry = { ...value, lastUsed: this.now() };
    this.map.set(key, entry);
    evictOldest(this.map, this.max);
    return entry;
  }

  get(key) {
    const hit = this.map.get(key);
    if (!hit) {
      this.misses += 1;
      return undefined;
    }
    this.hits += 1;
    hit.lastUsed = this.now();
    return hit;
  }

  stats() {
    const total = this.hits + this.misses;
    return {
      size: this.map.size,
      max: this.max,
      hits: this.hits,
      misses: this.misses,
      hit_rate: total ? this.hits / total : null,
    };
  }
}

/**
 * Evict oldest entries until ``map.size <= max``.
 * ``map`` values must expose ``lastUsed`` (number).
 * Returns keys that were dropped (oldest first).
 */
export function evictOldest(map, max = TILE_CACHE_MAX_DEFAULT) {
  if (!(map instanceof Map) || max < 0) return [];
  if (map.size <= max) return [];
  const byAge = [...map.entries()]
    .sort((a, b) => (a[1].lastUsed ?? 0) - (b[1].lastUsed ?? 0));
  const drop = byAge.slice(0, map.size - max).map(([k]) => k);
  for (const k of drop) map.delete(k);
  return drop;
}

/**
 * Stable fingerprint of decoded ring/line coordinates for CPU visual
 * regression (no canvas). Quantizes to integers so float noise is muted.
 */
export function geometryFingerprint(features, { quant = 1 } = {}) {
  let n = 0;
  let sumX = 0;
  let sumY = 0;
  let hash = 2166136261 >>> 0;
  const q = Math.max(1, quant | 0);
  const walk = (coords) => {
    if (!Array.isArray(coords) || coords.length === 0) return;
    if (typeof coords[0] === "number") {
      const x = Math.round(coords[0] / q) * q;
      const y = Math.round((coords[1] ?? 0) / q) * q;
      n += 1;
      sumX += x;
      sumY += y;
      hash ^= (x + 0x9e3779b9) >>> 0;
      hash = Math.imul(hash, 16777619) >>> 0;
      hash ^= (y + 0x85ebca6b) >>> 0;
      hash = Math.imul(hash, 16777619) >>> 0;
      return;
    }
    for (const c of coords) walk(c);
  };
  for (const f of features || []) {
    const g = f?.geometry || f;
    walk(g?.coordinates);
  }
  return {
    point_count: n,
    sum_x: sumX,
    sum_y: sumY,
    hash: hash >>> 0,
  };
}

/**
 * Estimate solid + text draw calls for a frame given tile and layer counts.
 * One solid buffer upload + one drawArrays per frame today; text may add
 * additional runs. This is a planning counter, not a GL measurement.
 */
export function estimateDrawBudget({
  tiles = 0,
  fillLayers = 0,
  lineLayers = 0,
  circleLayers = 0,
  symbolLayers = 0,
  textRuns = 0,
} = {}) {
  const geometryLayers = fillLayers + lineLayers + circleLayers;
  return {
    tiles,
    geometry_layers: geometryLayers,
    symbol_layers: symbolLayers,
    // Engine currently rebuilds one solid buffer per frame then one draw.
    solid_buffer_uploads: tiles > 0 && geometryLayers > 0 ? 1 : 0,
    solid_draw_calls: tiles > 0 && geometryLayers > 0 ? 1 : 0,
    text_draw_calls: textRuns,
    // Per-tile decode/upload pressure (CPU + possible texture uploads).
    tile_uploads_pressure: tiles,
    estimated_feature_passes: tiles * (geometryLayers + symbolLayers),
  };
}
