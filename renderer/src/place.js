/** Readable place, suggestion, and coverage text.

Nothing here invents a field. Missing values are omitted.
*/

export function formatPlace(hit) {
  const props = hit?.props || {};
  const name = firstText(props.name, props["attr:name"]) || "Unnamed feature";
  const facts = [];
  pushFact(facts, "Kind", hit?.layer);
  const pop = asCount(props.population);
  if (pop != null) pushFact(facts, "Population", pop.toLocaleString("en-US"));
  pushFact(facts, "Identifier", props.public_id);
  return { name, facts, raw: props };
}

export function formatSearchHit(hit) {
  const facts = [];
  pushFact(facts, "Kind", kindText(hit));
  pushFact(facts, "Matched name", matchedName(hit));
  pushFact(facts, "Region", firstText(hit?.admin1, hit?.hierarchy?.admin1_name));
  pushFact(facts, "Municipality", firstText(hit?.admin2,
                                            hit?.hierarchy?.admin2_name));
  pushFact(facts, "Country", hit?.country_code);
  const pop = asCount(hit?.population);
  if (pop != null) pushFact(facts, "Population", pop.toLocaleString("en-US"));
  if (hit?.coordinate && Number.isFinite(hit.coordinate.lat) &&
      Number.isFinite(hit.coordinate.lon)) {
    pushFact(facts, "Coordinates",
      `${hit.coordinate.lat.toFixed(4)}, ${hit.coordinate.lon.toFixed(4)}`);
  }
  if (hit?.confidence) pushFact(facts, "Match", hit.confidence);
  return {
    name: firstText(hit?.display_name, hit?.name) || "Unnamed place",
    facts,
    raw: hit || {},
  };
}

export function suggestionText(s) {
  const title = firstText(s?.display_name, s?.name) || "";
  const kind = kindText(s);
  const region = firstText(s?.admin1, s?.hierarchy?.admin1_name, s?.admin2,
                           s?.hierarchy?.admin2_name);
  const detail = [kind, region, s?.country_code]
    .filter(v => typeof v === "string" && v.trim()).join(" · ");
  const matched = matchedName(s);
  return matched ? { title, detail, matched } : { title, detail };
}

/** The name that matched the query, when it differs from the shown name.
 *  Geocode hits carry `matched_name`; suggestions carry the matched name in
 *  `name` beside `display_name`. */
export function matchedName(hit) {
  const shown = firstText(hit?.display_name, hit?.name);
  const matched = firstText(hit?.matched_name?.name,
                            hit?.display_name ? hit?.name : "");
  const key = v => v.normalize("NFC").toLowerCase();
  return matched && key(matched) !== key(shown) ? matched : "";
}

/** Where the map opens: the service's `center`, else the extent centre. */
export function openingView(tj) {
  const maxzoom = Number.isFinite(tj?.maxzoom) ? tj.maxzoom : 14;
  const c = tj?.center;
  if (Array.isArray(c) && c.length >= 2 && c.every(Number.isFinite)) {
    return { lon: c[0], lat: c[1], zoom: Math.min(c[2] ?? 4, maxzoom) };
  }
  const b = tj?.bounds || [-180, -85, 180, 85];
  return { lon: (b[0] + b[2]) / 2, lat: (b[1] + b[3]) / 2,
           zoom: Math.min(4, maxzoom) };
}

// "place" is the class of every gazetteer entry; the feature type tells a
// city from the province that shares its name.
function kindText(hit) {
  const cls = humanType(hit?.entity_class);
  const type = humanType(hit?.feature_type);
  return cls === "place" ? firstText(type, cls) : firstText(cls, type);
}

