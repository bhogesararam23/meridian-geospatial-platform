// Minimal protobuf wire-format reader — just what MVT needs.
// vector_tile.proto uses only varint and length-delimited fields.

export class PBFReader {
  constructor(buf) {
    this.buf = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
    this.pos = 0;
  }
  get done() { return this.pos >= this.buf.length; }
  varint() {
    let result = 0, shift = 0;
    for (;;) {
      if (this.pos >= this.buf.length) throw new Error("pbf: truncated varint");
      const b = this.buf[this.pos++];
      result += (b & 0x7f) * 2 ** shift;
      if (!(b & 0x80)) break;
      shift += 7;
      if (shift > 63) throw new Error("pbf: varint too long");
    }
    return result;
  }
  bytes() {
    const len = this.varint();
    if (this.pos + len > this.buf.length)
      throw new Error("pbf: truncated bytes field");
    const out = this.buf.subarray(this.pos, this.pos + len);
    this.pos += len;
    return out;
  }
  // read fields until done; cb(fieldNo, wireType, reader)
  fields(cb) {
    while (!this.done) {
      const key = this.varint();
      const field = key >>> 3, wire = key & 7;
      cb(field, wire, this);
    }
  }
  skip(wire) {
    if (wire === 0) this.varint();
    else if (wire === 1) this.pos += 8;
    else if (wire === 2) this.bytes();
    else if (wire === 5) this.pos += 4;
    else throw new Error(`pbf: unsupported wire type ${wire}`);
  }
}
