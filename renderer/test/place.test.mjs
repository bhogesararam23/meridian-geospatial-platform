import test from "node:test";
import assert from "node:assert/strict";
import {
  formatPlace, formatSearchHit, suggestionText, describeCoverage, rememberSearch,
  summarizeCells, matchedName, openingView,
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
  assert.deepEqual(
    suggestionText({
      name: "Utrecht", entity_class: "boundary", feature_type: "region",
      admin1: "Utrecht", country_code: "NL",
    }),
    { title: "Utrecht", detail: "boundary · Utrecht · NL" });
  assert.deepEqual(suggestionText({ display_name: "東京" }),
    { title: "東京", detail: "" });
});

test("a hit found by another name says which name matched", () => {
  const cairo = { name: "Cairo", entity_class: "place", feature_type: "locality",
    admin1: "Cairo", country_code: "EG", matched_name: { name: "القاهرة" } };
  assert.deepEqual(suggestionText(cairo),
    { title: "Cairo", detail: "locality · Cairo · EG", matched: "القاهرة" });
  assert.equal(formatSearchHit(cairo).facts
    .find(f => f.label === "Matched name").value, "القاهرة");
  // suggestions put the matched name in `name`
  const hanoi = { name: "Hà Nội", display_name: "Hanoi" };
  assert.equal(matchedName(hanoi), "Hà Nội");
  assert.equal(formatSearchHit(hanoi).name, "Hanoi");
  // same name, whatever its case or Unicode form
  assert.equal(matchedName({ name: "Hà Nội", matched_name: { name: "HÀ NỘI".normalize("NFD") } }), "");
  assert.equal(matchedName({ name: "Bern", matched_name: null }), "");
});

test("a city and the province sharing its name are told apart", () => {
  const kinds = ["locality", "region"].map(feature_type =>
    suggestionText({ name: "Hanoi", entity_class: "place", feature_type }).detail);
  assert.deepEqual(kinds, ["locality", "region"]);
});

test("the map opens at the service centre, else the extent centre", () => {
  assert.deepEqual(openingView({ center: [138, 36, 5], bounds: [30, 0, 155, 46], maxzoom: 8 }),
    { lon: 138, lat: 36, zoom: 5 });
  assert.deepEqual(openingView({ bounds: [4, 50, 8, 54], maxzoom: 3 }),
    { lon: 6, lat: 52, zoom: 3 });
  assert.deepEqual(openingView({ center: [null, 1, 2], bounds: [0, 0, 2, 2] }),
    { lon: 1, lat: 1, zoom: 4 });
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

  // a misplaced record stretches the full extent; the data is elsewhere
  const jp = { vector_tiles: [{ tileset_key: "jp", min_zoom: 0, max_zoom: 8, tile_count: 223,
    bounds: { west: 30.9, south: 0, east: 154.7, north: 46.1 } }] };
  const line = describeCoverage(jp, { jp: [129.4, 31.4, 143.4, 43.1] }).lines[0];
  assert.match(line, /Most of its data lies within about 31\.4° to 43\.1° latitude, 129\.4° to 143\.4° longitude\./);
  assert.match(line, /outermost tiles reach 0\.0° to 46\.1° latitude, 30\.9° to 154\.7° longitude\.$/);
  for (const other of [{}, { other: [1, 2, 3, 4] }, { jp: [1, 2] }, { jp: null }]) {
    assert.match(describeCoverage(jp, other).lines[0], /223 tiles, about 0\.0° to 46\.1°/);
  }

  const multi = describeCoverage({
    vector_tiles: [], routing: null, search: { documents: 12, scope: "nl" },
    raster_tiles: [],
    dimensions: {
      administrative: { state: "exists", entity_count: 0 },
      search: { state: "exists", documents: 0 },
      streets_and_addresses: { state: "unavailable", address_count: 0 },
      provenance: { state: "verified" },
    },
    known_gaps: ["No street-address points published in this stack."],
    freshness: {
      cadence: { status: "unknown" },
      snapshots: { status: "unknown" },
    },
  });
  assert.match(multi.lines.join(" "), /Street-address points are unavailable/);
  assert.match(multi.lines.join(" "), /Administrative source records exist but are not published/);
  assert.match(multi.lines.join(" "), /Search source records exist but are not published/);
  assert.match(multi.lines.join(" "), /Dataset provenance status: verified/);
  assert.match(multi.lines.join(" "), /Dataset cadence status: unknown/);
  assert.match(multi.lines.join(" "), /Snapshot freshness status: unknown/);
  assert.match(multi.lines.join(" "), /Limitation: No street-address points/);
});