/** `extents` maps a tileset key to TileJSON `data_extent`, when known. */
export function describeCoverage(cov, extents = {}) {
  if (!cov || typeof cov !== "object") {
    return {
      headline: "Coverage could not be loaded.",
      lines: ["The coverage service did not return a summary."],
    };
  }
  const lines = [];
  const tiles = Array.isArray(cov.vector_tiles) ? cov.vector_tiles : [];
  if (!tiles.length) {
    lines.push("No map tiles are published. The map cannot draw places until a tileset is active.");
  } else {
    for (const t of tiles) {
      lines.push(tileLine(t, extents[t.tileset_key]));
    }
  }
  if (!cov.routing) {
    lines.push("No road network is published, so directions are unavailable.");
  } else {
    const n = cov.routing.node_count;
    const e = cov.routing.edge_count;
    lines.push(
      `Roads are published for one graph` +
      (Number.isFinite(n) ? ` (${n.toLocaleString("en-US")} junctions` : "") +
      (Number.isFinite(e) ? `, ${e.toLocaleString("en-US")} segments` : "") +
      (Number.isFinite(n) ? ")" : "") +
      ". This is not worldwide routing coverage. Times are estimates from road class, not live traffic.");
  }
  if (!cov.search) {
    lines.push("Search is not active.");
  } else {
    const docs = cov.search.documents;
    lines.push("Search is active" +
      (Number.isFinite(docs) ? ` for ${docs.toLocaleString("en-US")} indexed places` : "") +
      (cov.search.scope ? ` (${cov.search.scope})` : "") + ".");
  }
  const rasters = Array.isArray(cov.raster_tiles) ? cov.raster_tiles : [];
  if (!rasters.length) {
    lines.push("No imagery or terrain layer is published.");
  } else {
    lines.push(`${rasters.length} imagery or terrain layer${rasters.length === 1 ? " is" : "s are"} published.`);
  }
  const dims = cov.dimensions && typeof cov.dimensions === "object" ? cov.dimensions : null;
  if (dims) {
    const admin = dims.administrative?.state;
    if (admin === "unavailable") {
      lines.push("Administrative boundaries are unavailable in this stack.");
    } else if (admin === "exists") {
      lines.push("Administrative source records exist but are not published.");
    } else if (admin === "published") {
      lines.push("Administrative boundaries are published but not confirmed as API-served.");
    } else if (admin) {
      lines.push(`Administrative coverage: ${admin}.`);
    }
    const searchDim = dims.search?.state;
    if (searchDim === "unavailable") {
      lines.push("Search coverage is unavailable.");
    } else if (searchDim === "exists") {
      lines.push("Search source records exist but are not published to an active generation.");
    } else if (searchDim && searchDim !== "api_available") {
      lines.push(`Search coverage: ${searchDim}.`);
    }
    const addr = dims.streets_and_addresses?.state;
    if (addr === "unavailable") {
      lines.push("Street-address points are unavailable in this stack.");
    } else if (addr) {
      lines.push(`Street-address coverage: ${addr}.`);
    }
    const buildings = dims.buildings;
    if (buildings && typeof buildings === "object") {
      const bState = buildings.state;
      const bCount = buildings.entity_count;
      if (bState === "unavailable") {
        lines.push("Building footprints are unavailable in this stack.");
      } else if (bState === "published") {
        lines.push(
          "Building footprints are published" +
          (Number.isFinite(bCount) ? ` (${bCount.toLocaleString("en-US")})` : "") +
          " but unnamed, so they are not searchable.");
      } else if (bState === "exists") {
        lines.push("Building source records exist but are not published.");
      } else if (bState) {
        lines.push(`Building coverage: ${bState}.`);
      }
    }
    const provenanceLine = describeProvenance(dims.provenance);
    if (provenanceLine) lines.push(provenanceLine);
  }
  const freshness = cov.freshness && typeof cov.freshness === "object" ? cov.freshness : null;
  const cadence = freshness?.cadence;
  if (cadence && typeof cadence.status === "string" && cadence.status) {
    lines.push(`Dataset cadence status: ${cadence.status} (not a live probe).`);
  }
  const snapshots = freshness?.snapshots;
  if (snapshots && typeof snapshots.status === "string" && snapshots.status) {
    lines.push(
      `Snapshot freshness status: ${snapshots.status}` +
      " (missing probes are unknown, not current).");
  }
  const gaps = Array.isArray(cov.known_gaps) ? cov.known_gaps : [];
  for (const gap of gaps.slice(0, 3)) {
    if (typeof gap === "string" && gap.trim()) {
      lines.push(`Limitation: ${gap.trim()}`);
    }
  }
  return {
    headline: tiles.length
      ? "What is published. This is not complete world coverage."
      : "No published map tiles yet.",
    lines,
  };
}

export function rememberSearch(list, query, max = 8) {
  const q = String(query || "").trim();
  const cur = Array.isArray(list) ? list.filter(x => typeof x === "string") : [];
  if (!q) return cur.slice(0, max);
  return [q, ...cur.filter(x => x.toLowerCase() !== q.toLowerCase())].slice(0, max);
}

