//! Analytic lon/lat AABB for a great-circle radius (sphere).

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
    assert!(radius_m.is_finite() && radius_m >= 0.0, "radius_m must be finite >= 0");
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

#[cfg(test)]
mod tests {
    use super::*;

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
