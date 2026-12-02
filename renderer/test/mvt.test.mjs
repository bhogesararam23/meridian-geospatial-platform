import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { decodeTile, featureCount, layerNames, signedArea }
  from "../src/mvt.js";

const buf = readFileSync(new URL("../fixtures/sample.mvt", import.meta.url));

test("decodes layer structure", () => {
  const t = decodeTile(buf);
  assert.equal(t.layers.length, 1);
  assert.equal(t.layers[0].name, "country");
  assert.equal(t.layers[0].extent, 4096);
  assert.equal(featureCount(t), 3);
});

test("polygon geometry + properties + id", () => {
  const t = decodeTile(buf);
  const f = t.layers[0].features[0];
  assert.equal(f.type, "POLYGON");
  assert.equal(f.id, 1);
  assert.equal(f.properties.name, "Testland");
  // polygon -> [poly,...]; poly -> [ring,...]
  assert.ok(Array.isArray(f.geometry));
  const ring = f.geometry[0][0];
  // MVT rings are implicitly closed: encoder drops the duplicate vertex
  assert.equal(ring.length, 4);
  // coords are integers in extent space
  assert.ok(ring.every(p => Number.isInteger(p[0]) && Number.isInteger(p[1])));
});

test("linestring and point decode", () => {
  const t = decodeTile(buf);
  const [poly, line, pt] = t.layers[0].features;
  assert.equal(line.type, "LINESTRING");
  assert.equal(line.geometry.length, 3);
  assert.equal(pt.type, "POINT");
  // encoder flipped y-up input to y-down wire coords: 4096-2000=2096
  assert.deepEqual(pt.geometry, [2000, 2096]);
});

test("winding: exterior ring has negative signed area (y-down)", () => {
  const t = decodeTile(buf);
  const ring = t.layers[0].features[0].geometry[0][0];
  assert.ok(signedArea(ring) < 0, `area=${signedArea(ring)}`);
});

test("corrupt payload throws, not hangs", () => {
  assert.throws(() => decodeTile(new Uint8Array([0xff, 0xff, 0xff])));
});
