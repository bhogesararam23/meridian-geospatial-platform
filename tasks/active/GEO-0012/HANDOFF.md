# GEO-0012 handoff

**Branch:** `main`.

The consumer map is `renderer/public/index.html`, driven by `renderer/src/main.js`. Place and coverage wording that must stay honest lives in `renderer/src/place.js`.

Element ids the existing Playwright script uses are still there: `#q`, `#searchresults`, `#diag`, `#layers`, `#map`.

Search suggestions call `/v1/autocomplete`. Enter still calls `/v1/geocode/forward` and fills `#searchresults` with `div` rows. Directions call `/v1/routing/route` with `alternatives: 2`. Coverage calls `/v1/data/coverage`.

Recent searches are in `localStorage` key `meridian.recent`.

**Next:** run the map against a gateway that has the pilot tiles and search index, then rebuild the pilot tileset on ADR-0016.
