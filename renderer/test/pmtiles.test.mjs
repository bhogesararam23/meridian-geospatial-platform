import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PMTilesReader, bufferSource, parseHeader, zxyToTileId,
         tileIdToZxy } from "../src/pmtiles.js";
import { decodeTile, featureCount } from "../src/mvt.js";

const buf = readFileSync(new URL("../fixtures/sample.pmtiles",
                                 import.meta.url));

test("header parses spec v3", () => {
  const h = parseHeader(buf);
  assert.equal(h.version, 3);
  assert.equal(h.minZoom, 0);
  assert.equal(h.maxZoom, 1);
  assert.equal(h.tileCompression, 2);   // gzip
  assert.equal(h.tileType, 1);          // mvt
});

test("tileid <-> zxy roundtrip", () => {
  for (const [z, x, y] of [[0,0,0],[1,0,0],[1,1,1],[5,3,17],[10,512,777]]) {
    const id = zxyToTileId(z, x, y);
    const [zz, xx, yy] = tileIdToZxy(id);
    assert.deepEqual([zz, xx, yy], [z, x, y]);
  }
});

test("tileid conversion rejects zoom > 25 (safe-integer bound)", () => {
  assert.throws(() => zxyToTileId(26, 0, 0), RangeError);
  // a tileid beyond the z<=25 range must not silently decode wrong
  const tooBig = ((2 ** (2 * 26)) - 1) / 3; // first z26 tileid
  assert.throws(() => tileIdToZxy(tooBig), RangeError);
});

test("getTile returns decodable MVT for all 5 fixture tiles", async () => {
  const r = await PMTilesReader.open(bufferSource(buf));
  const meta = await r.metadata();
  assert.equal(meta.name, "fixture");
  for (const [z, x, y] of [[0,0,0],[1,0,0],[1,1,0],[1,0,1],[1,1,1]]) {
    const t = await r.getTile(z, x, y);
    assert.ok(t, `missing ${z}/${x}/${y}`);
    const d = decodeTile(t.data);
    assert.equal(featureCount(d), 1);
    const f = d.layers[0].features[0];
    assert.equal(f.properties.name, `t${z}-${x}-${y}`);
  }
});

test("missing tile returns null", async () => {
  const r = await PMTilesReader.open(bufferSource(buf));
  // z2 tiles don't exist
  assert.equal(await r.getTile(2, 0, 0), null);
});

test("corrupt archive rejected", async () => {
  await assert.rejects(
    () => PMTilesReader.open(bufferSource(new Uint8Array(200))));
});
