// Renderer decode benchmark — times PMTiles range reads + MVT decode
// over the real NE archive (file source; network excluded).
// Usage: node benchmarks/decode_bench.mjs [archive-path]
import { performance } from "node:perf_hooks";
import { PMTilesReader, fileSource } from "../src/pmtiles.js";
import { decodeTile, featureCount } from "../src/mvt.js";

const ARCHIVE = process.argv[2] ||
  "../data/artifacts/tilesets/" +
  "ac341a2c36e56524079fa1427688bb4ff9e699d65850f908bbc4537ea2aeba57" +
  ".pmtiles";

const r = await PMTilesReader.open(await fileSource(ARCHIVE));
const h = r.header;
console.log(`archive z${h.minZoom}-${h.maxZoom}, ` +
            `${h.addressedTilesCount} tiles`);

// sample a grid of tiles per zoom
const samples = [];
for (let z = h.minZoom; z <= h.maxZoom; z++) {
  const n = 2 ** z;
  const step = Math.max(1, Math.floor(n / 6));
  for (let x = 0; x < n; x += step)
    for (let y = 0; y < n; y += step)
      samples.push([z, x, y]);
}

let fetchMs = 0, decodeMs = 0, bytes = 0, features = 0, tiles = 0;
for (const [z, x, y] of samples) {
  let t0 = performance.now();
  const t = await r.getTile(z, x, y);
  fetchMs += performance.now() - t0;
  if (!t) continue;
  t0 = performance.now();
  const d = decodeTile(t.data);
  decodeMs += performance.now() - t0;
  bytes += t.data.length;
  features += featureCount(d);
  tiles++;
}
console.log(JSON.stringify({
  tiles_decoded: tiles, mvt_bytes: bytes, features,
  fetch_ms: +fetchMs.toFixed(1), decode_ms: +decodeMs.toFixed(1),
  decode_ms_per_tile: +(decodeMs / Math.max(tiles, 1)).toFixed(3),
  decode_mb_per_s: +(bytes / 1e6 / (decodeMs / 1000) || 0).toFixed(1),
}, null, 1));
