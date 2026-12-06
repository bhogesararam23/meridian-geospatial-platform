import test from "node:test";
import assert from "node:assert/strict";
import {
  loadStore, savePlace, saveRoute, removePlace, clearKind, parseShare,
  shareQuery, dragIsClick, isCurrent,
} from "../src/session.js";

test("corrupt storage does not throw and starts empty", () => {
  assert.deepEqual(loadStore("{").places, []);
  assert.deepEqual(loadStore("[]").routes, []);
  assert.deepEqual(loadStore(null).places, []);
});

test("places require coordinates and ignore duplicates", () => {
  let s = savePlace(null, { name: "Bern", lon: 7.45, lat: 46.95 });
  s = savePlace(s, { name: "Bern", lon: 7.45, lat: 46.95 });
  assert.equal(s.places.length, 1);
  s = savePlace(s, { name: "No coords" });
  assert.equal(s.places.length, 1);
  s = savePlace(s, { name: "Bad", lon: 400, lat: 0 });
  assert.equal(s.places.length, 1);
  s = removePlace(s, s.places[0].id);
  assert.equal(s.places.length, 0);
});

test("routes keep endpoints only and drop a broken record", () => {
  const s = saveRoute({ version: 1, places: [], routes: [{ from: {} }], recent: [] }, {
    from: { name: "A", lon: 1, lat: 2 },
    to: { name: "B", lon: 3, lat: 4 },
    profile: "bicycle",
    objective: "shortest",
  });
  assert.equal(s.routes.length, 1);
  assert.equal(s.routes[0].profile, "bicycle");
  assert.equal(s.routes[0].geometry, undefined);
  const cleared = clearKind(s, "routes");
  assert.equal(cleared.routes.length, 0);
});

test("share links keep a route and reject secrets and bad numbers", () => {
  const q = shareQuery({
    center: { lon: 8.5, lat: 47.3 },
    zoom: 9,
    from: { name: "A", lon: 8, lat: 47 },
    to: { name: "B", lon: 9, lat: 48 },
    profile: "car",
    objective: "fastest",
    apiKey: "mrk_secret",
  });
  assert.equal(q.has("apiKey"), false);
  assert.equal(q.get("profile"), "car");
  const back = parseShare(q);
  assert.equal(back.from.name, "A");
  assert.equal(back.to.lat, 48);
  assert.equal(parseShare(new URLSearchParams("lon=999&lat=0")).center, null);
});

test("a drag past the threshold is not a click", () => {
  assert.equal(dragIsClick(2, 2), true);
  assert.equal(dragIsClick(20, 0), false);
});

test("only the latest request token is current", () => {
  assert.equal(isCurrent(1, 2), false);
  assert.equal(isCurrent(2, 2), true);
});
