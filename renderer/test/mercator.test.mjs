import test from "node:test";
import assert from "node:assert/strict";
import { lonLatToUnit, unitToLonLat, coveringTiles,
         tileUnitBounds, lonToWorldX, latToWorldY } from "../src/mercator.js";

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

test("covering tiles clamp to grid", () => {
  const t = coveringTiles(1, -0.1, -0.1, 1.1, 1.1);
  assert.equal(t.length, 4);
  assert.deepEqual(t[0], [1, 0, 0]);
});

test("world pixel math: lon -180 -> 0, 180 -> 256*2^z", () => {
  assert.equal(lonToWorldX(-180, 0), 0);
  assert.equal(lonToWorldX(180, 0), 256);
  assert.ok(Math.abs(latToWorldY(0, 0) - 128) < 1e-9);
});
