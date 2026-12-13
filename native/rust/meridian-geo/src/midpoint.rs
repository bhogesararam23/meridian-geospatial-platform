//! Spherical midpoint on the haversine sphere.

use crate::destination_point;
use crate::{bearing_deg, haversine_m};

/// Great-circle midpoint between two lon/lat points.
///
/// Equivalent to travelling half the haversine distance along the
/// initial bearing from `a` toward `b`.
pub fn midpoint(lon1: f64, lat1: f64, lon2: f64, lat2: f64) -> [f64; 2] {
    let dist = haversine_m(lon1, lat1, lon2, lat2);
    if dist == 0.0 {
        return [lon1, lat1];
    }
    let bearing = bearing_deg(lon1, lat1, lon2, lat2);
    destination_point(lon1, lat1, bearing, dist / 2.0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn equator_half_degree() {
        let [lon, lat] = midpoint(0.0, 0.0, 2.0, 0.0);
        assert!((lon - 1.0).abs() < 1e-6, "lon={lon}");
        assert!(lat.abs() < 1e-9);
    }

    #[test]
    fn identical_points() {
        let [lon, lat] = midpoint(-75.5, 39.7, -75.5, 39.7);
        assert!((lon - (-75.5)).abs() < 1e-12);
        assert!((lat - 39.7).abs() < 1e-12);
    }
}
