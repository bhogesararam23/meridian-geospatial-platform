import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { decodeTile } from "../src/mvt.js";
import {
  TileCache,
  evictOldest,
  estimateDrawBudget,
  estimateEntryBytes,
  fingerprintDecodedTile,
  geometryFingerprint,
  parseTileKey,
  prefetchMisses,
  residencyReport,
  tileKeyInWindow,
} from "../src/tile_cache.js";

test("evictOldest drops oldest until max", () => {
  const m = new Map([
    ["a", { lastUsed: 1 }],
    ["b", { lastUsed: 3 }],
    ["c", { lastUsed: 2 }],
  ]);
  const dropped = evictOldest(m, 2);
  assert.deepEqual(dropped, ["a"]);
  assert.equal(m.size, 2);
  assert.ok(m.has("b"));
  assert.ok(m.has("c"));
});

test("estimateDrawBudget scales with tiles and layers", () => {
  const b = estimateDrawBudget({
    tiles: 16, fillLayers: 2, lineLayers: 1, symbolLayers: 1, textRuns: 3,
  });
  assert.equal(b.solid_draw_calls, 1);
  assert.equal(b.text_draw_calls, 3);
  assert.equal(b.tile_uploads_pressure, 16);
  assert.equal(b.estimated_feature_passes, 16 * 4);
});

test("prefetchMisses diffs plan against cache", () => {
  const c = new TileCache(10, () => 1);
  c.touch("2/1/1", { bytes: 1 });
  const plan = { keys: ["2/1/1", "2/1/2", "2/2/1"] };
  const m = prefetchMisses(plan, c);
  assert.equal(m.hit_count, 1);
  assert.equal(m.miss_count, 2);
  assert.deepEqual(m.misses.sort(), ["2/1/2", "2/2/1"]);
});

test("TileCache tracks hits misses and evicts", () => {
  let t = 0;
  const c = new TileCache(2, () => (++t));
  c.touch("a", { bytes: 1 });
  c.touch("b", { bytes: 2 });
  assert.equal(c.get("a")?.bytes, 1);
  c.touch("c", { bytes: 3 });
  assert.equal(c.size, 2);
  assert.equal(c.get("b"), undefined);
  const s = c.stats();
  assert.equal(s.hits, 1);
  assert.equal(s.misses, 1);
  assert.equal(s.hit_rate, 0.5);
});

test("TileCache invalidateWhere and clear", () => {
  const c = new TileCache(10, () => 1);
  c.touch("10/1/1", {});
  c.touch("10/2/2", {});
  c.touch("11/0/0", {});
  const dropped = c.invalidateWhere((k) => k.startsWith("10/"));
  assert.deepEqual(dropped, ["11/0/0"]);
  assert.equal(c.size, 2);
  assert.equal(c.clear(), 2);
  assert.equal(c.size, 0);
});

test("TileCache invalidateOutsideZoom drops other zoom bands", () => {
  const c = new TileCache(10, () => 1);
  c.touch("9/0/0", {});
  c.touch("10/1/1", {});
  c.touch("11/2/2", {});
  c.touch("12/3/3", {});
  const dropped = c.invalidateOutsideZoom(10, 11);
  assert.deepEqual(dropped.sort(), ["12/3/3", "9/0/0"]);
  assert.equal(c.size, 2);
  assert.ok(c.map.has("10/1/1"));
  assert.ok(c.map.has("11/2/2"));
});

test("parseTileKey and invalidateOutsideTileWindow", () => {
  assert.deepEqual(parseTileKey("10/5/7"), { z: 10, x: 5, y: 7 });
  assert.equal(parseTileKey("noise"), null);
  assert.equal(tileKeyInWindow({ z: 10, xMin: 4, xMax: 6, yMin: 6, yMax: 8 }, "10/5/7"), true);
  assert.equal(tileKeyInWindow({ z: 10, xMin: 4, xMax: 6, yMin: 6, yMax: 8 }, "10/9/7"), false);
  assert.equal(tileKeyInWindow({ z: 10, xMin: 0, xMax: 1 }, "opaque-key"), true);
  const c = new TileCache(10, () => 1);
  c.touch("10/5/7", {});
  c.touch("10/9/7", {});
  c.touch("11/5/7", {});
  c.touch("opaque", {});
  const dropped = c.invalidateOutsideTileWindow({
    z: 10, xMin: 4, xMax: 6, yMin: 6, yMax: 8,
  });
  assert.deepEqual(dropped.sort(), ["10/9/7", "11/5/7"]);
  assert.ok(c.map.has("10/5/7"));
  assert.ok(c.map.has("opaque"));
});

test("estimateDrawBudget scales with visibleLayerIds", () => {
  const full = estimateDrawBudget({
    tiles: 8, fillLayers: 2, lineLayers: 2, symbolLayers: 2,
  });
  const half = estimateDrawBudget({
    tiles: 8, fillLayers: 2, lineLayers: 2, symbolLayers: 2,
    visibleLayerIds: [true, true, false, false, false, false],
  });
  assert.equal(half.visible_layer_scale, 1 / 3);
  assert.ok(half.estimated_feature_passes < full.estimated_feature_passes);
});

test("residencyReport aggregates byte hints by zoom", () => {
  const c = new TileCache(10, () => 1);
  c.touch("10/1/1", { bytes: 1000 });
  c.touch("10/2/2", { byteLength: 500 });
  c.touch("11/0/0", {});
  assert.equal(estimateEntryBytes({ bytes: 42 }), 42);
  const r = c.residencyReport();
  assert.equal(r.estimated_resident_bytes, 1500);
  assert.equal(r.known_byte_entries, 2);
  assert.equal(r.unknown_byte_entries, 1);
  assert.equal(r.by_zoom.find((x) => x.z === 10)?.tiles, 2);
  const bare = residencyReport(c.map, { max: 10 });
  assert.equal(bare.estimated_resident_bytes, 1500);
});

test("geometryFingerprint is stable for same rings", () => {
  const feats = [{
    geometry: {
      type: "LineString",
      coordinates: [[0, 0], [10.4, 2.2], [20, 0]],
    },
  }];
  const a = geometryFingerprint(feats, { quant: 1 });
  const b = geometryFingerprint(feats, { quant: 1 });
  assert.deepEqual(a, b);
  assert.equal(a.point_count, 3);
  const flipped = geometryFingerprint([{
    geometry: {
      type: "LineString",
      coordinates: [[0, 0], [10.4, 3.2], [20, 0]],
    },
  }], { quant: 1 });
  assert.notEqual(flipped.hash, a.hash);
});

test("fingerprintDecodedTile is stable for sample.mvt", () => {
  const buf = readFileSync(new URL("../fixtures/sample.mvt", import.meta.url));
  const tile = decodeTile(buf);
  const a = fingerprintDecodedTile(tile);
  const b = fingerprintDecodedTile(tile);
  assert.deepEqual(a, b);
  assert.equal(a.feature_count, 3);
  assert.ok(a.point_count > 0);
  assert.equal(typeof a.hash, "number");
  assert.equal(a.layers[0].name, "country");
});
