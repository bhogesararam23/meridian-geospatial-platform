// GEO-0009/G: text profiling tests — grapheme segmentation, script
// classification, shaping/RTL flags. Pure module, no DOM required.
// Non-ASCII literals use \u escapes so the file survives any encoding.
import test from "node:test";
import assert from "node:assert/strict";
import {
  segmentGraphemes, classifyCluster, needsShaping, isRTL, textProfile,
} from "../src/text.js";

// script samples
const E_ACUTE = "é";            // e + combining acute (2 code points)
const CYRILLIC = "я";         // U+044F
const GREEK = "α";            // U+03B1
const CJK = "中";            // U+4E2D
const ARABIC = "م";           // U+0645
const HEBREW = "ש";           // U+05E9
const DEVANAGARI = "क";       // U+0915
const THAI = "ก";             // U+0E01
const FAMILY = "👨‍👩‍👧";       // ZWJ emoji sequence
const FLAG = "🇺🇸";            // regional indicator pair

test("segmentGraphemes splits user-perceived characters", () => {
  assert.deepEqual(segmentGraphemes("a" + FAMILY + "b"),
                   ["a", FAMILY, "b"]);
  assert.deepEqual(segmentGraphemes(E_ACUTE), [E_ACUTE]);
  assert.deepEqual(segmentGraphemes(FLAG), [FLAG]);
});

test("segmentGraphemes handles empty and ascii", () => {
  assert.deepEqual(segmentGraphemes(""), []);
  assert.deepEqual(segmentGraphemes("abc"), ["a", "b", "c"]);
});

test("classifyCluster resolves base script through marks", () => {
  assert.equal(classifyCluster("e"), "latin");
  assert.equal(classifyCluster(E_ACUTE), "latin");
  assert.equal(classifyCluster(CYRILLIC), "cyrillic");
  assert.equal(classifyCluster(GREEK), "greek");
  assert.equal(classifyCluster(CJK), "cjk");
  assert.equal(classifyCluster(ARABIC), "arabic");
  assert.equal(classifyCluster(HEBREW), "hebrew");
  assert.equal(classifyCluster(DEVANAGARI), "indic");
  assert.equal(classifyCluster(THAI), "thai");
  assert.equal(classifyCluster("!"), "common");
});

test("needsShaping flags complex scripts only", () => {
  assert.equal(needsShaping("arabic"), true);
  assert.equal(needsShaping("hebrew"), true);
  assert.equal(needsShaping("indic"), true);
  assert.equal(needsShaping("latin"), false);
  assert.equal(needsShaping("cjk"), false);   // ideographs need no joining
  assert.equal(needsShaping("cyrillic"), false);
});

test("isRTL flags arabic and hebrew", () => {
  assert.equal(isRTL("arabic"), true);
  assert.equal(isRTL("hebrew"), true);
  assert.equal(isRTL("latin"), false);
  assert.equal(isRTL("cjk"), false);
});

test("textProfile summarizes a multilingual label", () => {
  const p = textProfile("Zürich " + CJK + ARABIC);
  assert.ok(p.scripts.includes("latin"));
  assert.ok(p.scripts.includes("cjk"));
  assert.ok(p.scripts.includes("arabic"));
  assert.equal(p.complex, true);   // arabic needs shaping
  assert.equal(p.rtl, true);
  assert.ok(p.clusterCount > 5);

  const plain = textProfile("Springfield");
  assert.equal(plain.complex, false);
  assert.equal(plain.rtl, false);
  assert.deepEqual(plain.scripts, ["latin"]);
});
