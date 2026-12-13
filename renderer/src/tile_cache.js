// Bounded tile-cache helpers (no WebGL). Used by the engine LRU path
// and by CPU benches that estimate draw/upload pressure.

export const TILE_CACHE_MAX_DEFAULT = 300;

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
