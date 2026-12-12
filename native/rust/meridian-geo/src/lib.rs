//! Meridian geospatial kernels (experimental).
//!
//! First surface: great-circle distance matching
//! `meridian.search.rank._haversine_m` for cross-language parity tests.
//! This crate is not yet wired into production services.

/// Mean Earth radius used by Meridian Python haversine (metres).
pub const EARTH_RADIUS_M: f64 = 6_371_000.0;

/// Great-circle distance in metres (haversine).
///
/// Parity target: `meridian.search.rank._haversine_m`.
pub fn haversine_m(lon1: f64, lat1: f64, lon2: f64, lat2: f64) -> f64 {
    let p1 = lat1.to_radians();
    let p2 = lat2.to_radians();
    let dp = (lat2 - lat1).to_radians();
    let dl = (lon2 - lon1).to_radians();
    let a = (dp / 2.0).sin().powi(2)
        + p1.cos() * p2.cos() * (dl / 2.0).sin().powi(2);
    2.0 * EARTH_RADIUS_M * a.sqrt().asin()
}

/// Batch haversine: each input is `[lon1, lat1, lon2, lat2]`.
pub fn haversine_batch_m(pairs: &[[f64; 4]]) -> Vec<f64> {
    pairs
        .iter()
        .map(|p| haversine_m(p[0], p[1], p[2], p[3]))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wilmington_dover_order_of_magnitude() {
        // Rough Wilmington → Dover, DE
        let d = haversine_m(-75.55, 39.75, -75.52, 39.16);
        assert!(d > 60_000.0 && d < 70_000.0, "got {d}");
    }

    #[test]
    fn zero_distance() {
        assert!((haversine_m(-75.5, 39.7, -75.5, 39.7)).abs() < 1e-9);
    }

    #[test]
    fn batch_matches_scalar() {
        let pairs = [[-75.5_f64, 39.7, -75.4, 39.8], [0.0, 0.0, 1.0, 0.0]];
        let out = haversine_batch_m(&pairs);
        assert_eq!(out.len(), 2);
        assert!((out[0] - haversine_m(-75.5, 39.7, -75.4, 39.8)).abs() < 1e-9);
    }
}
