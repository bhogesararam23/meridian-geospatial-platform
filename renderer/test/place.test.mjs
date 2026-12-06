import test from "node:test";
import assert from "node:assert/strict";
import {
  formatPlace, formatSearchHit, suggestionText, describeCoverage, rememberSearch,
} from "../src/place.js";

test("place panel uses only properties that exist", () => {
  const view = formatPlace({
    layer: "city",
    props: { name: "Zurich", population: 402000, public_id: "mer:entity/1" },
  });
  assert.equal(view.name, "Zurich");
  assert.deepEqual(view.facts.map(f => f.label), ["Kind", "Population", "Identifier"]);
  assert.equal(view.facts[1].value, "402,000");
});

test("missing population is omitted, not invented", () => {
  const view = formatPlace({ layer: "road", props: { name: "Main" } });
  assert.equal(view.facts.some(f => f.label === "Population"), false);
  const unnamed = formatPlace({ props: {} });
  assert.equal(unnamed.name, "Unnamed feature");
});

test("search hit keeps country and does not invent a description", () => {
  const view = formatSearchHit({
    name: "Bern", feature_type: "locality", country_code: "CH",
    coordinate: { lon: 7.45, lat: 46.95 }, confidence: "high",
  });
  assert.equal(view.name, "Bern");
  assert.equal(view.facts.find(f => f.label === "Country").value, "CH");
  assert.equal(view.raw.description, undefined);
});

test("suggestion text joins only present context", () => {
  assert.deepEqual(
    suggestionText({ name: "Osaka", feature_type: "locality", country_code: "JP" }),
    { title: "Osaka", detail: "locality · JP" });
  assert.deepEqual(suggestionText({ display_name: "東京" }),
    { title: "東京", detail: "" });
});

test("coverage copy refuses to claim a world map", () => {
  const empty = describeCoverage({
    vector_tiles: [], routing: null, search: null, raster_tiles: [],
  });
  assert.match(empty.headline, /No published map tiles/);
  assert.match(empty.lines.join(" "), /not worldwide|unavailable|No road/i);

  const some = describeCoverage({
    vector_tiles: [{
      tileset_key: "pilot", min_zoom: 0, max_zoom: 7, tile_count: 12,
      bounds: { west: 5, south: 45, east: 11, north: 48 },
    }],
    routing: { node_count: 10, edge_count: 12 },
    search: { documents: 40, scope: "ch" },
    raster_tiles: [],
  });
  assert.match(some.headline, /not complete world coverage/);
  assert.match(some.lines[0], /45\.0° to 48\.0°/);
});

test("recent searches are deduped, newest first, and bounded", () => {
  assert.deepEqual(rememberSearch(["Bern", "Zurich"], "zurich"), ["zurich", "Bern"]);
  const many = rememberSearch(["a", "b", "c"], "d", 2);
  assert.deepEqual(many, ["d", "a"]);
  assert.deepEqual(rememberSearch(["a"], "  "), ["a"]);
});
