import test from "node:test";
import assert from "node:assert/strict";
import { orderLabels, placeLabels, labelKey, collisionReport, labelPriority,
  LabelCache } from "../src/labels.js";

const measure = (text, size) => ({ w: text.length * size * 0.6, h: size });
const cam = { center: [0.5, 0.5], zoom: 3, viewCssW: 800, viewCssH: 600 };
const at = (dxPx, dyPx, extra = {}) => {            // anchor at a CSS-pixel offset from centre
  const ppu = 256 * 2 ** cam.zoom;
  return { ux: 0.5 + dxPx / ppu, uy: 0.5 + dyPx / ppu, sizePx: 12, order: 0, ...extra };
};
const overlaps = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];

test("a higher-priority label wins a collision regardless of feature order", () => {
  // REGRESSION: the village comes first in the tile, the city second; the old
  // order (layer, size, input) let the village suppress the city.
  const village = at(0, 0, { text: "Hamlet", priority: 100 });
  const city = at(5, 0, { text: "Metropolis", priority: 2_000_000 });
  const out = placeLabels([village, city], measure, cam);
  assert.deepEqual(out.map(p => p.label.text), ["Metropolis"]);
});

test("equal priority falls back to size, then input order (deterministic)", () => {
  const a = at(0, 0, { text: "AAAA", priority: 5, sizePx: 12 });
  const b = at(3, 0, { text: "BBBB", priority: 5, sizePx: 16 });
  assert.deepEqual(placeLabels([a, b], measure, cam).map(p => p.label.text), ["BBBB"]);
  const c = at(0, 0, { text: "CCCC", sizePx: 12 }), d = at(2, 0, { text: "DDDD", sizePx: 12 });
  assert.deepEqual(placeLabels([c, d], measure, cam).map(p => p.label.text), ["CCCC"]);
  assert.deepEqual(placeLabels([d, c], measure, cam).map(p => p.label.text), ["DDDD"]);
});

test("layer order beats priority", () => {
  const low = at(0, 0, { text: "Layer0", order: 0, priority: 0 });
  const high = at(2, 0, { text: "Layer1", order: 1, priority: 9e9 });
  assert.deepEqual(placeLabels([high, low], measure, cam).map(p => p.label.text), ["Layer0"]);
});

test("allowOverlap labels are placed over others", () => {
  const a = at(0, 0, { text: "Base" });
  const b = at(1, 0, { text: "Over", allowOverlap: true, order: 1 });
  assert.equal(placeLabels([a, b], measure, cam).length, 2);
});

test("non-overlapping labels are all kept", () => {
  const ls = [0, 1, 2, 3].map(i => at(i * 200 - 300, 0, { text: "Label" }));
  assert.equal(placeLabels(ls, measure, cam).length, 4);
});

test("property: no two placed (non-overlap) labels ever intersect; result is order-independent", () => {
  let seed = 12345;
  const rnd = () => (seed = (seed * 1664525 + 1013904223) >>> 0) / 2 ** 32;
  for (let trial = 0; trial < 200; trial++) {
    const ls = Array.from({ length: 40 }, (_, i) => at(
      (rnd() - 0.5) * 700, (rnd() - 0.5) * 500,
      { text: "X".repeat(1 + Math.floor(rnd() * 9)), sizePx: 10 + Math.floor(rnd() * 8),
        priority: Math.floor(rnd() * 5), order: Math.floor(rnd() * 3), id: i }));
    const out = placeLabels(ls, measure, cam);
    for (let i = 0; i < out.length; i++)
      for (let j = i + 1; j < out.length; j++)
        assert.ok(!overlaps(out[i].box, out[j].box), `trial ${trial}: ${i} overlaps ${j}`);
    // permuting the input must not change WHICH labels survive when keys are unique
    const shuffled = [...ls].sort(() => rnd() - 0.5);
    const a = new Set(out.map(p => p.label.id));
    const b = new Set(placeLabels(shuffled, measure, cam).map(p => p.label.id));
    // ties (same order/priority/size) may differ by input order; with ties the
    // sets can differ, so only require equality when all keys are distinct
    const keys = ls.map(l => `${l.order}|${l.priority}|${l.sizePx}`);
    if (new Set(keys).size === keys.length) assert.deepEqual([...a].sort(), [...b].sort());
  }
});

test("orderLabels is stable and does not mutate its input", () => {
  const ls = [{ order: 0, sizePx: 12, text: "a" }, { order: 0, sizePx: 12, text: "b" }];
  const snapshot = JSON.stringify(ls);
  assert.deepEqual(orderLabels(ls).map(l => l.text), ["a", "b"]);
  assert.equal(JSON.stringify(ls), snapshot);
});

test("label cache keys cannot collide across different (text, size) pairs", () => {
  // REGRESSION: `${text}${fpx}…` made ("X",11) and ("X1",1) the same key
  assert.notEqual(labelKey("X", 11, "c", "h", 1), labelKey("X1", 1, "c", "h", 1));
  assert.notEqual(labelKey("a", 1, "1c", "h", 0), labelKey("a1", 1, "c", "h", 0));
  assert.equal(labelKey("Zürich", 12, "c", "h", 2), labelKey("Zürich", 12, "c", "h", 2));
});

test("label cache never disposes a label the current frame still draws", () => {
  const gone = [];
  const cache = new LabelCache(4, v => gone.push(v));
  const frame = (keys) => {
    for (const k of keys) if (!cache.get(k)) cache.set(k, k);
    assert.deepEqual(gone.filter(v => keys.includes(v)), [], "disposed before the draw");
    cache.trim();
  };
  const dense = Array.from({ length: 10 }, (_, i) => `d${i}`);
  frame(dense);
  assert.equal(cache.size, 10);          // a dense frame may exceed the limit
  assert.deepEqual(gone, []);
  frame(["d0", "x"]);                    // d0 is the oldest entry and is reused
  assert.equal(cache.size, 4);
  assert.deepEqual(gone, ["d1", "d2", "d3", "d4", "d5", "d6", "d7"]);
  assert.equal(cache.get("d0"), "d0");
});

test("settlement feature codes outrank larger administrative populations", () => {
  // REGRESSION: live NL tiles labelled Gemeente Amsterdam (ADM2, 941927)
  // over Amsterdam (PPLC, 741636) when priority was population alone.
  const city = labelPriority("PPLC", 741636);
  const gemeente = labelPriority("ADM2", 941927);
  const province = labelPriority("ADM1", 1415104);
  assert.ok(city > gemeente);
  assert.ok(city > province);
  assert.ok(labelPriority("PPLA", 376435) > labelPriority("ADM2", 378121));
  const amsterdam = at(0, 0, { text: "Amsterdam", priority: city });
  const admin = at(4, 0, { text: "Gemeente Amsterdam", priority: gemeente });
  assert.deepEqual(placeLabels([admin, amsterdam], measure, cam).map(p => p.label.text),
                   ["Amsterdam"]);
});

test("collisionReport counts suppressed candidates", () => {
  const village = at(0, 0, { text: "Hamlet", priority: 100 });
  const city = at(5, 0, { text: "Metropolis", priority: 2_000_000 });
  const rep = collisionReport([village, city], measure, cam);
  assert.equal(rep.input_count, 2);
  assert.equal(rep.placed_count, 1);
  assert.equal(rep.suppressed_count, 1);
  assert.deepEqual(rep.suppressed_texts, ["Hamlet"]);
});
