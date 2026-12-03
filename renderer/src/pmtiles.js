// PMTiles v3 reader — independent port of the spec's read path.
// Archive access goes through a `getBytes(offset, length)` source so
// HTTP Range requests never pull the whole archive into memory.
//
// Sources:
//   httpSource(url)      — browser fetch + Range (also Node >=18 fetch)
//   fileSource(path)     — Node fs read (tests / CLI)
//   bufferSource(buf)    — in-memory (tests)

const MAGIC = "PMTiles";
const HEADER_LEN = 127;

export function zxyToTileId(z, x, y) {
  // ids must stay < 2^53/3 for exact inversion -> z <= 25
  if (z > 25) throw new RangeError("zoom > 25");
  let acc = ((2 ** (z * 2)) - 1) / 3;
  let a = z - 1;
  while (a >= 0) {
    const s = 1 << a;
    const rx = s & x, ry = s & y;
    acc += ((3 * rx) ^ ry) * 2 ** a;
    [x, y] = rotate(s, x, y, rx, ry);
    a--;
  }
  return acc;
}

export function tileIdToZxy(id) {
  // bit_length(3*id+1) needs 3*id+1 <= MAX_SAFE_INTEGER -> z <= 25.
  // Math.clz32 cannot be used — ids exceed 32 bits well below z20.
  if (!Number.isSafeInteger(id) || 3 * id + 1 > Number.MAX_SAFE_INTEGER) {
    throw new RangeError("tile id beyond safe integer range (z>25)");
  }
  const bits = (3 * id + 1).toString(2).length;
  const z = Math.floor((bits - 1) / 2);
  if (z > 25) throw new RangeError("tile zoom > 25 unsupported");
  const acc = ((2 ** (z * 2)) - 1) / 3;
  let pos = id - acc, x = 0, y = 0, s = 1;
  const n = 2 ** z;
  while (s < n) {
    const rx = Math.floor(pos / 2) & s;
    const ry = (pos ^ rx) & s;
    [x, y] = rotate(s, x, y, rx, ry);
    x += rx; y += ry;
    pos >>= 1; s <<= 1;
  }
  return [z, x, y];
}

function rotate(n, x, y, rx, ry) {
  if (ry === 0) {
    if (rx !== 0) { x = n - 1 - x; y = n - 1 - y; }
    [x, y] = [y, x];
  }
  return [x, y];
}

// varint reader over a Uint8Array
class Varints {
  constructor(buf) { this.b = buf; this.p = 0; }
  get done() { return this.p >= this.b.length; }
  next() {
    let r = 0, s = 0;
    for (;;) {
      if (this.p >= this.b.length) throw new Error("pmtiles: truncated varint");
      const v = this.b[this.p++];
      r += (v & 0x7f) * 2 ** s;
      if (!(v & 0x80)) return r;
      s += 7;
    }
  }
}

