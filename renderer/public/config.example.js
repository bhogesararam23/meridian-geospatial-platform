// Copy to public/config.js (gitignored) and fill in for local dev.
// window.MERIDIAN_CONFIG is read by src/main.js before any API call.
window.MERIDIAN_CONFIG = {
  apiUrl: "http://127.0.0.1:8800",   // gateway origin ("" = same origin)
  apiKey: "",                        // restricted browser key (map/search scopes)
  // style: "meridian-dark",
  // tileset: "rel-m5-pilot-01-webmerc",
  // raster: "all",
};
