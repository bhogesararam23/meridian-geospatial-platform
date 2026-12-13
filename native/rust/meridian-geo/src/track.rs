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
/// point on the great circle to `p`. Negative if behind `a`, greater
/// than |a→b| if past `b`. Uses atan2 so the sign is preserved
/// (acos-only form is always non-negative and breaks segment clamp).
pub fn along_track_m(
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
    // δ_at = atan2( sin δ13 · cos(θ13−θ12), cos δ13 )
    let delta_at = (d13.sin() * (b13 - b12).cos()).atan2(d13.cos());
    delta_at * EARTH_RADIUS_M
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

/// Point at fraction `t` ∈ [0, 1] along the great-circle a→b.
///
/// `t` outside [0, 1] is clamped. Matches Python
/// `meridian.search.bboxutil.interpolate_geodesic`.
pub fn interpolate_geodesic(
    lon_a: f64,
    lat_a: f64,
    lon_b: f64,
    lat_b: f64,
    fraction: f64,
) -> [f64; 2] {
    let t = fraction.clamp(0.0, 1.0);
    if t == 0.0 {
        return [lon_a, lat_a];
    }
    if t == 1.0 {
        return [lon_b, lat_b];
    }
    let dist = haversine_m(lon_a, lat_a, lon_b, lat_b);
    if dist == 0.0 {
        return [lon_a, lat_a];
    }
    let bearing = bearing_deg(lon_a, lat_a, lon_b, lat_b);
    destination_point(lon_a, lat_a, bearing, dist * t)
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

    #[test]
    fn closest_clamps_behind_start() {
        let [lon, lat] = closest_on_segment(0.0, 0.0, 1.0, 0.0, -1.0, 0.0);
        assert!((lon - 0.0).abs() < 1e-9, "lon={lon}");
        assert!(lat.abs() < 1e-9, "lat={lat}");
        let along = along_track_m(0.0, 0.0, 1.0, 0.0, -1.0, 0.0);
        assert!(along < 0.0, "along={along}");
    }

    #[test]
    fn interpolate_midpoint_matches_midpoint_helper() {
        use crate::midpoint;
        let [lon, lat] = interpolate_geodesic(0.0, 0.0, 10.0, 0.0, 0.5);
        let [mlon, mlat] = midpoint(0.0, 0.0, 10.0, 0.0);
        assert!((lon - mlon).abs() < 1e-9);
        assert!((lat - mlat).abs() < 1e-9);
    }

    #[test]
    fn interpolate_clamps_fraction() {
        let [lon, lat] = interpolate_geodesic(-75.0, 39.0, -74.0, 40.0, -0.5);
        assert!((lon - (-75.0)).abs() < 1e-12);
        assert!((lat - 39.0).abs() < 1e-12);
        let [lon2, lat2] = interpolate_geodesic(-75.0, 39.0, -74.0, 40.0, 2.0);
        assert!((lon2 - (-74.0)).abs() < 1e-12);
        assert!((lat2 - 40.0).abs() < 1e-12);
    }
}
