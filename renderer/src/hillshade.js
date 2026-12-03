// Hillshade computation for DEM tiles (Meridian Style Spec v2).
// Pure JS — no DOM/GL — so it is unit-testable in node.
//
// DEM tile encoding: "terrarium" PNG — elevation in metres packed as
//   h = R * 256 + G + B / 256 - 32768
// (the Mapzen/terrarium scheme; ~0.004 m resolution, ±100k m range).
// Our raster tile API (workstream I/J) emits this encoding; the
// renderer never sees raw float32.

export const TERRARIUM_OFFSET = 32768;

// decode one terrarium pixel [r,g,b] (0-255) -> metres
export function terrariumElev(r, g, b) {
  return r * 256 + g + b / 256 - TERRARIUM_OFFSET;
}

// decode a whole RGBA pixel buffer -> Float32Array of elevations (w*h)
export function decodeTerrarium(data, w, h) {
  const out = new Float32Array(w * h);
  for (let i = 0, j = 0; i < w * h; i++, j += 4)
    out[i] = terrariumElev(data[j], data[j + 1], data[j + 2]);
  return out;
}

// Horn's method hillshade.
// elev: Float32Array w*h (row-major, y south), params:
//   azimuthDeg  sun direction clockwise from north (default 315)
//   altitudeDeg sun elevation above horizon (default 45)
//   exaggeration vertical scale factor (default 1)
//   cellDeg     ground resolution in degrees (default ~0.01; used only
//               for slope via metres-per-degree approximation)
// Returns {data: Uint8ClampedArray RGBA, w, h} shaded relief:
// shadowColor -> highlightColor ramp by incidence, accentColor tints
// steep slopes when provided.
const M_PER_DEG_LAT = 111_320;

export function hillshade(elev, w, h, params = {}) {
  const az = (params.azimuthDeg ?? 315) * Math.PI / 180;
  const alt = (params.altitudeDeg ?? 45) * Math.PI / 180;
  const ex = params.exaggeration ?? 1;
  const cellM = (params.cellDeg ?? 0.01) * M_PER_DEG_LAT;
  const shadow = params.shadowColor ?? [0, 0, 0];
  const high = params.highlightColor ?? [255, 255, 255];
  const accent = params.accentColor ?? null;

  const sinA = Math.sin(alt), cosA = Math.cos(alt);
  const sinZ = Math.sin(az), cosZ = Math.cos(az);
  const out = new Uint8ClampedArray(w * h * 4);

  const at = (x, y) => elev[
    Math.max(0, Math.min(h - 1, y)) * w +
    Math.max(0, Math.min(w - 1, x))];

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      // central differences -> dz/dx (east), dz/dy (south-positive)
      const dzdx = (at(x + 1, y) - at(x - 1, y)) * ex / (2 * cellM);
      const dzdy = (at(x, y + 1) - at(x, y - 1)) * ex / (2 * cellM);
      // surface normal for z=f(x,y) with y south: n=(-dzdx, -dzdy, 1)
      // illumination = n . L where L=(sinZ*cosA? ...) — use standard
      // azimuth-from-north convention:
      //   Lx = cos(alt)*sin(az), Ly = -cos(alt)*cos(az) (y south),
      //   Lz = sin(alt)
      const lx = cosA * sinZ, ly = -cosA * cosZ, lz = sinA;
      let il = (-dzdx * lx - dzdy * ly + lz) /
               Math.sqrt(dzdx * dzdx + dzdy * dzdy + 1);
      il = Math.max(0, Math.min(1, (il + 0.5) / 1.5));  // soft ramp
      const i = (y * w + x) * 4;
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
          params.exaggeration ?? 1, params.cellDeg ?? 0.01,
          params.shadowColor?.join(",") ?? "",
          params.highlightColor?.join(",") ?? "",
          params.accentColor?.join(",") ?? ""].join("|");
}