export function cellBounds(z, x, y) {
  const n = 2 ** z;
  const west = (x / n) * 360 - 180;
  const east = ((x + 1) / n) * 360 - 180;
  const lat = (ty) => {
    const merc = Math.PI * (1 - (2 * ty) / n);
    return (Math.atan(Math.sinh(merc)) * 180) / Math.PI;
  };
  return { west, south: lat(y + 1), east, north: lat(y) };
}

export function summarizeCells(payload, limit = 200) {
  const cells = Array.isArray(payload?.cells) ? payload.cells : [];
  const zoom = payload?.zoom;
  const shown = cells.slice(0, limit);
  return {
    zoom,
    total: cells.length,
    shown: shown.length,
    truncated: cells.length > shown.length,
    summary: payload?.summary || null,
    rings: Number.isInteger(zoom) ? shown.map(c => ({
      ring: ringFromCell(zoom, c.x, c.y),
      served: (c.served || 0) > 0,
      staged: c.staged || 0,
      country: c.country || "",
    })) : [],
  };
}

function ringFromCell(z, x, y) {
  const b = cellBounds(z, x, y);
  return [
    [b.west, b.south], [b.east, b.south], [b.east, b.north],
    [b.west, b.north], [b.west, b.south],
  ];
}
function describeProvenance(prov) {
  if (!prov || typeof prov !== "object") return "";
  const published = asCount(prov.published_datasets);
  const verified = asCount(prov.independently_verified_datasets);
  let state = typeof prov.state === "string" ? prov.state.trim() : "";
  // Coverage "verified" is an independent-review claim. A zero or short
  // independently_verified_datasets count cannot support that label.
  if (state === "verified" && verified != null &&
      (verified === 0 || (published != null && verified < published))) {
    state = "incomplete";
  }
  if (!state && published == null && verified == null) return "";
  if (published != null && verified != null) {
    const status = state || "unknown";
    return `Dataset provenance status: ${status}. ` +
      `${verified.toLocaleString("en-US")} of ` +
      `${published.toLocaleString("en-US")} published datasets independently verified.`;
  }
  if (state) return `Dataset provenance status: ${state}.`;
  return "";
}

function extentText(west, south, east, north) {
  if (![west, south, east, north].every(n => Number.isFinite(n))) return "";
  return `${south.toFixed(1)}° to ${north.toFixed(1)}° latitude, ` +
    `${west.toFixed(1)}° to ${east.toFixed(1)}° longitude`;
}

function tileLine(t, main) {
  const zoom = (t.min_zoom != null && t.max_zoom != null)
    ? `zoom ${t.min_zoom}–${t.max_zoom}` : "zoom range not recorded";
  const count = Number.isFinite(t.tile_count)
    ? `${t.tile_count.toLocaleString("en-US")} tiles` : "tile count not recorded";
  const b = t.bounds;
  const head = `Map “${t.tileset_key || "tileset"}”: ${zoom}, ${count}`;
  const full = b ? extentText(b.west, b.south, b.east, b.north) : "";
  const most = Array.isArray(main) ? extentText(...main) : "";
  // a few misplaced source records can stretch the full extent across an
  // ocean, so say where the data is before saying how far it reaches
  if (most && most !== full) {
    return `${head}. Most of its data lies within about ${most}.` +
      (full ? ` Its outermost tiles reach ${full}.` : "");
  }
  return `${head}, ${full ? `about ${full}`
    : "geographic extent was not recorded for this tileset"}.`;
}

function humanType(t) {
  if (typeof t !== "string" || !t.trim()) return "";
  return t.replace(/_/g, " ");
}

function firstText(...vals) {
  for (const v of vals) {
    if (typeof v === "string" && v.trim()) return v.trim();
  }
  return "";
}

function pushFact(facts, label, value) {
  if (value == null) return;
  const text = String(value).trim();
  if (!text) return;
  facts.push({ label, value: text });
}

function asCount(v) {
  if (typeof v === "boolean" || v == null || v === "") return null;
  const n = typeof v === "number" ? v : Number(String(v).trim());
  if (!Number.isFinite(n) || n < 0) return null;
  return Math.round(n);
}
