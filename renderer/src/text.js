// Meridian text profiling (GEO-0009 / M7, Workstream G).
//
// Pure, node-testable helpers for the label pipeline. Rasterization and
// shaping are delegated to the platform text engine (Canvas2D
// measureText/fillText), which handles grapheme clusters, bidi
// reordering, ligatures, and complex-script joining correctly. This
// module provides the *profiling* layer: segmenting text into grapheme
// clusters and classifying the scripts present so callers can disclose
// coverage and flag text that needs complex shaping.
//
// Honest scope: we do NOT reimplement the Unicode Bidirectional
// Algorithm or OpenType shaping here — the platform engine does. What
// we guarantee is correct segmentation inputs, script coverage
// reporting, and deterministic behaviour for tests.

// Script ranges keyed by short tag. First match wins; combining marks
// and format characters inherit the preceding cluster's script via
// segment-level classification (see classifyCluster).
const RANGES = [
  [0x0000, 0x024F, "latin"],        // Basic Latin + Latin-1 + Ext-A
  [0x1E00, 0x1EFF, "latin"],        // Latin Extended Additional
  [0x0370, 0x03FF, "greek"],
  [0x0400, 0x052F, "cyrillic"],
  [0x0530, 0x058F, "armenian"],
  [0x0590, 0x05FF, "hebrew"],
  [0x0600, 0x06FF, "arabic"],
  [0x0750, 0x077F, "arabic"],       // Arabic Supplement
  [0x08A0, 0x08FF, "arabic"],       // Arabic Extended-A
  [0xFB50, 0xFDFF, "arabic"],       // Arabic Presentation Forms-A
  [0xFE70, 0xFEFF, "arabic"],       // Arabic Presentation Forms-B
  [0x0900, 0x097F, "indic"],        // Devanagari
  [0x0980, 0x09FF, "indic"],        // Bengali
  [0x0A00, 0x0A7F, "indic"],        // Gurmukhi
  [0x0A80, 0x0AFF, "indic"],        // Gujarati
  [0x0B00, 0x0B7F, "indic"],        // Oriya
  [0x0B80, 0x0BFF, "indic"],        // Tamil
  [0x0C00, 0x0C7F, "indic"],        // Telugu
  [0x0C80, 0x0CFF, "indic"],        // Kannada
  [0x0D00, 0x0D7F, "indic"],        // Malayalam
  [0x0D80, 0x0DFF, "indic"],        // Sinhala
  [0x0E00, 0x0E7F, "thai"],
  [0x0E80, 0x0EFF, "lao"],
  [0x1000, 0x109F, "myanmar"],
  [0x1780, 0x17FF, "khmer"],
  [0x10A0, 0x10FF, "georgian"],
  [0x1100, 0x11FF, "hangul-jamo"],
  [0x1E00, 0x1EFF, "latin"],
  [0x2E80, 0x2EFF, "cjk"],          // CJK Radicals
  [0x2F00, 0x2FDF, "cjk"],          // Kangxi Radicals
  [0x3000, 0x303F, "cjk"],          // CJK Symbols and Punctuation
  [0x3040, 0x30FF, "cjk"],          // Hiragana + Katakana
  [0x3100, 0x312F, "cjk"],          // Bopomofo
  [0x3130, 0x318F, "cjk"],          // Hangul Compatibility Jamo
  [0x31F0, 0x31FF, "cjk"],          // Katakana Phonetic Extensions
  [0x31C0, 0x31EF, "cjk"],          // CJK Strokes
  [0x3400, 0x4DBF, "cjk"],          // CJK Ext A
  [0x4E00, 0x9FFF, "cjk"],          // CJK Unified Ideographs
  [0xA960, 0xA97F, "hangul-jamo"],
  [0xAC00, 0xD7AF, "cjk"],          // Hangul Syllables
  [0xF900, 0xFAFF, "cjk"],          // CJK Compatibility Ideographs
  [0xFF00, 0xFFEF, "cjk"],          // Halfwidth/Fullwidth Forms
  [0x2000, 0x206F, "common"],       // General Punctuation
  [0x20A0, 0x20BF, "common"],       // Currency Symbols
  [0x2100, 0x214F, "common"],       // Letterlike Symbols (incl. ℃)
  [0x2190, 0x21FF, "common"],       // Arrows
  [0x2200, 0x22FF, "common"],       // Mathematical Operators
  [0x2460, 0x24FF, "common"],       // Enclosed Alphanumerics
  [0x2500, 0x257F, "common"],       // Box Drawing
  [0x25A0, 0x25FF, "common"],       // Geometric Shapes
  [0x2600, 0x26FF, "common"],       // Misc Symbols (incl. weather)
  [0x2700, 0x27BF, "common"],       // Dingbats
  [0xFE00, 0xFE0F, "common"],       // Variation Selectors
  [0x1F000, 0x1FAFF, "emoji"],
  [0xE0000, 0xE01EF, "emoji"],      // Tags + variation selectors suppl.
];

