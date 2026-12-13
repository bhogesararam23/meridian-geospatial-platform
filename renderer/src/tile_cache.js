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

  /**
   * CPU-side residency estimate from entry byte hints (not RSS / GPU).
   * Looks for ``byteLength``, ``bytes``, or ``payloadBytes`` on values.
   */
  residencyReport() {
    return residencyReport(this.map, { max: this.max, stats: this.stats() });
  }

  /**
   * Drop entries whose keys fail ``keep(key)``. Returns dropped keys.
   * Useful when layer visibility or zoom band changes invalidate tiles.
   */
  invalidateWhere(keep) {
    const dropped = [];
    for (const key of [...this.map.keys()]) {
      if (!keep(key)) {
        this.map.delete(key);
        dropped.push(key);
      }
    }
    return dropped;
  }

  /**
   * Drop tiles whose zoom is outside ``[zMin, zMax]`` inclusive.
   * Keys may be ``"z/x/y"`` strings or objects with ``.z``.
   */
  invalidateOutsideZoom(zMin, zMax) {
    const lo = Number(zMin);
    const hi = Number(zMax);
    return this.invalidateWhere((key) => {
      const z = zoomFromTileKey(key);
      if (z == null || Number.isNaN(lo) || Number.isNaN(hi)) return true;
      return z >= lo && z <= hi;
    });
  }

  /**
   * Drop tiles outside an inclusive XYZ window ``{z, xMin, xMax, yMin, yMax}``.
   * Keys that cannot be parsed are kept (unknown residency).
   */
  invalidateOutsideTileWindow(window) {
    const keep = tileKeyInWindow.bind(null, window);
    return this.invalidateWhere(keep);
  }

  clear() {
    const n = this.map.size;
    this.map.clear();
    return n;
  }
}

/** Parse zoom from ``"z/x/y"`` or ``{z}``; null if unknown. */
export function zoomFromTileKey(key) {
  const parsed = parseTileKey(key);
  return parsed ? parsed.z : null;
}

/**
 * Parse ``"z/x/y"`` or ``{z,x,y}`` into integer tile coords.
 * Returns null when the key is not a tile address.
 */
export function parseTileKey(key) {
  if (key && typeof key === "object") {
    const z = Number(key.z);
    const x = Number(key.x);
    const y = Number(key.y);
    if ([z, x, y].every(Number.isFinite)) {
      return { z: z | 0, x: x | 0, y: y | 0 };
    }
    return null;
  }
  if (typeof key !== "string") return null;
  const parts = key.split("/");
  if (parts.length < 3) return null;
  const z = Number(parts[0]);
  const x = Number(parts[1]);
  const y = Number(parts[2]);
  if (![z, x, y].every(Number.isFinite)) return null;
  return { z: z | 0, x: x | 0, y: y | 0 };
}

/**
 * True when ``key`` lies inside inclusive XYZ window, or cannot be parsed.
 * Unparseable keys are treated as keep=true so unknown entries are retained.
 */
export function tileKeyInWindow(window, key) {
  if (!window || typeof window !== "object") return true;
  const t = parseTileKey(key);
  if (!t) return true;
  const z = Number(window.z);
  if (Number.isFinite(z) && t.z !== (z | 0)) return false;
  const xMin = Number(window.xMin);
  const xMax = Number(window.xMax);
  const yMin = Number(window.yMin);
  const yMax = Number(window.yMax);
  if (Number.isFinite(xMin) && t.x < xMin) return false;
  if (Number.isFinite(xMax) && t.x > xMax) return false;
  if (Number.isFinite(yMin) && t.y < yMin) return false;
  if (Number.isFinite(yMax) && t.y > yMax) return false;
  return true;
}

/**
 * Diff a prefetch plan's keys against a TileCache / Map of resident keys.
 * Returns misses that would need loading — CPU planning only.
 */
