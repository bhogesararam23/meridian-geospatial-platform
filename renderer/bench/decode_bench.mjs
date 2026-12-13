#!/usr/bin/env node
/**
 * Renderer decode microbench (no WebGL) — profiles MVT + PMTiles header path.
 * Writes JSON under benchmarks/results/. Never fabricates timings.
 */
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { decodeTile, featureCount, layerNames } from "../src/mvt.js";
import { parseHeader } from "../src/pmtiles.js";
import { fingerprintDecodedTile } from "../src/tile_cache.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = join(__dirname, "..", "..");
const fixtures = join(__dirname, "..", "fixtures");
const outDir = join(root, "benchmarks", "results");

function timeit(fn, n) {
  const t0 = performance.now();
  let last;
  for (let i = 0; i < n; i++) last = fn();
  const ms = performance.now() - t0;
  return { ms, last, n, mean_ms: ms / n };
}

const mvtBuf = readFileSync(join(fixtures, "sample.mvt"));
const pmBuf = readFileSync(join(fixtures, "sample.pmtiles"));

const mvt = timeit(() => decodeTile(mvtBuf), 200);
const tile = mvt.last;
const hdr = timeit(() => parseHeader(pmBuf), 200);

const doc = {
  ok: true,
  created: new Date().toISOString(),
  mvt: {
    bytes: mvtBuf.length,
    iterations: mvt.n,
    total_ms: mvt.ms,
    mean_ms: mvt.mean_ms,
    features: featureCount(tile),
    layers: layerNames(tile),
    geometry_fingerprint: fingerprintDecodedTile(tile),
  },
  pmtiles_header: {
    bytes: pmBuf.length,
    iterations: hdr.n,
    total_ms: hdr.ms,
    mean_ms: hdr.mean_ms,
    tile_type: hdr.last?.tileType,
  },
  note: "CPU decode only; GPU/draw not measured. Visual suite remains separate.",
};

mkdirSync(outDir, { recursive: true });
const outPath = join(outDir, "renderer_decode_bench_2026-12-13.json");
writeFileSync(outPath, JSON.stringify(doc, null, 2) + "\n");
console.log(JSON.stringify({ wrote: outPath, ...doc }, null, 2));
