// Meridian Style Specification — v1 subset + v2 raster/terrain.
// v2 additions (version: 2, v1 styles remain valid):
//   sources: { type:"raster", tiles:[urlTemplate], minzoom?, maxzoom? }
//            { type:"dem",     tiles:[urlTemplate], minzoom?, maxzoom? }
//     raster = image tiles (PNG/WebP) drawn as-is;
//     dem    = terrarium-encoded PNG elevation tiles for hillshade.
//   layers:  type "raster"    (source: raster; paint: raster-opacity,
//            raster-brightness 0..2, raster-contrast 0..2,
//            raster-saturation 0..2)
//            type "hillshade" (source: dem; paint:
//            hillshade-azimuth, hillshade-altitude, hillshade-exaggeration,
//            hillshade-cell-deg, hillshade-shadow-color,
//            hillshade-highlight-color, hillshade-accent-color,
//            hillshade-opacity)
//
// Schema (validated by validateStyle):
// {
//   "version": 1|2,
//   "name": string,
//   "background": "#rrggbb",
//   "glyphs": "meridian-builtin",         // our embedded 5x7 font
//   "sources": { name: Source },
//   "layers":  [ Layer, ... ]             // bottom -> top order
// }
// Source = { type:"pmtiles", url, minzoom?, maxzoom?, bounds?, attribution? }
//         | { type:"mvt", tiles:[urlTemplate], minzoom?, maxzoom? }
//         | { type:"raster"|"dem", tiles:[urlTemplate], minzoom?, maxzoom? }
// Layer = {
//   id, type: "fill"|"line"|"circle"|"symbol"|"raster"|"hillshade",
//   source, "source-layer"?, filter?, minzoom?, maxzoom?,
//   paint?: {...}, layout?: {...symbol only...}
//   symbol layout: text-field, text-size, text-allow-overlap,
//     text-priority (number or expression; HIGHER wins a label collision)
// }
// Expressions supported: literals, ["get",prop], ["zoom"],
// ["==",a,b], ["!=",a,b], ["<",a,b], [">",a,b], ["<=",a,b], [">=",a,b],
// ["has",prop], ["!",e], ["all",...], ["any",...],
// ["interpolate","linear",input,stop,stop,...],
// ["step",input,default,...stops]

const LAYER_TYPES = new Set(["fill", "line", "circle", "symbol",
                            "raster", "hillshade"]);
const SOURCE_TYPES = new Set(["pmtiles", "mvt", "raster", "dem"]);
const FILTER_OPS = new Set(["==", "!=", "<", ">", "<=", ">=", "in", "has",
                            "!", "all", "any"]);
const EXPR_OPS = new Set([...FILTER_OPS, "get", "zoom", "interpolate",
                          "step", "literal", "case", "concat", "format"]);

export class StyleError extends Error {}

export function validateStyle(style) {
  const errs = [];
  const bad = (m) => errs.push(m);
  if (!style || typeof style !== "object") bad("style must be an object");
  if (style.version !== 1 && style.version !== 2)
    bad(`unsupported style version ${style.version}`);
  if (!style.sources || typeof style.sources !== "object")
    bad("sources must be an object");
  if (!Array.isArray(style.layers)) bad("layers must be an array");
  for (const [name, src] of Object.entries(style.sources || {})) {
    if (!SOURCE_TYPES.has(src.type)) bad(`source ${name}: bad type`);
    if (src.type === "pmtiles" && !src.url) bad(`source ${name}: needs url`);
    if ((src.type === "mvt" || src.type === "raster" || src.type === "dem")
        && !Array.isArray(src.tiles))
      bad(`source ${name}: needs tiles[]`);
  }
  const ids = new Set();
  for (const l of style.layers || []) {
    if (!l.id || ids.has(l.id)) bad(`layer id missing/duplicate: ${l.id}`);
    ids.add(l.id);
    if (!LAYER_TYPES.has(l.type)) bad(`layer ${l.id}: bad type ${l.type}`);
    if (!style.sources?.[l.source]) bad(`layer ${l.id}: unknown source`);
    else {
      const st = style.sources[l.source].type;
      const ok = (l.type === "raster" && st === "raster") ||
                 (l.type === "hillshade" && st === "dem") ||
                 (["fill", "line", "circle", "symbol"].includes(l.type) &&
                  (st === "pmtiles" || st === "mvt"));
      if (!ok) bad(`layer ${l.id}: type ${l.type} incompatible with ` +
                   `source type ${st}`);
    }
    if (l.type === "symbol" && !l.layout?.["text-field"])
      bad(`symbol layer ${l.id}: needs layout.text-field`);
    if ((l.type === "raster" || l.type === "hillshade") &&
        !l.source) bad(`layer ${l.id}: needs source`);
    if (l.type === "raster" && l["source-layer"] !== undefined)
      bad(`raster layer ${l.id}: source-layer not applicable`);
    if (l.type === "hillshade" && l["source-layer"] !== undefined)
      bad(`hillshade layer ${l.id}: source-layer not applicable`);
    if (l.filter !== undefined) checkExpr(l.filter, `layer ${l.id} filter`, bad);
    for (const [k, v] of Object.entries(l.paint || {}))
      checkExpr(v, `layer ${l.id} paint.${k}`, bad);
    for (const [k, v] of Object.entries(l.layout || {}))
      if (typeof v !== "string" && typeof v !== "number" &&
          !Array.isArray(v))
        checkExpr(v, `layer ${l.id} layout.${k}`, bad);
  }
  if (errs.length) throw new StyleError(errs.join("; "));
  return style;
}

