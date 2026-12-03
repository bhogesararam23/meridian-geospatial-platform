// Runnable example — requires the gateway on :8800 and a mrk_ key.
//   MERIDIAN_API_KEY=mrk_d_... node examples/search-route.mjs
import { MeridianClient } from "../dist/index.js";

const mc = new MeridianClient({
  baseUrl: process.env.MERIDIAN_BASE_URL ?? "http://127.0.0.1:8800",
  apiKey: process.env.MERIDIAN_API_KEY ?? "",
});

console.log("capabilities:", (await mc.systemCapabilities()).version);
const s = await mc.search("bern", { limit: 3 });
console.log("search:", s.results.map(r => r.name));
const tiles = await mc.tilesets();
console.log("tilesets:", tiles.tilesets.map(t => t.tileset_key));
const raster = await mc.rasterTilesets();
console.log("raster:", raster.tilesets.map(t => t.tileset_key));
