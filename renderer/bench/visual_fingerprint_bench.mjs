#!/usr/bin/env node
/**
 * CPU visual-regression fingerprint bench (no WebGL / no browser).
 * Writes machine-readable JSON under benchmarks/results/.
 */
import { writeFileSync, mkdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { decodeTile } from "../src/mvt.js";
import {
  fingerprintDecodedTile,
  geometryFingerprint,
} from "../src/tile_cache.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, "../..");

function syntheticFeatures(n = 200) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const x0 = i * 10;
    out.push({
      geometry: {
        type: "LineString",
        coordinates: [
          [x0, 0],
          [x0 + 5, i % 7],
          [x0 + 10, 0],
        ],
      },
    });
  }
  return out;
}

const features = syntheticFeatures(500);
const t0 = performance.now();
const fp = geometryFingerprint(features, { quant: 1 });
const ms = performance.now() - t0;

const mvtBuf = readFileSync(join(__dirname, "../fixtures/sample.mvt"));
const t1 = performance.now();
const mvtFp = fingerprintDecodedTile(decodeTile(mvtBuf));
const mvtMs = performance.now() - t1;

const result = {
  ok: true,
  date: new Date().toISOString().slice(0, 10),
  feature_count: features.length,
  fingerprint: fp,
  wall_ms: Math.round(ms * 1000) / 1000,
  sample_mvt: {
    wall_ms: Math.round(mvtMs * 1000) / 1000,
    fingerprint: mvtFp,
  },
  note: "CPU geometry fingerprint only — not a GPU pixel diff",
};

const outDir = join(ROOT, "benchmarks/results");
mkdirSync(outDir, { recursive: true });
const outPath = join(outDir, `renderer_visual_fingerprint_${result.date}.json`);
writeFileSync(outPath, JSON.stringify(result, null, 2) + "\n");
console.log(JSON.stringify({ ...result, out: outPath }, null, 2));
