import test from "node:test";
import assert from "node:assert/strict";
import { validateStyle, evalExpr, evalFilter, resolvePaint }
  from "../src/style.js";

const base = {
  version: 1, background: "#fff",
  sources: { s: { type: "pmtiles", url: "http://x/a.pmtiles" } },
  layers: [{ id: "l", type: "fill", source: "s",
             "source-layer": "country",
             paint: { "fill-color": "#abc", "fill-opacity": 0.5 } }],
};

test("valid style passes", () => {
  assert.equal(validateStyle(base), base);
});

test("rejects bad version / missing source / bad layer type", () => {
  assert.throws(() => validateStyle({ ...base, version: 3 }));
  assert.throws(() => validateStyle({ ...base, version: 0 }));
  assert.throws(() => validateStyle({ ...base,
    layers: [{ ...base.layers[0], source: "nope" }] }));
  assert.throws(() => validateStyle({ ...base,
    layers: [{ ...base.layers[0], type: "raster" }] }));
  assert.throws(() => validateStyle({ ...base,
    layers: [{ id: "x", type: "symbol", source: "s" }] })); // no text-field
});

test("v2 raster + hillshade layers", () => {
  const v2 = {
    version: 2, background: "#101828",
    sources: {
      dem: { type: "dem",
             tiles: ["http://x/dem/{z}/{x}/{y}.png"] },
      img: { type: "raster",
             tiles: ["http://x/img/{z}/{x}/{y}.webp"] },
      vec: { type: "pmtiles", url: "http://x/a.pmtiles" },
    },
    layers: [
      { id: "hs", type: "hillshade", source: "dem",
        paint: { "hillshade-altitude": 45,
                 "hillshade-exaggeration": ["interpolate", "linear",
                   ["zoom"], 4, 1, 12, 2] } },
      { id: "sat", type: "raster", source: "img",
        paint: { "raster-opacity": 0.8, "raster-saturation": 1.2 } },
      { id: "fill", type: "fill", source: "vec",
        "source-layer": "country", paint: { "fill-color": "#abc" } },
    ],
  };
  assert.equal(validateStyle(v2), v2);
});

test("v2 rejects incompatible source/layer pairs", () => {
  const bad = {
    version: 2,
    sources: {
      dem: { type: "dem", tiles: ["http://x/{z}/{x}/{y}.png"] },
      img: { type: "raster", tiles: ["http://x/{z}/{x}/{y}.png"] },
    },
    layers: [
      { id: "a", type: "raster", source: "dem" },       // raster<-dem
      { id: "b", type: "hillshade", source: "img" },    // hill<-raster
      { id: "c", type: "raster" },                      // no source
      { id: "d", type: "raster", source: "img",
        "source-layer": "x" },                          // source-layer n/a
    ],
  };
  assert.throws(() => validateStyle(bad));
});

test("expressions: get/zoom/interpolate/step/case", () => {
  const ctx = { properties: { name: "Oslo", pop: 700000 }, zoom: 5 };
  assert.equal(evalExpr(["get", "name"], ctx), "Oslo");
  assert.equal(evalExpr(["zoom"], ctx), 5);
  assert.equal(evalExpr(["==", ["get", "pop"], 700000], ctx), true);
  const w = evalExpr(["interpolate", "linear", ["zoom"],
                      0, 1, 10, 3], ctx);
  assert.ok(Math.abs(w - 2) < 1e-9);
  assert.equal(evalExpr(["step", ["zoom"], 1, 3, 2, 8, 4], ctx), 2);
  assert.equal(evalExpr(["case", ["==", ["get", "pop"], 1], "a",
                         "b"], ctx), "b");
});

test("filter + paint resolution", () => {
  const layer = { filter: ["==", ["get", "kind"], "city"],
                  paint: { "fill-color": ["case",
                    ["==", ["get", "name"], "X"], "#f00", "#0f0"] } };
  assert.equal(evalFilter(layer.filter, { kind: "city" }, 3), true);
  assert.equal(evalFilter(layer.filter, { kind: "town" }, 3), false);
  assert.deepEqual(resolvePaint(layer, { name: "X" }, 3)["fill-color"],
                   "#f00");
  assert.deepEqual(resolvePaint(layer, { name: "Y" }, 3)["fill-color"],
                   "#0f0");
});