test("coverage copy reports unnamed published buildings honestly", () => {
  const view = describeCoverage({
    vector_tiles: [{ tileset_key: "nl", min_zoom: 0, max_zoom: 8, tile_count: 44 }],
    routing: null,
    search: { documents: 20, scope: "nl" },
    raster_tiles: [],
    dimensions: {
      buildings: { state: "published", entity_count: 80, search_doc_count: 0 },
    },
  });
  const text = view.lines.join(" ");
  assert.match(text, /Building footprints are published \(80\) but unnamed, so they are not searchable/);
  assert.doesNotMatch(text, /Building coverage: api_available/);
});

test("coverage copy keeps independent review distinct from licence verified", () => {
  const view = describeCoverage({
    vector_tiles: [{ tileset_key: "nl", min_zoom: 0, max_zoom: 6, tile_count: 19 }],
    routing: null,
    search: { documents: 20, scope: "nl" },
    raster_tiles: [],
    dimensions: {
      provenance: {
        state: "incomplete",
        published_datasets: 2,
        independently_verified_datasets: 0,
      },
    },
    freshness: {
      cadence: { status: "aging" },
      snapshots: { status: "unknown" },
    },
  });
  const text = view.lines.join(" ");
  assert.match(text, /0 of 2 published datasets independently verified/);
  assert.match(text, /Dataset provenance status: incomplete/);
  assert.doesNotMatch(text, /independently verified: yes/i);
  assert.match(text, /Snapshot freshness status: unknown \(missing probes are unknown, not current\)/);

  const dishonest = describeCoverage({
    vector_tiles: [],
    routing: null,
    search: null,
    raster_tiles: [],
    dimensions: {
      provenance: {
        state: "verified",
        published_datasets: 2,
        independently_verified_datasets: 0,
      },
    },
  });
  const dishonestText = dishonest.lines.join(" ");
  assert.match(dishonestText, /Dataset provenance status: incomplete/);
  assert.match(dishonestText, /0 of 2 published datasets independently verified/);
  assert.doesNotMatch(dishonestText, /Dataset provenance status: verified/);
});

test("missing freshness fields are omitted rather than invented", () => {
  const view = describeCoverage({
    vector_tiles: [], routing: null, search: null, raster_tiles: [],
    dimensions: { provenance: { state: "unavailable" } },
  });
  const text = view.lines.join(" ");
  assert.match(text, /Dataset provenance status: unavailable/);
  assert.doesNotMatch(text, /Snapshot freshness status/);
  assert.doesNotMatch(text, /independently verified/);
});

test("measured cells become rings and stay bounded", () => {
  const view = summarizeCells({
    zoom: 2,
    cells: [
      { x: 2, y: 1, staged: 10, served: 4, country: "CH" },
      { x: 0, y: 0, staged: 3, served: 0, country: "NZ" },
    ],
    summary: { cells: 2, unserved_cells: 1 },
  }, 1);
  assert.equal(view.truncated, true);
  assert.equal(view.rings.length, 1);
  assert.equal(view.rings[0].ring.length, 5);
  assert.equal(view.rings[0].served, true);
  const empty = summarizeCells({ zoom: 3, cells: [] });
  assert.equal(empty.total, 0);
});
test("recent searches are deduped, newest first, and bounded", () => {
  assert.deepEqual(rememberSearch(["Bern", "Zurich"], "zurich"), ["zurich", "Bern"]);
  const many = rememberSearch(["a", "b", "c"], "d", 2);
  assert.deepEqual(many, ["d", "a"]);
  assert.deepEqual(rememberSearch(["a"], "  "), ["a"]);
});
