// Renderer-core test against a REAL Meridian PMTiles artifact.
// Skips (honestly) when the pilot archive isn't present — it is a
// content-addressed build output, not a checked-in fixture.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { PMTilesReader, fileSource } from "../src/pmtiles.js";
import { decodeTile, featureCount, layerNames } from "../src/mvt.js";
import { polygonsToTriangles, linesToSegments, pointsToCoords,
         extentToUnitFn } from "../src/geometry.js";

const ARCHIVE = process.env.MERIDIAN_NE_ARCHIVE ||
  "../../data/artifacts/tilesets/" +
  "ac341a2c36e56524079fa1427688bb4ff9e699d65850f908bbc4537ea2aeba57" +
  ".pmtiles";
const HAVE = existsSync(new URL(ARCHIVE, import.meta.url));

test("real NE archive: header + metadata + tile decode", { skip: !HAVE },
  async () => {
    const r = await PMTilesReader.open(await fileSource(
      new URL(ARCHIVE, import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,
        "$1")));
    const meta = await r.metadata();
    assert.equal(meta.format, "pbf");
    assert.equal(meta.meridian.release_key, "rel-m4-ne-admin0-0001");
    assert.equal(meta.meridian.matrix, "webmerc");
    // sample tiles across the pyramid — decode every layer
    let totalFeatures = 0, sawPolygon = false;
    const zs = [0, 2, 4, 5];
    for (const z of zs) {
      const n = 2 ** z;
      for (let x = 0; x < n; x += Math.max(1, n >> 2)) {
        for (let y = 0; y < n; y += Math.max(1, n >> 2)) {
          const t = await r.getTile(z, x, y);
          if (!t) continue;
          const d = decodeTile(t.data);
          for (const l of d.layers) {
            assert.equal(l.version, 2);
            assert.ok(l.extent > 0);
            for (const f of l.features) {
              totalFeatures++;
              if (f.type === "POLYGON") sawPolygon = true;
              assert.ok(f.properties, "feature has properties");
            }
          }
        }
      }
    }
    assert.ok(totalFeatures > 100, `only ${totalFeatures} features`);
    assert.ok(sawPolygon, "no polygon features decoded");
  });

test("real NE archive: geometry -> render primitives pipeline",
  { skip: !HAVE }, async () => {
    const r = await PMTilesReader.open(await fileSource(
      new URL(ARCHIVE, import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,
        "$1")));
    // pick a dense mid-zoom tile (z3 over Europe-ish area)
    const t = await r.getTile(3, 3, 3);   // roughly lon -90..0, lat 0..40
    assert.ok(t, "expected tile 3/3/3 to exist");
    const d = decodeTile(t.data);
    const bounds = [(3) / 8, (3) / 8, (4) / 8, (4) / 8];
    let tris = 0, segs = 0, pts = 0;
    for (const l of d.layers) {
      const toUnit = extentToUnitFn(bounds, l.extent);
      for (const f of l.features) {
        if (f.type === "POLYGON")
          tris += polygonsToTriangles(f.geometry, toUnit).length / 6;
        else if (f.type === "LINESTRING")
          segs += linesToSegments(f.geometry, toUnit).length;
        else if (f.type === "POINT")
          pts += pointsToCoords(f.geometry, toUnit).length;
      }
    }
    assert.ok(tris + segs + pts > 0, "tile produced no primitives");
  });
