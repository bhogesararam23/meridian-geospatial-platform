// Missing-glyph (tofu) detection for label text (GEO-0011 M9-F). Browser-only:
// it needs a 2D canvas.
//
// Labels are drawn with the PLATFORM font stack (`system-ui, sans-serif`), so
// whether a script renders depends on the host's installed fonts. A cluster is
// MISSING when its rendering is identical to the rendering of a code point no
// font has (U+10FFFF, a noncharacter -> the font's .notdef box), or when it
// draws nothing at all although it is not whitespace.
//
// Honest limits: this detects "no glyph", not "wrong glyph" or a bad shaping
// result; a font whose .notdef is blank is caught by the "draws nothing" rule.

import { segmentGraphemes, classifyCluster } from "./text.js";

const PROBE_PX = 28;
const NOTDEF = "\u{10FFFF}";

export function makeGlyphChecker(createCanvas, font = `${PROBE_PX}px system-ui, sans-serif`) {
  const cv = createCanvas(PROBE_PX * 4, PROBE_PX * 2);
  const ctx = cv.getContext("2d", { willReadFrequently: true });
  const sig = (s) => {
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.font = font;
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = "#000";
    ctx.fillText(s, 4, PROBE_PX * 1.3);
    const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
    let h = 2166136261, ink = 0;
    for (let i = 3; i < d.length; i += 4) {
      const a = d[i];
      if (a) ink++;
      h = Math.imul(h ^ a, 16777619) >>> 0;
    }
    return { h, ink };
  };
  const notdef = sig(NOTDEF);
  const cache = new Map();
  const isMissing = (cluster) => {
    if (/^\s*$/.test(cluster)) return false;
    let v = cache.get(cluster);
    if (v === undefined) {
      const r = sig(cluster);
      v = r.ink === 0 || (r.h === notdef.h && r.ink === notdef.ink);
      cache.set(cluster, v);
    }
    return v;
  };
  /** -> { missing: [cluster,...], scripts: [script of each missing cluster] } */
  return {
    notdefInk: notdef.ink,
    isMissing,
    check(text) {
      const missing = [], scripts = new Set();
      for (const cl of segmentGraphemes(text)) {
        if (cl.codePointAt(0) < 0x80 && cl.length === 1) continue;   // ASCII is always renderable
        if (isMissing(cl)) { missing.push(cl); scripts.add(classifyCluster(cl)); }
      }
      return { missing, scripts: [...scripts].sort() };
    },
  };
}
