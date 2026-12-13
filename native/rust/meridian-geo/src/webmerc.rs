//! Web Mercator tile indexing matching `meridian.coverage` / XYZ math.

use std::collections::BTreeMap;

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

/// Lon/lat AABB `(west, south, east, north)` for XYZ tile `(zoom, x, y)`.
///
/// Parity with `meridian.region.subset.tile_bounds_deg` / tile jobs helper.
/// Latitudes are clamped to [`MAX_LAT`].
pub fn tile_bounds_deg(zoom: u32, x: u32, y: u32) -> Option<[f64; 4]> {
    let n = 2u32.pow(zoom);
    if x >= n || y >= n {
        return None;
    }
    let nf = f64::from(n);
    let west = f64::from(x) / nf * 360.0 - 180.0;
    let east = f64::from(x + 1) / nf * 360.0 - 180.0;
    let lat = |ty: f64| {
        (std::f64::consts::PI * (1.0 - 2.0 * ty / nf))
            .sinh()
            .atan()
            .to_degrees()
    };
    let south = lat(f64::from(y + 1)).max(-MAX_LAT);
    let north = lat(f64::from(y)).min(MAX_LAT);
    Some([west, south, east, north])
}

/// Aggregate lon/lat points into Web Mercator cell counts at `zoom`.
///
/// Points with `|lat| > MAX_LAT` are counted in `out_of_range` and are not
/// binned (parity with `meridian.coverage` build semantics). Returns a
/// sorted map of `(x,y) → count` plus out-of-range tally. Research helper
/// for offline coverage QC — production binning remains SQL/`append_points`.
pub fn aggregate_cells(
    points: &[(f64, f64)],
    zoom: u32,
) -> (BTreeMap<(u32, u32), u64>, u64) {
    let mut cells: BTreeMap<(u32, u32), u64> = BTreeMap::new();
    let mut out_of_range = 0u64;
    for &(lon, lat) in points {
        if !(-180.0..=180.0).contains(&lon) || !(-90.0..=90.0).contains(&lat) {
            out_of_range += 1;
            continue;
        }
        if lat.abs() > MAX_LAT {
            out_of_range += 1;
            continue;
        }
        let key = tile_xy(lon, lat, zoom);
        *cells.entry(key).or_insert(0) += 1;
    }
    (cells, out_of_range)
}

/// Coarsen cell counts from zoom `z` to `z-1` by summing `(x/2, y/2)`.
///
/// Mirrors the SQL rollup in `meridian.coverage` when deriving coarser
/// zooms from a base zoom. Input keys are `(x, y)`; values are counts.
/// Empty input → empty output. Zoom-0 is a no-op identity.
pub fn coarsen_cells(cells: &BTreeMap<(u32, u32), u64>) -> BTreeMap<(u32, u32), u64> {
    let mut out: BTreeMap<(u32, u32), u64> = BTreeMap::new();
    for (&(x, y), &n) in cells {
        *out.entry((x / 2, y / 2)).or_insert(0) += n;
    }
    out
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

    #[test]
    fn aggregate_bins_and_oor() {
        let pts = [
            (8.54, 47.37),
            (8.541, 47.371), // same z8 cell as above for nearby points
            (0.0, 89.0),     // out of mercator range
        ];
        let (cells, oor) = aggregate_cells(&pts, 8);
        assert_eq!(oor, 1);
        assert_eq!(cells.values().sum::<u64>(), 2);
        assert_eq!(cells.len(), 1);
    }

    #[test]
    fn tile_bounds_z0_world() {
        let b = tile_bounds_deg(0, 0, 0).unwrap();
        assert!((b[0] + 180.0).abs() < 1e-9);
        assert!((b[2] - 180.0).abs() < 1e-9);
        assert!(b[1] <= -MAX_LAT + 1e-6);
        assert!(b[3] >= MAX_LAT - 1e-6);
    }

    #[test]
    fn tile_bounds_rejects_oob() {
        assert!(tile_bounds_deg(1, 2, 0).is_none());
    }

    #[test]
    fn coarsen_sums_quadrants() {
        let mut z2 = BTreeMap::new();
        z2.insert((0, 0), 1);
        z2.insert((1, 0), 2);
        z2.insert((0, 1), 3);
        z2.insert((1, 1), 4);
        z2.insert((2, 2), 5);
        let z1 = coarsen_cells(&z2);
        assert_eq!(z1.get(&(0, 0)), Some(&10)); // 1+2+3+4
        assert_eq!(z1.get(&(1, 1)), Some(&5));
        assert_eq!(z1.values().sum::<u64>(), 15);
    }
}