async function gunzip(buf) {
  // DecompressionStream exists in browsers and Node >= 17
  const ds = new DecompressionStream("gzip");
  const stream = new Blob([buf]).stream().pipeThrough(ds);
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export async function deserializeDirectory(buf) {
  const raw = await gunzip(buf);
  const v = new Varints(raw);
  const num = v.next();
  const entries = [];
  let last = 0;
  for (let i = 0; i < num; i++) {
    const d = v.next();
    entries.push({ tileId: last + d, offset: 0, length: 0, runLength: 0 });
    last += d;
  }
  for (let i = 0; i < num; i++) entries[i].runLength = v.next();
  for (let i = 0; i < num; i++) entries[i].length = v.next();
  for (let i = 0; i < num; i++) {
    const t = v.next();
    entries[i].offset = (i > 0 && t === 0)
      ? entries[i - 1].offset + entries[i - 1].length
      : t - 1;
  }
  return entries;
}

function findTile(entries, tileId) {
  let m = 0, n = entries.length - 1;
  while (m <= n) {
    const k = (n + m) >> 1;
    const c = tileId - entries[k].tileId;
    if (c > 0) m = k + 1;
    else if (c < 0) n = k - 1;
    else return entries[k];
  }
  if (n >= 0) {
    if (entries[n].runLength === 0) return entries[n];
    if (tileId - entries[n].tileId < entries[n].runLength) return entries[n];
  }
  return null;
}

export class PMTilesReader {
  constructor(getBytes, header) {
    this.getBytes = getBytes;
    this.header = header;
    this._dirCache = new Map();
  }

  static async open(getBytes) {
    const head = await getBytes(0, HEADER_LEN);
    const h = parseHeader(head);
    return new PMTilesReader(getBytes, h);
  }

  async metadata() {
    let b = await this.getBytes(this.header.metadataOffset,
                              this.header.metadataLength);
    if (this.header.internalCompression === 2) b = await gunzip(b);
    return JSON.parse(new TextDecoder().decode(b));
  }

  async _directory(offset, length) {
    const key = `${offset}:${length}`;
    if (!this._dirCache.has(key))
      this._dirCache.set(key, deserializeDirectory(
        await this.getBytes(offset, length)));
    return this._dirCache.get(key);
  }

  // returns {z,x,y,tileId,data(Uint8Array, decompressed if needed)} or null
  async getTile(z, x, y) {
    const tileId = zxyToTileId(z, x, y);
    const h = this.header;
    let dirOffset = h.rootOffset, dirLength = h.rootLength;
    let entry = null;
    for (let depth = 0; depth < 4; depth++) {
      const dir = await this._directory(dirOffset, dirLength);
      entry = findTile(dir, tileId);
      if (!entry) return null;
      if (entry.runLength === 0) {
        dirOffset = h.leafDirectoryOffset + entry.offset;
        dirLength = entry.length;
      } else break;
    }
    if (!entry) return null;
    let data = await this.getBytes(h.tileDataOffset + entry.offset,
                                   entry.length);
    if (h.tileCompression === 2) data = await gunzip(data);  // GZIP=2
    return { z, x, y, tileId, data };
  }
}

export function parseHeader(buf) {
  const b = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  const u8 = new TextDecoder().decode(b.subarray(0, 7));
  if (u8 !== MAGIC) throw new Error("pmtiles: bad magic");
  if (b[7] !== 3) throw new Error(`pmtiles: unsupported spec v${b[7]}`);
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  const u64 = (o) => dv.getBigUint64(o, true);
  // values fit in Number for realistic archives (< 2^53)
  const u64n = (o) => Number(u64(o));
  const i32 = (o) => dv.getInt32(o, true);
  return {
    version: b[7],
    rootOffset: u64n(8), rootLength: u64n(16),
    metadataOffset: u64n(24), metadataLength: u64n(32),
    leafDirectoryOffset: u64n(40), leafDirectoryLength: u64n(48),
    tileDataOffset: u64n(56), tileDataLength: u64n(64),
    addressedTilesCount: u64n(72), tileEntriesCount: u64n(80),
    tileContentsCount: u64n(88),
    clustered: b[96] === 1,
    internalCompression: b[97], tileCompression: b[98], tileType: b[99],
    minZoom: b[100], maxZoom: b[101],
    minLonE7: i32(102), minLatE7: i32(106),
    maxLonE7: i32(110), maxLatE7: i32(114),
    centerZoom: b[118], centerLonE7: i32(119), centerLatE7: i32(123),
  };
}

// ---- byte sources ----

export function httpSource(url, { fetchImpl } = {}) {
  const f = fetchImpl || globalThis.fetch;
  if (!f) throw new Error("httpSource needs fetch");
  return async (offset, length) => {
    const res = await f(url, { headers: { Range: `bytes=${offset}-${offset + length - 1}` } });
    if (!res.ok) throw new Error(`pmtiles range ${offset}+${length}: HTTP ${res.status}`);
    return new Uint8Array(await res.arrayBuffer());
  };
}

export function bufferSource(buf) {
  const b = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  return async (offset, length) => b.subarray(offset, offset + length);
}

export async function fileSource(path) {
  const { open } = await import("node:fs/promises");
  const fh = await open(path, "r");
  return async (offset, length) => {
    const out = new Uint8Array(length);
    const { bytesRead } = await fh.read(out, 0, length, offset);
    return out.subarray(0, bytesRead);
  };
}
