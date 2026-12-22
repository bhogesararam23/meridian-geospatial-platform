//! Analytic lon/lat AABB for a great-circle radius (sphere).

use crate::antimeridian::split_bbox;
use crate::EARTH_RADIUS_M;
use std::f64::consts::PI;

/// Axis-aligned lon/lat box covering every point within `radius_m`
/// of `(lon_deg, lat_deg)` on the mean sphere.
///
/// Returns `(min_lon, min_lat, max_lon, max_lat)`. When the circle
/// crosses the antimeridian, `min_lon > max_lon` (wrapping form).
/// Parity target: `meridian.search.bboxutil.radius_bbox`.
pub fn radius_bbox(lon_deg: f64, lat_deg: f64, radius_m: f64) -> [f64; 4] {
    assert!(
        (-180.0..=180.0).contains(&lon_deg) && (-90.0..=90.0).contains(&lat_deg),
        "lon/lat out of range"
    );
    assert!(
        radius_m.is_finite() && radius_m >= 0.0,
        "radius_m must be finite >= 0"
    );
    if radius_m == 0.0 {
        return [lon_deg, lat_deg, lon_deg, lat_deg];
    }

    let delta = radius_m / EARTH_RADIUS_M;
    let lat_rad = lat_deg.to_radians();
    let min_lat = (lat_rad - delta).to_degrees().clamp(-90.0, 90.0);
    let max_lat = (lat_rad + delta).to_degrees().clamp(-90.0, 90.0);

    if lat_rad.abs() + delta >= PI / 2.0 - 1e-12 {
        return [-180.0, min_lat, 180.0, max_lat];
    }

    let cos_lat = lat_rad.cos();
    if cos_lat <= 1e-15 {
        return [-180.0, min_lat, 180.0, max_lat];
    }
    let arg = delta.sin() / cos_lat;
    if arg >= 1.0 - 1e-15 {
        return [-180.0, min_lat, 180.0, max_lat];
    }
    let dlon = arg.min(1.0).asin().to_degrees();
    let west = lon_deg - dlon;
    let east = lon_deg + dlon;
    if west < -180.0 || east > 180.0 {
        let west_n = ((west + 180.0).rem_euclid(360.0) + 360.0).rem_euclid(360.0) - 180.0;
        let east_n = ((east + 180.0).rem_euclid(360.0) + 360.0).rem_euclid(360.0) - 180.0;
        if west_n > east_n {
            return [west_n, min_lat, east_n, max_lat];
        }
        return [-180.0, min_lat, 180.0, max_lat];
    }
    [west, min_lat, east, max_lat]
}

/// Expand a lon/lat AABB by `meters` using spherical radius boxes at
/// corners and centre. Returns 1–N non-wrapping boxes (antimeridian split).
///
/// Parity target: `meridian.search.bboxutil.expand_lonlat_bbox`.
pub fn expand_lonlat_bbox(
    min_lon: f64,
    min_lat: f64,
    max_lon: f64,
    max_lat: f64,
    meters: f64,
) -> Vec<[f64; 4]> {
    assert!(
        meters.is_finite() && meters >= 0.0,
        "meters must be finite >= 0"
    );
    if meters == 0.0 {
        return split_bbox(min_lon, min_lat, max_lon, max_lat)
            .into_iter()
            .map(|b| [b.min_x, b.min_y, b.max_x, b.max_y])
            .collect();
    }
    let parts = split_bbox(min_lon, min_lat, max_lon, max_lat);
    let mut out: Vec<[f64; 4]> = Vec::new();
    for p in parts {
        let mnx = p.min_x;
        let mny = p.min_y;
        let mxx = p.max_x;
        let mxy = p.max_y;
        let samples = [
            (mnx, mny),
            (mxx, mny),
            (mnx, mxy),
            (mxx, mxy),
            ((mnx + mxx) / 2.0, (mny + mxy) / 2.0),
        ];
        let mut south = 90.0_f64;
        let mut north = -90.0_f64;
        let mut west = f64::NAN;
        let mut east = f64::NAN;
        let mut wrapping = false;
        for (lon, lat) in samples {
            let [w, s, e, n] = radius_bbox(lon, lat, meters);
            south = south.min(s);
            north = north.max(n);
            if w > e {
                wrapping = true;
            }
            if west.is_nan() {
                west = w;
                east = e;
            } else if wrapping || w > e || west > east {
                wrapping = true;
                west = -180.0;
                east = 180.0;
            } else {
                west = west.min(w);
                east = east.max(e);
            }
        }
        let boxes = if wrapping || west > east {
            split_bbox(-180.0, south, 180.0, north)
        } else {
            split_bbox(west, south, east, north)
        };
        for b in boxes {
            let row = [b.min_x, b.min_y, b.max_x, b.max_y];
            if !out.contains(&row) {
                out.push(row);
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expand_contains_original() {
        let boxes = expand_lonlat_bbox(-1.0, 0.0, 1.0, 1.0, 5_000.0);
        assert_eq!(boxes.len(), 1);
        let [w, s, e, n] = boxes[0];
        assert!(w <= -1.0 && s <= 0.0 && e >= 1.0 && n >= 1.0);
    }

    #[test]
    fn equator_one_km_symmetric() {
        let [w, s, e, n] = radius_bbox(0.0, 0.0, 1000.0);
        assert!(w < 0.0 && e > 0.0 && s < 0.0 && n > 0.0);
        assert!((e + w).abs() < 1e-9);
        assert!((n + s).abs() < 1e-9);
        assert!(e > 0.008 && e < 0.010);
    }

    #[test]
    fn polar_full_longitude() {
        let [w, _s, e, _n] = radius_bbox(10.0, 89.99, 100_000.0);
        assert_eq!(w, -180.0);
        assert_eq!(e, 180.0);
    }
}