export function prefetchMisses(plan, cacheOrMap) {
  const keys = plan && Array.isArray(plan.keys) ? plan.keys
    : plan && Array.isArray(plan.tiles)
      ? plan.tiles.map(([z, x, y]) => `${z}/${x}/${y}`)
      : [];
  const has = (k) => {
    if (!cacheOrMap) return false;
    if (typeof cacheOrMap.get === "function") return cacheOrMap.get(k) != null;
    if (cacheOrMap instanceof Map) return cacheOrMap.has(k);
    if (typeof cacheOrMap.has === "function") return cacheOrMap.has(k);
    return false;
  };
  const misses = [];
  const hits = [];
  for (const k of keys) {
    if (has(k)) hits.push(k);
    else misses.push(k);
  }
  return {
    planned: keys.length,
    hit_count: hits.length,
    miss_count: misses.length,
    misses,
    hits,
    note: "Prefetch miss list only — does not start fetches",
  };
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

/** Best-effort byte size from a cache entry (0 when unknown). */
export function estimateEntryBytes(entry) {
  if (!entry || typeof entry !== "object") return 0;
  for (const key of ["byteLength", "bytes", "payloadBytes", "size_bytes"]) {
    const n = Number(entry[key]);
    if (Number.isFinite(n) && n >= 0) return n;
  }
  return 0;
}

/**
 * Aggregate cache residency. Planning only — not process RSS or VRAM.
 */
export function residencyReport(map, { max = null, stats = null } = {}) {
  let known = 0;
  let unknown = 0;
  let totalBytes = 0;
  const byZoom = new Map();
  for (const [key, entry] of map instanceof Map ? map.entries() : []) {
    const b = estimateEntryBytes(entry);
    if (b > 0) {
      known += 1;
      totalBytes += b;
    } else {
      unknown += 1;
    }
    const z = zoomFromTileKey(key);
    if (z != null) {
      const row = byZoom.get(z) || { tiles: 0, bytes: 0 };
      row.tiles += 1;
      row.bytes += b;
      byZoom.set(z, row);
    }
  }
  return {
    size: map instanceof Map ? map.size : 0,
    max,
    known_byte_entries: known,
    unknown_byte_entries: unknown,
    estimated_resident_bytes: totalBytes,
    by_zoom: [...byZoom.entries()]
      .sort((a, b) => a[0] - b[0])
      .map(([z, row]) => ({ z, tiles: row.tiles, bytes: row.bytes })),
    stats,
    note:
      "CPU cache residency from entry byte hints — not browser RSS, "
      + "GPU memory, or decoded geometry footprint.",
  };
}

/**
 * Stable fingerprint of decoded ring/line coordinates for CPU visual
 * regression (no canvas). Quantizes to integers so float noise is muted.
 */
/**
 * CPU visual-regression fingerprint for a decoded MVT tile object
 * (``decodeTile`` output). No canvas/GPU — stable across runs when
 * geometry is unchanged.
 */
export function fingerprintDecodedTile(tile, { quant = 1 } = {}) {
  const layers = [];
  let totalPoints = 0;
  let hash = 2166136261 >>> 0;
  for (const layer of tile?.layers || []) {
    const feats = (layer.features || []).map((f) => ({
      geometry: { coordinates: f.geometry },
    }));
    const fp = geometryFingerprint(feats, { quant });
    totalPoints += fp.point_count;
    hash ^= fp.hash >>> 0;
    hash = Math.imul(hash, 16777619) >>> 0;
    layers.push({
      name: layer.name || "",
      feature_count: (layer.features || []).length,
      point_count: fp.point_count,
      hash: fp.hash,
    });
  }
  return {
    layer_count: layers.length,
    feature_count: layers.reduce((n, l) => n + l.feature_count, 0),
    point_count: totalPoints,
    hash: hash >>> 0,
    layers,
    note:
      "CPU geometry fingerprint of decoded MVT — not a GPU/screenshot "
      + "hash; use golden.test.mjs for rasterized pixel goldens.",
  };
}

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
  visibleLayerIds = null,
} = {}) {
  let fill = fillLayers;
  let line = lineLayers;
  let circle = circleLayers;
  let symbol = symbolLayers;
  if (Array.isArray(visibleLayerIds)) {
    // When callers pass visibility, treat numeric layer counts as upper
    // bounds and scale by the fraction of ids marked visible (research).
    const vis = visibleLayerIds.filter(Boolean).length;
    const total = Math.max(1, visibleLayerIds.length);
    const scale = vis / total;
    fill = Math.round(fill * scale);
    line = Math.round(line * scale);
    circle = Math.round(circle * scale);
    symbol = Math.round(symbol * scale);
  }
  const geometryLayers = fill + line + circle;
  return {
    tiles,
    geometry_layers: geometryLayers,
    symbol_layers: symbol,
    visible_layer_scale:
      Array.isArray(visibleLayerIds)
        ? visibleLayerIds.filter(Boolean).length /
          Math.max(1, visibleLayerIds.length)
        : 1,
    // Engine currently rebuilds one solid buffer per frame then one draw.
    solid_buffer_uploads: tiles > 0 && geometryLayers > 0 ? 1 : 0,
    solid_draw_calls: tiles > 0 && geometryLayers > 0 ? 1 : 0,
    text_draw_calls: textRuns,
    // Per-tile decode/upload pressure (CPU + possible texture uploads).
    tile_uploads_pressure: tiles,
    estimated_feature_passes: tiles * (geometryLayers + symbol),
  };
}
