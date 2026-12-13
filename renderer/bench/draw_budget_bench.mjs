#!/usr/bin/env node
/**
 * Renderer draw-budget microbench (no WebGL).
 * Counts covering tiles for a viewport and estimates draw/upload pressure
 * using the same mercator covering helper as the engine.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { coveringTiles, lonLatToUnit } from "../src/mercator.js";
import { estimateDrawBudget, evictOldest } from "../src/tile_cache.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = join(__dirname, "..", "..");
const outDir = join(root, "benchmarks", "results");

function viewportUnitRect(centerLon, centerLat, zoom, widthPx, heightPx) {
  const [cx, cy] = lonLatToUnit(centerLon, centerLat);
  const scale = 256 * 2 ** zoom;
  const halfW = widthPx / scale / 2;
  const halfH = heightPx / scale / 2;
  return [cx - halfW, cy - halfH, cx + halfW, cy + halfH];
}

const scenarios = [
  { name: "de_overview", lon: -75.5, lat: 39.1, zoom: 8, w: 1280, h: 720, tz: 8 },
  { name: "de_city", lon: -75.55, lat: 39.74, zoom: 12, w: 1280, h: 720, tz: 12 },
  { name: "de_street", lon: -75.55, lat: 39.74, zoom: 15, w: 1280, h: 720, tz: 14 },
];

const layers = { fillLayers: 3, lineLayers: 2, circleLayers: 1, symbolLayers: 2, textRuns: 4 };
const rows = [];

for (const s of scenarios) {
  const rect = viewportUnitRect(s.lon, s.lat, s.zoom, s.w, s.h);
  const t0 = performance.now();
  const tiles = [...coveringTiles(s.tz, rect[0], rect[1], rect[2], rect[3])];
  const cover_ms = performance.now() - t0;
  const budget = estimateDrawBudget({ tiles: tiles.length, ...layers });
  // Simulate cache growth past max and measure eviction cost.
  const cache = new Map();
  for (let i = 0; i < 350; i++) {
    cache.set(`s:${i}`, { lastUsed: i });
  }
  const e0 = performance.now();
  const dropped = evictOldest(cache, 300);
  const evict_ms = performance.now() - e0;
  rows.push({
    ...s,
    tile_count: tiles.length,
    cover_ms,
    budget,
    evict_dropped: dropped.length,
    evict_ms,
  });
}

const doc = {
  ok: true,
  created: new Date().toISOString(),
  layers,
  rows,
  note: (
    "CPU coveringTiles + draw-budget estimate only; not GPU timing. "
    + "Engine still uses one solid drawArrays per frame when geometry exists."
  ),
};

mkdirSync(outDir, { recursive: true });
const outPath = join(outDir, "renderer_draw_budget_bench_2026-12-13.json");
writeFileSync(outPath, JSON.stringify(doc, null, 2) + "\n");
console.log(JSON.stringify({ wrote: outPath, rows: rows.map(r => ({
  name: r.name, tiles: r.tile_count, feature_passes: r.budget.estimated_feature_passes,
})) }, null, 2));
