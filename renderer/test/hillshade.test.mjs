import test from "node:test";
import assert from "node:assert/strict";
import { terrariumElev, decodeTerrarium, hillshade, hillshadeKey }
  from "../src/hillshade.js";

test("terrarium decode roundtrip", () => {
  // h=100m -> packed = 32768+100 = 32868 = 128*256 + 100 + 0/256
  assert.equal(terrariumElev(128, 100, 0), 100);
  // h=-10 -> packed 32758 = 127*256 + 246 + 128/256 = 32758.5 -> -9.5
  const e = terrariumElev(127, 246, 128);
  assert.ok(Math.abs(e - (-9.5)) < 0.01);
});

test("decodeTerrarium buffer", () => {
  // 2x1 px: px0 elev 0 ([128,0,0]), px1 elev 100 ([128,100,0])
  const data = new Uint8ClampedArray([
    128, 0, 0, 255,
    128, 100, 0, 255,
  ]);
  const elev = decodeTerrarium(data, 2, 1);
  assert.equal(elev.length, 2);
  assert.ok(Math.abs(elev[0]) < 0.01);
  assert.ok(Math.abs(elev[1] - 100) < 0.01);
});

test("hillshade: flat terrain is uniform", () => {
  const elev = new Float32Array(16 * 16).fill(500);
  const sh = hillshade(elev, 16, 16, {});
  assert.equal(sh.data.length, 16 * 16 * 4);
  // every pixel identical on flat ground
  const p0 = [...sh.data.slice(0, 3)];
  for (let i = 4; i < sh.data.length; i += 4)
    assert.deepEqual([...sh.data.slice(i, i + 3)], p0);
  // well-lit flat surface -> bright-ish
  assert.ok(p0[0] > 100);
});

test("hillshade: east-facing slope differs from west-facing", () => {
  // ramp rising to the east: elev increases with x
  const w = 16, h = 16;
  const elev = new Float32Array(w * h);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) elev[y * w + x] = x * 10;
  const sh = hillshade(elev, w, h,
                       { azimuthDeg: 90, altitudeDeg: 45 });
  const px = (x, y) => [...sh.data.slice((y * w + x) * 4,
                                          (y * w + x) * 4 + 3)];
  // sun from east (az 90): east-facing (rising) slope brighter than
  // the same ramp viewed with sun from west
  const eastLit = px(8, 8)[0];
  const shW = hillshade(elev, w, h,
                        { azimuthDeg: 270, altitudeDeg: 45 });
  const westLit = shW.data[(8 * w + 8) * 4];
  assert.notEqual(eastLit, westLit);
});

test("hillshadeKey distinguishes params", () => {
  assert.notEqual(hillshadeKey({}), hillshadeKey({ exaggeration: 2 }));
  assert.equal(hillshadeKey({ azimuthDeg: 315 }), hillshadeKey({}));
});
