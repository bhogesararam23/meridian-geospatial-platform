//! Spherical destination (direct) problem — haversine sphere.
//!
//! Given start lon/lat, initial bearing (degrees clockwise from north),
//! and distance (metres), return the destination lon/lat.
//! Uses the same mean Earth radius as [`crate::haversine_m`].

use crate::EARTH_RADIUS_M;

/// Destination point on the sphere.
///
/// `bearing_deg` is initial bearing 0..360 (or any real; wrapped).
/// `distance_m` must be finite and ≥ 0.
/// Longitude is normalised to [-180, 180].
pub fn destination_point(
    lon_deg: f64,
    lat_deg: f64,
    bearing_deg: f64,
    distance_m: f64,
) -> [f64; 2] {
    assert!(
        distance_m.is_finite() && distance_m >= 0.0,
        "distance_m must be finite >= 0"
    );
    assert!(lon_deg.is_finite() && lat_deg.is_finite() && bearing_deg.is_finite());

    let delta = distance_m / EARTH_RADIUS_M;
    let theta = bearing_deg.to_radians();
    let phi1 = lat_deg.to_radians();
    let lambda1 = lon_deg.to_radians();

    let sin_phi1 = phi1.sin();
    let cos_phi1 = phi1.cos();
    let sin_delta = delta.sin();
    let cos_delta = delta.cos();

    let phi2 = (sin_phi1 * cos_delta + cos_phi1 * sin_delta * theta.cos()).asin();
    let lambda2 = lambda1
        + (theta.sin() * sin_delta * cos_phi1)
            .atan2(cos_delta - sin_phi1 * phi2.sin());

    let mut lon2 = lambda2.to_degrees();
    lon2 = ((lon2 + 180.0) % 360.0 + 360.0) % 360.0 - 180.0;
    let lat2 = phi2.to_degrees();
    [lon2, lat2]
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{bearing_deg, haversine_m};

    #[test]
    fn due_east_equator_one_degree_ish() {
        // ~111.195 km east of (0,0) ≈ 1° longitude on equator.
        let d = EARTH_RADIUS_M * 1.0_f64.to_radians();
        let [lon, lat] = destination_point(0.0, 0.0, 90.0, d);
        assert!((lon - 1.0).abs() < 1e-6, "lon={lon}");
        assert!(lat.abs() < 1e-9, "lat={lat}");
    }

    #[test]
    fn zero_distance_is_identity() {
        let [lon, lat] = destination_point(-75.55, 39.75, 42.0, 0.0);
        assert!((lon - (-75.55)).abs() < 1e-12);
        assert!((lat - 39.75).abs() < 1e-12);
    }

    #[test]
    fn roundtrip_distance_and_bearing() {
        let start = (-75.55_f64, 39.75_f64);
        let bearing = 165.0_f64;
        let dist = 65_000.0_f64;
        let [lon2, lat2] = destination_point(start.0, start.1, bearing, dist);
        let got_d = haversine_m(start.0, start.1, lon2, lat2);
        let got_b = bearing_deg(start.0, start.1, lon2, lat2);
        assert!((got_d - dist).abs() < 1e-3, "dist {got_d} vs {dist}");
        let db = (got_b - bearing).rem_euclid(360.0);
        let db = if db > 180.0 { db - 360.0 } else { db };
        assert!(db.abs() < 1e-6, "bearing delta {db}");
    }
}
