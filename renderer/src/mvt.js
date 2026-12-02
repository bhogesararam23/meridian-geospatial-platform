// Mapbox Vector Tile decoder — independent implementation of the
// vector_tile.proto wire format + geometry command stream.
// Output: per-layer feature lists with geometry in TILE EXTENT units
// (origin top-left, y down — MVT wire convention).

import { PBFReader } from "./pb.js";

const GeomType = { 0: "UNKNOWN", 1: "POINT", 2: "LINESTRING", 3: "POLYGON" };
const CMD = { 1: "MoveTo", 2: "LineTo", 7: "ClosePath" };

function readValue(r) {
  let out;
  const dv = new DataView(r.buf.buffer, r.buf.byteOffset, r.buf.byteLength);
  r.fields((f, w, rr) => {
    if (f === 1 && w === 2) out = new TextDecoder().decode(rr.bytes());
    else if (f === 2 && w === 5) {           // float_value: fixed32
      out = dv.getFloat32(rr.pos, true); rr.pos += 4;
    } else if (f === 3 && w === 1) {         // double_value: fixed64
      out = dv.getFloat64(rr.pos, true); rr.pos += 8;
    } else if ((f === 4 || f === 5 || f === 6) && w === 0)
      out = Number(rr.varint());
    else if (f === 7 && w === 0) out = rr.varint() !== 0;
    else rr.skip(w);
  });
  return out === undefined ? null : out;
}

function sint64(v) { return (v >> 1) ^ -(v & 1); }  // zigzag for sint64

function decodeLayer(buf) {
  const layer = { name: "", version: 1, extent: 4096, features: [] };
  const keys = [], values = [];
  const pending = [];
  new PBFReader(buf).fields((f, w, r) => {
    if (f === 15 && w === 0) layer.version = r.varint();
    else if (f === 2 && w === 2) pending.push(r.bytes());
    else if (f === 3 && w === 2) keys.push(new TextDecoder().decode(r.bytes()));
    else if (f === 4 && w === 2) values.push(readValue(new PBFReader(r.bytes())));
    else if (f === 5 && w === 0) layer.extent = r.varint();
    else if (f === 1 && w === 2) layer.name = new TextDecoder().decode(r.bytes());
    else r.skip(w);
  });
  for (const fb of pending) layer.features.push(decodeFeature(fb, keys, values));
  return layer;
}

function decodeFeature(buf, keys, values) {
  const feat = { type: "UNKNOWN", geometry: [], properties: {}, id: null };
  const tags = [];
  const geomChunks = [];   // Uint8Array chunks holding packed varints
  new PBFReader(buf).fields((f, w, r) => {
    if (f === 1 && w === 0) feat.id = Number(r.varint());
    else if (f === 2 && w === 2) tags.push(...readVarints(r.bytes()));
    else if (f === 3 && w === 0) feat.type = GeomType[r.varint()] || "UNKNOWN";
    else if (f === 4) {                       // geometry: packed or unpacked
      if (w === 2) geomChunks.push(r.bytes());
      else if (w === 0) {                    // unpacked repeated varint
        const one = new Uint8Array(10);      // re-encode single varint
        geomChunks.push(encodeVarint(r.varint(), one));
      } else r.skip(w);
    } else r.skip(w);
  });
  for (let i = 0; i + 1 < tags.length; i += 2) {
    const k = keys[tags[i]], v = values[tags[i + 1]];
    if (k !== undefined) feat.properties[k] = v;
  }
  feat.geometry = decodeGeometry(geomChunks, feat.type);
  return feat;
}

function readVarints(buf) {
  const out = [];
  const r = new PBFReader(buf);
  while (!r.done) out.push(r.varint());
  return out;
}

function encodeVarint(v, out) {
  // append varint bytes; returns subarray of written bytes
  let n = 0, x = v >>> 0;
  while (x >= 0x80) { out[n++] = (x & 0x7f) | 0x80; x >>>= 7; }
  out[n++] = x;
  return out.subarray(0, n);
}

// geometry: packed command integers. Each command: (id & 7) | (count << 3)
// params follow as zigzag varints (coordinate DELTAS).
function decodeGeometry(chunks, type) {
  // expand packed varint stream into a flat integer list
  const cmds = [];
  for (const c of chunks) {
    const r = new PBFReader(c);
    while (!r.done) cmds.push(r.varint());
  }
  // first pass: expand to absolute command list
  const ops = [];
  let i = 0, x = 0, y = 0;
  while (i < cmds.length) {
    const cmd = cmds[i++];
    const id = cmd & 0x7, count = cmd >>> 3;
    if (id === 7) { ops.push([7]); continue; }
    for (let n = 0; n < count; n++) {
      const dx = zigzag(cmds[i++]), dy = zigzag(cmds[i++]);
      x += dx; y += dy;
      ops.push([id, x, y]);
    }
  }
  // group into parts/rings
  if (type === "POINT") {
    const pts = ops.filter(o => o[0] === 1).map(o => [o[1], o[2]]);
    return pts.length === 1 ? pts[0] : pts;   // [x,y] or [[x,y]...]
  }
  if (type === "LINESTRING") {
    const lines = [];
    let cur = null;
    for (const [id, px, py] of ops) {
      if (id === 1) { cur = [[px, py]]; lines.push(cur); }
      else if (id === 2 && cur) cur.push([px, py]);
    }
    return lines.length === 1 ? lines[0] : lines;
  }
  if (type === "POLYGON") {
    // rings: each MoveTo..(LineTo*)..ClosePath = one ring
    const rings = [];
    let cur = null;
    for (const [id, px, py] of ops) {
      if (id === 1) { cur = [[px, py]]; rings.push(cur); }
      else if (id === 2 && cur) cur.push([px, py]);
      else if (id === 7 && cur) { /* ring closed */ }
    }
    // group rings into polygons by winding: exterior rings have
    // opposite sign to holes (MVT spec mandates winding order).
    const polys = [];
    let poly = null;
    for (const ring of rings) {
      const a = signedArea(ring);
      const isExterior = a < 0;   // verified against encoder output
      if (isExterior || !poly) {
        poly = [ring];
        polys.push(poly);
      } else {
        poly.push(ring);
      }
    }
    return polys;
  }
  return ops;
}

function zigzag(n) { return (n >> 1) ^ -(n & 1); }

// signed area in tile coords (y down). Sign convention verified against
// mapbox_vector_tile encoder output (exterior rings are CW on screen).
export function signedArea(ring) {
  let a = 0;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    a += (ring[j][0] + ring[i][0]) * (ring[j][1] - ring[i][1]);
  }
  return a / 2;
}

export function decodeTile(buf) {
  const tile = { layers: [] };
  new PBFReader(buf).fields((f, w, r) => {
    if (f === 3) tile.layers.push(decodeLayer(r.bytes()));  // Layer.layers
    else r.skip(w);
  });
  return tile;
}

// ---- helpers for inspection / hit-testing ----

export function featureCount(tile) {
  return tile.layers.reduce((n, l) => n + l.features.length, 0);
}

export function layerNames(tile) {
  return tile.layers.map(l => l.name);
}
