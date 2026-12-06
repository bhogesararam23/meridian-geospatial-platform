/** Browser session state: saved places, routes, and share links.

localStorage is untrusted. A bad record is dropped. The app still starts.
Coordinates in a share link are checked. API keys are never written into a URL.
*/

export const STORAGE_KEY = "meridian.session";
export const STORAGE_VERSION = 1;
export const MAX_ITEMS = 24;

export function emptyStore() {
  return { version: STORAGE_VERSION, places: [], routes: [], recent: [] };
}

export function loadStore(raw) {
  if (raw == null || raw === "") return emptyStore();
  let data;
  try {
    data = typeof raw === "string" ? JSON.parse(raw) : raw;
  } catch {
    return emptyStore();
  }
  if (!data || typeof data !== "object" || data.version !== STORAGE_VERSION) {
    return emptyStore();
  }
  return {
    version: STORAGE_VERSION,
    places: asList(data.places).map(cleanPlace).filter(Boolean).slice(0, MAX_ITEMS),
    routes: asList(data.routes).map(cleanRoute).filter(Boolean).slice(0, MAX_ITEMS),
    recent: asList(data.recent).filter(s => typeof s === "string" && s.trim())
      .map(s => s.trim()).slice(0, 8),
  };
}

export function savePlace(store, place) {
  const next = loadStore(store);
  const clean = cleanPlace(place);
  if (!clean) return next;
  const key = placeKey(clean);
  next.places = [clean, ...next.places.filter(p => placeKey(p) !== key)]
    .slice(0, MAX_ITEMS);
  return next;
}

export function removePlace(store, id) {
  const next = loadStore(store);
  next.places = next.places.filter(p => p.id !== id);
  return next;
}

export function saveRoute(store, route) {
  const next = loadStore(store);
  const clean = cleanRoute(route);
  if (!clean) return next;
  const key = routeKey(clean);
  next.routes = [clean, ...next.routes.filter(r => routeKey(r) !== key)]
    .slice(0, MAX_ITEMS);
  return next;
}

export function removeRoute(store, id) {
  const next = loadStore(store);
  next.routes = next.routes.filter(r => r.id !== id);
  return next;
}

export function clearKind(store, kind) {
  const next = loadStore(store);
  if (kind === "places" || kind === "routes" || kind === "recent") next[kind] = [];
  return next;
}

export function parseShare(params) {
  const get = k => (params.get ? params.get(k) : params[k]);
  const out = { center: null, zoom: null, from: null, to: null,
    profile: null, objective: null };
  const lon = num(get("lon")), lat = num(get("lat"));
  if (lon != null && lat != null && inRange(lon, -180, 180) && inRange(lat, -90, 90)) {
    out.center = { lon, lat };
  }
  const z = num(get("z"));
  if (z != null && inRange(z, 0, 18)) out.zoom = z;
  out.from = endpoint(get("fromName"), num(get("fromLon")), num(get("fromLat")));
  out.to = endpoint(get("toName"), num(get("toLon")), num(get("toLat")));
  const profile = get("profile");
  if (profile === "car" || profile === "bicycle" || profile === "pedestrian") {
    out.profile = profile;
  }
  const objective = get("objective");
  if (objective === "fastest" || objective === "shortest") out.objective = objective;
  return out;
}

export function shareQuery(view) {
  const q = new URLSearchParams();
  const c = view.center;
  if (c && inRange(c.lon, -180, 180) && inRange(c.lat, -90, 90)) {
    q.set("lon", c.lon.toFixed(5));
    q.set("lat", c.lat.toFixed(5));
  }
  if (view.zoom != null && inRange(view.zoom, 0, 18)) {
    q.set("z", Number(view.zoom).toFixed(2));
  }
  putEndpoint(q, "from", view.from);
  putEndpoint(q, "to", view.to);
  if (view.profile === "car" || view.profile === "bicycle" || view.profile === "pedestrian") {
    q.set("profile", view.profile);
  }
  if (view.objective === "fastest" || view.objective === "shortest") {
    q.set("objective", view.objective);
  }
  return q;
}

export function dragIsClick(dx, dy, threshold = 6) {
  return Math.hypot(dx, dy) < threshold;
}

export function isCurrent(token, latest) {
  return token === latest;
}

function asList(v) {
  return Array.isArray(v) ? v : [];
}

function num(v) {
  if (v == null || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function inRange(n, lo, hi) {
  return n >= lo && n <= hi;
}

function endpoint(name, lon, lat) {
  if (lon == null || lat == null || !inRange(lon, -180, 180) || !inRange(lat, -90, 90)) {
    return null;
  }
  return { name: (typeof name === "string" && name.trim()) ? name.trim() : "Pinned place", lon, lat };
}

function putEndpoint(q, prefix, point) {
  if (!point) return;
  if (!inRange(point.lon, -180, 180) || !inRange(point.lat, -90, 90)) return;
  q.set(prefix + "Lon", point.lon.toFixed(5));
  q.set(prefix + "Lat", point.lat.toFixed(5));
  if (point.name) q.set(prefix + "Name", String(point.name).slice(0, 80));
}

function cleanPlace(p) {
  if (!p || typeof p !== "object") return null;
  const lon = num(p.lon), lat = num(p.lat);
  if (lon == null || lat == null || !inRange(lon, -180, 180) || !inRange(lat, -90, 90)) {
    return null;
  }
  const name = typeof p.name === "string" && p.name.trim() ? p.name.trim() : "Saved place";
  return {
    id: typeof p.id === "string" && p.id ? p.id : placeKey({ name, lon, lat }),
    name: name.slice(0, 120),
    lon, lat,
    note: p.note === "click" ? "click" : "place",
  };
}

function cleanRoute(r) {
  if (!r || typeof r !== "object") return null;
  const from = endpoint(r.from?.name, num(r.from?.lon), num(r.from?.lat));
  const to = endpoint(r.to?.name, num(r.to?.lon), num(r.to?.lat));
  if (!from || !to) return null;
  const profile = r.profile === "bicycle" || r.profile === "pedestrian" ? r.profile : "car";
  const objective = r.objective === "shortest" ? "shortest" : "fastest";
  const label = typeof r.label === "string" && r.label.trim()
    ? r.label.trim().slice(0, 80)
    : `${from.name} to ${to.name}`;
  return {
    id: typeof r.id === "string" && r.id ? r.id : routeKey({ from, to, profile, objective }),
    label, from, to, profile, objective,
  };
}

function placeKey(p) {
  return `${p.name.toLowerCase()}@${p.lon.toFixed(4)},${p.lat.toFixed(4)}`;
}

function routeKey(r) {
  return `${r.from.lon.toFixed(4)},${r.from.lat.toFixed(4)}>${r.to.lon.toFixed(4)},${r.to.lat.toFixed(4)}:${r.profile}:${r.objective}`;
}