// Scripts that require OpenType shaping (contextual joining, reordering,
// or vowel-sign placement) to render correctly. Platform canvas shaping
// handles them; this flag exists for coverage disclosure and tests.
const COMPLEX_SCRIPTS = new Set([
  "arabic", "hebrew", "indic", "thai", "lao", "myanmar", "khmer",
]);

// Right-to-left scripts (bidi classes R/AL). Used for coverage
// disclosure — actual reordering is delegated to the platform engine.
const RTL_SCRIPTS = new Set(["arabic", "hebrew"]);

const _segmenter = (() => {
  try {
    return typeof Intl !== "undefined" && Intl.Segmenter
      ? new Intl.Segmenter(undefined, { granularity: "grapheme" })
      : null;
  } catch {
    return null;
  }
})();

/** Split text into grapheme clusters (user-perceived characters). */
export function segmentGraphemes(text) {
  const s = String(text ?? "");
  if (!s) return [];
  if (_segmenter) {
    const out = [];
    for (const seg of _segmenter.segment(s)) out.push(seg.segment);
    return out;
  }
  // fallback: code points (splits combining sequences — disclosed)
  return Array.from(s);
}

function _scriptOfCp(cp) {
  // combining marks / format chars inherit "common" — the cluster-level
  // classifier resolves inheritance from the base character
  if ((cp >= 0x0300 && cp <= 0x036F) ||
      (cp >= 0x1AB0 && cp <= 0x1AFF) ||
      (cp >= 0x1DC0 && cp <= 0x1DFF) ||
      (cp >= 0x20D0 && cp <= 0x20FF) ||
      (cp >= 0xFE20 && cp <= 0xFE2F)) return "mark";
  if (cp >= 0x200B && cp <= 0x200F) return "format";   // ZWSP/ZWNJ/ZWJ
  if (cp >= 0x202A && cp <= 0x202E) return "format";   // bidi embeddings
  if (cp === 0x00AD) return "format";                 // soft hyphen
  // ASCII: letters are latin; digits/punctuation are common
  if (cp < 0x80) {
    return (cp >= 0x41 && cp <= 0x5A) || (cp >= 0x61 && cp <= 0x7A)
      ? "latin" : "common";
  }
  for (const [lo, hi, tag] of RANGES) {
    if (cp >= lo && cp <= hi) return tag;
  }
  return "unknown";
}

/**
 * Classify one grapheme cluster. Combining marks, variation selectors,
 * ZWJ sequences and format characters inherit the script of the first
 * "real" base character so "é" (e + U+0301) reports latin, not mark.
 */
export function classifyCluster(cluster) {
  const cps = Array.from(cluster).map((c) => c.codePointAt(0));
  let fallback = "common";
  for (const cp of cps) {
    const s = _scriptOfCp(cp);
    if (s === "mark" || s === "format") continue;
    if (fallback === "common" || fallback === "unknown") fallback = s;
    if (s !== "common") return s;
  }
  return fallback === "common" || fallback === "unknown"
    ? "common" : fallback;
}

/** True when the script needs OpenType shaping to render correctly. */
export function needsShaping(script) {
  return COMPLEX_SCRIPTS.has(script);
}

/** True when the script is written right-to-left. */
export function isRTL(script) {
  return RTL_SCRIPTS.has(script);
}

/**
 * Profile a label string: grapheme clusters + the set of scripts,
 * whether any cluster needs complex shaping, and whether any RTL
 * script is present. Used for coverage disclosure and tests.
 */
export function textProfile(text) {
  const clusters = segmentGraphemes(text);
  const scripts = new Set();
  let complex = false, rtl = false;
  for (const cl of clusters) {
    const s = classifyCluster(cl);
    scripts.add(s);
    if (needsShaping(s)) complex = true;
    if (isRTL(s)) rtl = true;
  }
  return { clusters, scripts: [...scripts].sort(), complex, rtl,
           clusterCount: clusters.length };
}
