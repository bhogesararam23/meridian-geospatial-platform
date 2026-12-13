import test from "node:test";
import assert from "node:assert/strict";
import { lonLatToUnit, unitToLonLat, coveringTiles, prefetchCoveringTiles,
         tileUnitBounds, tileLonLatBounds, lonToWorldX, latToWorldY,
         fitZoomForUnitRect } from "../src/mercator.js";

test("unit roundtrip", () => {
  for (const [lon, lat] of [[0,0],[10,50],[-75,40],[179,-33]]) {
    const [x, y] = lonLatToUnit(lon, lat);
    const [lo, la] = unitToLonLat(x, y);
    assert.ok(Math.abs(lo - lon) < 1e-9);
    assert.ok(Math.abs(la - lat) < 1e-9);
  }
});

test("tile bounds partition unit space", () => {
  const [x0, y0, x1, y1] = tileUnitBounds(1, 0, 0);
  assert.deepEqual([x0, y0, x1, y1], [0, 0, 0.5, 0.5]);
});

test("tileLonLatBounds z0 spans world", () => {
  const b = tileLonLatBounds(0, 0, 0);
  assert.equal(b[0], -180);
  assert.equal(b[2], 180);
  assert.ok(b[1] <= -85.05);
  assert.ok(b[3] >= 85.05);
});

test("tileLonLatBounds rejects oob", () => {
  assert.equal(tileLonLatBounds(1, 2, 0), null);
});

test("covering tiles clamp to grid", () => {
  const t = coveringTiles(1, -0.1, -0.1, 1.1, 1.1);
  assert.equal(t.length, 4);
  assert.deepEqual(t[0], [1, 0, 0]);
});

test("prefetchCoveringTiles expands by margin", () => {
  const core = coveringTiles(2, 0.4, 0.4, 0.6, 0.6);
  const plan = prefetchCoveringTiles(2, 0.4, 0.4, 0.6, 0.6, 1);
  assert.ok(plan.tiles.length >= core.length);
  assert.equal(plan.margin_tiles, 1);
  assert.equal(plan.keys.length, plan.tiles.length);
  const zero = prefetchCoveringTiles(2, 0.4, 0.4, 0.6, 0.6, 0);
  assert.equal(zero.tiles.length, core.length);
});

test("world pixel math: lon -180 -> 0, 180 -> 256*2^z", () => {
  assert.equal(lonToWorldX(-180, 0), 0);
  assert.equal(lonToWorldX(180, 0), 256);
  assert.ok(Math.abs(latToWorldY(0, 0) - 128) < 1e-9);
});

test("fitZoomForUnitRect: rect fills viewport at returned zoom", () => {
  // 0.1 unit wide, 0.05 tall in a 800x600 css viewport, 48px pad
  const z = fitZoomForUnitRect(0.4, 0.4, 0.5, 0.45, 800, 600, 48);
  const pxW = 0.1 * 256 * 2 ** z, pxH = 0.05 * 256 * 2 ** z;
  const availW = 800 - 96, availH = 600 - 96;
  // limiting axis should just fit
  assert.ok(Math.min(pxW / availW, pxH / availH) <= 1.0001);
  assert.ok(Math.min(pxW / availW, pxH / availH) > 0.5);
});

test("fitZoomForUnitRect: clamps to [0,18] and survives degenerate rect", () => {
  // viewport smaller than pad*2 leaves 64px min axis -> world cannot fit -> z=0
  assert.equal(fitZoomForUnitRect(0, 0, 1, 1, 50, 50), 0);
  // whole world in a large square viewport fits near z=4
  const zWorld = fitZoomForUnitRect(0, 0, 1, 1, 4096, 4096);
  assert.ok(zWorld > 3.9 && zWorld < 4.1);
  const zPoint = fitZoomForUnitRect(0.5, 0.5, 0.5, 0.5, 800, 600);
  assert.ok(zPoint > 10 && zPoint <= 18);
});
