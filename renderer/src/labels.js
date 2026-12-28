// Label placement (GEO-0011 M9-F) — pure, no DOM/GL, node-testable.
//
// Greedy collision resolution in CSS-pixel space. Labels are considered in a
// FIXED priority order and a label is dropped iff its box overlaps a label
// that was already placed (unless it allows overlap):
//
//   1. layer order (lower layer index first)
//   2. text-priority, HIGHER first      <- was missing: within a layer the
//      order used to be the tile's feature order, so a hamlet could suppress
//      a city that happened to follow it in the tile
//   3. larger text-size first
//   4. input order (stable) — makes the result deterministic
//
// A label's identity for ordering never depends on its text width.

/** Collision rank: settlements beat administrative units even when the
 *  admin unit carries a larger population (live NL: Gemeente Amsterdam
 *  941927 suppressed Amsterdam PPLC 741636). Population breaks ties
 *  inside a rank. Unknown codes sit between settlements and ADM*. */
export function labelPriority(featureCode, population) {
  const pop = Number(population);
  const safePop = Number.isFinite(pop) && pop > 0 ? pop : 0;
  const code = typeof featureCode === "string"
    ? featureCode.trim().toUpperCase() : "";
  let rank = 3;
  if (code === "PPLC") rank = 7;
  else if (code.startsWith("PPLA")) rank = 6;
  else if (code.startsWith("PPL")) rank = 5;
  else if (code.startsWith("PCL")) rank = 2;
  else if (code.startsWith("ADM")) rank = 1;
  return rank * 1_000_000_000 + safePop;
}

export function orderLabels(labels) {
  return labels
    .map((l, i) => [l, i])
    .sort(([a, i], [b, j]) =>
      (a.order - b.order) ||
      ((b.priority ?? 0) - (a.priority ?? 0)) ||
      (b.sizePx - a.sizePx) ||
      (i - j))
    .map(([l]) => l);
}

/**
 * @param labels  [{ux,uy,text,sizePx,order,priority?,allowOverlap?}] (unit coords)
 * @param measure (text,sizePx,label) -> {w,h} in CSS px
 * @param cam     {center:[ux,uy], zoom, viewCssW, viewCssH}
 * @param sorted  true when `labels` is already in orderLabels order
 * @returns [{label, box:[x0,y0,x1,y1], sx, sy}] placed labels, in placement order
 */
export function placeLabels(labels, measure, cam, sorted = false) {
  const ppuCss = 256 * 2 ** cam.zoom;
  const placed = [];
  const out = [];
  for (const lb of sorted ? labels : orderLabels(labels)) {
    const sx = (lb.ux - cam.center[0]) * ppuCss + cam.viewCssW / 2;
    const sy = (lb.uy - cam.center[1]) * ppuCss + cam.viewCssH / 2;
    const m = measure(lb.text, lb.sizePx, lb);
    const box = [sx - m.w / 2, sy - m.h / 2, sx + m.w / 2, sy + m.h / 2];
    if (!lb.allowOverlap) {
      let hit = false;
      for (const p of placed) {
        if (box[0] < p[2] && box[2] > p[0] && box[1] < p[3] && box[3] > p[1]) {
          hit = true; break;
        }
      }
      if (hit) continue;
    }
    placed.push(box);
    out.push({ label: lb, box, sx, sy });
  }
  return out;
}

/** Cache key for a rasterised label. Fields are joined with a separator that
 *  cannot occur in any of them: plain concatenation let (text "X", 11 px) and
 *  (text "X1", 1 px) share a key. */
export function labelKey(text, fpx, fg, hg, hw) {
  return [text, fpx, fg, hg, hw].join("\u0000");
}

/**
 * Rasterised labels, least recently used first.
 *
 * Eviction happens only in trim(), which the engine calls after drawing. A
 * frame records its textures before it draws them, so evicting while the
 * frame is assembled deleted textures it still needed: WebGL then drew the
 * last bound label in their place, and the map showed wrong names wherever
 * more labels were visible than the cache held.
 */
export class LabelCache {
  constructor(limit, dispose) {
    this.limit = limit;
    this.dispose = dispose;
    this.entries = new Map();
    this.used = new Set();
  }

  get size() { return this.entries.size; }

  get(key) {
    const value = this.entries.get(key);
    if (value === undefined) return undefined;
    this.entries.delete(key);
    this.entries.set(key, value);
    this.used.add(key);
    return value;
  }

  set(key, value) {
    this.entries.set(key, value);
    this.used.add(key);
  }

  /** Drop the least recently used labels the finished frame did not use. */
  trim() {
    for (const [key, value] of this.entries) {
      if (this.entries.size <= this.limit || this.used.has(key)) break;
      this.entries.delete(key);
      this.dispose(value);
    }
    this.used.clear();
  }
}

/**
 * CPU collision report for a placeLabels run (no canvas/GPU).
 * Counts placed vs suppressed candidates for regression benches.
 */
export function collisionReport(labels, measure, cam) {
  const input = Array.isArray(labels) ? labels : [];
  const placed = placeLabels(input, measure, cam);
  const placedRefs = new Set(placed.map((p) => p.label));
  let suppressed = 0;
  const suppressed_texts = [];
  for (const lb of input) {
    if (placedRefs.has(lb)) continue;
    if (lb.allowOverlap) continue;
    suppressed += 1;
    if (suppressed_texts.length < 8) {
      suppressed_texts.push(lb.text ?? "");
    }
  }
  return {
    input_count: input.length,
    placed_count: placed.length,
    suppressed_count: suppressed,
    placed_fraction: input.length ? placed.length / input.length : null,
    suppressed_texts,
    note:
      "CPU greedy collision report — not browser layout, GPU, or "
      + "accessibility audit.",
  };
}
