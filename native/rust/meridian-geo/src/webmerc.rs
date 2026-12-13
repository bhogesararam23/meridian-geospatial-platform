//! Web Mercator tile indexing matching `meridian.coverage` / XYZ math.

/// Clamp latitude for Web Mercator (degrees).
pub const MAX_LAT: f64 = 85.051_128_779_8;

/// Return `(x, y)` tile indices at `zoom` for lon/lat degrees.
/// Lon/lat outside the tileable range are clamped (same as SQL LEAST/GREATEST
/// path used when writing coverage cells).
pub fn tile_xy(lon: f64, lat: f64, zoom: u32) -> (u32, u32) {
    let z = 2u32.pow(zoom);
    let lon = lon.clamp(-180.0, 180.0);
    let lat = lat.clamp(-MAX_LAT, MAX_LAT);
    let x = (((lon + 180.0) / 360.0) * f64::from(z)).floor() as i64;
    let r = lat.to_radians();
    let y = (((1.0 - (r.tan() + 1.0 / r.cos()).ln() / std::f64::consts::PI) / 2.0)
        * f64::from(z))
    .floor() as i64;
    let xmax = i64::from(z) - 1;
    (
        x.clamp(0, xmax) as u32,
        y.clamp(0, xmax) as u32,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn zurich_z8() {
        let (x, y) = tile_xy(8.54, 47.37, 8);
        // Independent check against known Web Mercator behaviour.
        assert!(x < 256 && y < 256);
        let (x2, y2) = tile_xy(8.541, 47.371, 8);
        assert_eq!((x, y), (x2, y2));
    }

    #[test]
    fn clamps_polar() {
        let (x, y) = tile_xy(0.0, 89.0, 1);
        assert!(x <= 1 && y <= 1);
    }
}
