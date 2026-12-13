import { test } from "node:test";
import assert from "node:assert/strict";
import { evictOldest, estimateDrawBudget } from "../src/tile_cache.js";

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
