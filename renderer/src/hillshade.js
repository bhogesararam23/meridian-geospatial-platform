// Hillshade computation for DEM tiles (Meridian Style Spec v2).
// Pure JS — no DOM/GL — so it is unit-testable in node.
//
// DEM tile encoding: "terrarium" PNG — elevation in metres packed as
//   h = R * 256 + G + B / 256 - 32768
// (the Mapzen/terrarium scheme; ~0.004 m resolution, ±100k m range).
// Our raster tile API (workstream I/J) emits this encoding; the
// renderer never sees raw float32. Pixels with alpha=0 are nodata
// and decode to NaN — they must never shade as zero elevation.
//
// Ground resolution: DEM tiles are Web-Mercator XYZ tiles, so metres
// per pixel is isotropic at a given latitude:
//   mpp = 111319.490793 * cos(lat) * (360 / 2^z) / tileWidthPx
// (equivalently 156543.03392 * cos(lat) / 2^z for 256 px tiles).
// Callers should pass params.metersPerPixel; the legacy cellDeg path
// remains for tests but is latitude-corrected when latitudeDeg is
// supplied.

export const TERRARIUM_OFFSET = 32768;
const M_PER_DEG = 111319.490793;

// decode one terrarium pixel [r,g,b,a] -> metres (NaN when a==0)
export function terrariumElev(r, g, b, a = 255) {
  if (a === 0) return NaN;
  return r * 256 + g + b / 256 - TERRARIUM_OFFSET;
}

// decode a whole RGBA pixel buffer -> Float32Array of elevations (w*h),
// NaN for transparent/nodata pixels
export function decodeTerrarium(data, w, h) {
  const out = new Float32Array(w * h);
  for (let i = 0, j = 0; i < w * h; i++, j += 4)
    out[i] = terrariumElev(data[j], data[j + 1], data[j + 2],
                           data[j + 3]);
  return out;
}

// metres per pixel for a Web-Mercator XYZ tile at latitude `latDeg`.
// `px` = pixels across the tile (usually 256); `z` = zoom.
export function metersPerPixel(latDeg, z, px = 256) {
  const lat = Math.max(-85.05112878, Math.min(85.05112878, latDeg));
  return M_PER_DEG * Math.cos(lat * Math.PI / 180) *
         (360 / 2 ** z) / px;
}

// Horn's method hillshade with nodata-aware neighbour sampling.
// elev: Float32Array w*h (row-major, y south; NaN = nodata).
// params:
//   azimuthDeg        sun direction clockwise from north (default 315)
//   altitudeDeg       sun elevation above horizon (default 45)
//   exaggeration      vertical scale factor (default 1)
//   metersPerPixel    ground metres per pixel, isotropic (preferred)
//   cellDeg           legacy: degrees per pixel; converted using
//                     latitudeDeg when given, else naive M_PER_DEG
//   latitudeDeg       tile-centre latitude for cellDeg conversion
//   shadowColor/highlightColor/accentColor  RGB ramps
// Nodata pixels get alpha=0 in the output (honest transparency).
// Invalid neighbours contribute zero gradient (edge-clamped), which
// avoids seams but slightly underestimates slope at data boundaries.
export function hillshade(elev, w, h, params = {}) {
  const az = (params.azimuthDeg ?? 315) * Math.PI / 180;
  const alt = (params.altitudeDeg ?? 45) * Math.PI / 180;
  const ex = params.exaggeration ?? 1;
  let cellM;
  if (params.metersPerPixel) {
    cellM = params.metersPerPixel;
  } else {
    const deg = params.cellDeg ?? 0.01;
    const lat = params.latitudeDeg ?? 0;
    cellM = deg * M_PER_DEG *
            (params.latitudeDeg !== undefined
             ? Math.cos(lat * Math.PI / 180) : 1);
  }
  const shadow = params.shadowColor ?? [0, 0, 0];
  const high = params.highlightColor ?? [255, 255, 255];
  const accent = params.accentColor ?? null;

  const sinA = Math.sin(alt), cosA = Math.cos(alt);
  const sinZ = Math.sin(az), cosZ = Math.cos(az);
  const out = new Uint8ClampedArray(w * h * 4);

  const raw = (x, y) => elev[
    Math.max(0, Math.min(h - 1, y)) * w +
    Math.max(0, Math.min(w - 1, x))];
  // neighbour value with nodata -> centre fallback (zero gradient)
  const at = (x, y, cx, cy) => {
    const v = raw(x, y);
    return Number.isNaN(v) ? elev[cy * w + cx] : v;
  };

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const c = elev[y * w + x];
      if (Number.isNaN(c)) {           // nodata pixel stays transparent
        out[i + 3] = 0;
        continue;
      }
      const dzdx = (at(x + 1, y, x, y) - at(x - 1, y, x, y)) *
                   ex / (2 * cellM);
      const dzdy = (at(x, y + 1, x, y) - at(x, y - 1, x, y)) *
                   ex / (2 * cellM);
      // surface normal for z=f(x,y) with y south: n=(-dzdx,-dzdy,1)
      const lx = cosA * sinZ, ly = -cosA * cosZ, lz = sinA;
      let il = (-dzdx * lx - dzdy * ly + lz) /
               Math.sqrt(dzdx * dzdx + dzdy * dzdy + 1);
      il = Math.max(0, Math.min(1, (il + 0.5) / 1.5));  // soft ramp
      let r = shadow[0] + (high[0] - shadow[0]) * il;
      let g = shadow[1] + (high[1] - shadow[1]) * il;
      let b = shadow[2] + (high[2] - shadow[2]) * il;
      if (accent) {
        const slope = Math.min(1, Math.hypot(dzdx, dzdy) / 2);
        const t = slope * 0.35;
        r += (accent[0] - r) * t;
        g += (accent[1] - g) * t;
        b += (accent[2] - b) * t;
      }
      out[i] = r; out[i + 1] = g; out[i + 2] = b; out[i + 3] = 255;
    }
  }
  return { data: out, w, h };
}

// hillshade params -> cache key (per tile, per style)
export function hillshadeKey(params = {}) {
  return [params.azimuthDeg ?? 315, params.altitudeDeg ?? 45,
          params.exaggeration ?? 1, params.metersPerPixel ?? 0,
          params.cellDeg ?? "", params.latitudeDeg ?? "",
          params.shadowColor?.join(",") ?? "",
          params.highlightColor?.join(",") ?? "",
          params.accentColor?.join(",") ?? ""].join("|");
}
