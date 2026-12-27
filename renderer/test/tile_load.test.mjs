import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { TILE_LOAD_CONCURRENCY } from "../src/engine.js";

test("tile loads are capped so search can share the gateway", () => {
  assert.equal(TILE_LOAD_CONCURRENCY, 4);
  const src = readFileSync(new URL("../src/engine.js", import.meta.url), "utf8");
  assert.match(src, /this\._inflight\.size >= TILE_LOAD_CONCURRENCY/);
});

test("geocode and autocomplete wait longer than the old 8s abort", () => {
  const src = readFileSync(new URL("../src/main.js", import.meta.url), "utf8");
  assert.match(src, /const SEARCH_TIMEOUT_MS = 20000/);
  assert.match(src, /geocode\/forward[\s\S]*SEARCH_TIMEOUT_MS/);
  assert.match(src, /autocomplete[\s\S]*SEARCH_TIMEOUT_MS/);
});
