import test from "node:test";
import assert from "node:assert/strict";
import { polygonsToTriangles, linesToSegments, pointsToCoords,
         parseColor, extentToUnitFn } from "../src/geometry.js";

const toUnit = extentToUnitFn([0, 0, 1, 1], 4096);

test("polygon triangulates with hole excluded", () => {
  const polys = [[
    [[0,0],[4096,0],[4096,4096],[0,4096],[0,0]],
    [[1024,1024],[3072,1024],[3072,3072],[1024,3072],[1024,1024]],
  ]];
  const tris = polygonsToTriangles(polys, toUnit);
  assert.ok(tris.length > 0 && tris.length % 6 === 0);
  for (let i = 0; i < tris.length; i += 6) {
    const cx = (tris[i] + tris[i+2] + tris[i+4]) / 3;
    const cy = (tris[i+1] + tris[i+3] + tris[i+5]) / 3;
    assert.ok(!(cx > 0.26 && cx < 0.74 && cy > 0.26 && cy < 0.74),
      `triangle centroid inside hole: ${cx},${cy}`);
  }
});

test("lines to segments", () => {
  const segs = linesToSegments([[0,0],[4096,0],[4096,4096]], toUnit);
  assert.equal(segs.length, 2);
  assert.deepEqual(segs[0], [0, 0, 1, 0]);
});

test("points normalize single vs multi", () => {
  assert.deepEqual(pointsToCoords([100, 200], toUnit)[0],
                   pointsToCoords([[100, 200]], toUnit)[0]);
});

test("color parsing", () => {
  assert.deepEqual(parseColor("#ff0000"), [1, 0, 0, 1]);
  assert.deepEqual(parseColor("#f00"), [1, 0, 0, 1]);
  assert.deepEqual(parseColor("rgba(0,0,255,0.5)"), [0, 0, 1, 0.5]);
  assert.deepEqual(parseColor("white"), [1, 1, 1, 1]);
});