function checkExpr(e, where, bad) {
  if (e === null || typeof e !== "object") return;   // literal
  if (!Array.isArray(e)) { bad(`${where}: bad expression`); return; }
  const op = e[0];
  if (typeof op !== "string" || !EXPR_OPS.has(op)) {
    bad(`${where}: unsupported op ${op}`); return;
  }
  if (op === "get" && (typeof e[1] !== "string"))
    bad(`${where}: get needs property name`);
  if (op === "interpolate" || op === "step") {
    const stops = op === "interpolate" ? e.slice(3) : e.slice(2);
    if (stops.length % 2 !== 0) bad(`${where}: odd stop count`);
  }
  for (const sub of e.slice(1)) if (Array.isArray(sub)) checkExpr(sub, where, bad);
}

// ---- expression evaluation ----

export function evalExpr(e, ctx) {
  // ctx: {properties, zoom}
  if (!Array.isArray(e)) return e;
  const op = e[0];
  switch (op) {
    case "get": return ctx.properties?.[e[1]];
    case "zoom": return ctx.zoom;
    case "literal": return e[1];
    case "==": return evalExpr(e[1], ctx) === evalExpr(e[2], ctx);
    case "!=": return evalExpr(e[1], ctx) !== evalExpr(e[2], ctx);
    case "<": return evalExpr(e[1], ctx) < evalExpr(e[2], ctx);
    case ">": return evalExpr(e[1], ctx) > evalExpr(e[2], ctx);
    case "<=": return evalExpr(e[1], ctx) <= evalExpr(e[2], ctx);
    case ">=": return evalExpr(e[1], ctx) >= evalExpr(e[2], ctx);
    case "has": return e[1] in (ctx.properties || {});
    case "!": return !evalExpr(e[1], ctx);
    case "all": return e.slice(1).every(x => evalExpr(x, ctx));
    case "any": return e.slice(1).some(x => evalExpr(x, ctx));
    case "case": {
      for (let i = 1; i + 1 < e.length; i += 2)
        if (evalExpr(e[i], ctx)) return evalExpr(e[i + 1], ctx);
      return e.length % 2 === 0 ? evalExpr(e[e.length - 1], ctx) : null;
    }
    case "interpolate": {
      // ["interpolate","linear",input,z0,v0,z1,v1,...]
      const input = evalExpr(e[2], ctx);
      const stops = e.slice(3);
      if (typeof input !== "number") return stops[1];
      for (let i = 0; i + 3 < stops.length; i += 2) {
        const z0 = stops[i], v0 = stops[i + 1];
        const z1 = stops[i + 2], v1 = stops[i + 3];
        if (input <= z1) {
          if (input <= z0 || z1 === z0) return v0;
          const t = (input - z0) / (z1 - z0);
          return typeof v0 === "number" && typeof v1 === "number"
            ? v0 + t * (v1 - v0) : (t < 0.5 ? v0 : v1);
        }
      }
      return stops[stops.length - 1];
    }
    case "concat": return e.slice(1).map(x => evalExpr(x, ctx)).join("");
    case "format": {
      // ["format", template, argExpr...] — {name} style placeholders
      let s = String(evalExpr(e[1], ctx) ?? "");
      for (let i = 2; i < e.length; i++)
        s = s.replace("{" + (i - 2) + "}", String(evalExpr(e[i], ctx) ?? ""));
      return s;
    }
    case "step": {
      const input = evalExpr(e[1], ctx);
      let out = e[2];
      for (let i = 3; i + 1 < e.length; i += 2) {
        if (typeof input === "number" && input >= e[i]) out = e[i + 1];
      }
      return out;
    }
    default: return e;
  }
}

// paint/layout value resolution: expressions evaluated at feature ctx
export function resolvePaint(layer, properties, zoom) {
  const out = {};
  for (const [k, v] of Object.entries(layer.paint || {}))
    out[k] = evalExpr(v, { properties, zoom });
  return out;
}

export function resolveLayout(layer, properties, zoom) {
  const out = {};
  for (const [k, v] of Object.entries(layer.layout || {}))
    out[k] = evalExpr(v, { properties, zoom });
  return out;
}

export function evalFilter(filter, properties, zoom) {
  if (filter === undefined) return true;
  return !!evalExpr(filter, { properties, zoom });
}
