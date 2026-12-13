//! Cross-track and along-track distances on the mean sphere.
//!
//! Useful for map-match / snap QC research. Production offline snap
//! remains the planar equirectangular helper in `routing.offline`.

use crate::{bearing_deg, destination_point, haversine_m, EARTH_RADIUS_M};

/// Signed cross-track distance (metres) of `p` relative to great-circle
/// `a`→`b`. Positive = right of the path when travelling a→b
/// (clockwise-from-N bearing convention).
pub fn cross_track_m(
    lon_a: f64,
    lat_a: f64,
    lon_b: f64,
    lat_b: f64,
    lon_p: f64,
    lat_p: f64,
) -> f64 {
    let d13 = haversine_m(lon_a, lat_a, lon_p, lat_p) / EARTH_RADIUS_M;
    let b13 = bearing_deg(lon_a, lat_a, lon_p, lat_p).to_radians();
    let b12 = bearing_deg(lon_a, lat_a, lon_b, lat_b).to_radians();
    d13.sin() * (b13 - b12).sin() * EARTH_RADIUS_M
}

/// Along-track distance (metres) from `a` toward `b` to the closest
/// point on the great circle to `p`. May be negative if behind `a`,
/// or greater than |a→b| if past `b`.
pub fn along_track_m(
    lon_a: f64,
    lat_a: f64,
    lon_b: f64,
    lat_b: f64,
    lon_p: f64,
    lat_p: f64,
) -> f64 {
    let d13 = haversine_m(lon_a, lat_a, lon_p, lat_p) / EARTH_RADIUS_M;
    let xt = cross_track_m(lon_a, lat_a, lon_b, lat_b, lon_p, lat_p) / EARTH_RADIUS_M;
    // cos(d_xt) may be slightly >1 from FP — clamp for acos domain.
    let cos_xt = xt.cos().clamp(-1.0, 1.0);
    let inner = (d13.cos() / cos_xt).clamp(-1.0, 1.0);
    inner.acos() * EARTH_RADIUS_M
}

/// Closest point on the great-circle *segment* a→b. Returns `[lon, lat]`.
pub fn closest_on_segment(
    lon_a: f64,
    lat_a: f64,
    lon_b: f64,
    lat_b: f64,
    lon_p: f64,
    lat_p: f64,
) -> [f64; 2] {
    let ab = haversine_m(lon_a, lat_a, lon_b, lat_b);
    if ab == 0.0 {
        return [lon_a, lat_a];
    }
    let along = along_track_m(lon_a, lat_a, lon_b, lat_b, lon_p, lat_p).clamp(0.0, ab);
    let bearing = bearing_deg(lon_a, lat_a, lon_b, lat_b);
    destination_point(lon_a, lat_a, bearing, along)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn point_on_equator_path_zero_xt() {
        let xt = cross_track_m(0.0, 0.0, 10.0, 0.0, 5.0, 0.0);
        assert!(xt.abs() < 1e-6, "xt={xt}");
    }

    #[test]
    fn north_of_equator_path_is_left_negative() {
        // Travelling east: north is left → negative under right-positive.
        let xt = cross_track_m(0.0, 0.0, 10.0, 0.0, 5.0, 1.0);
        assert!(xt < 0.0, "xt={xt}");
        assert!((xt.abs() - haversine_m(5.0, 0.0, 5.0, 1.0)).abs() < 50.0);
    }
}
