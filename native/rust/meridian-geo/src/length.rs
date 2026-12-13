//! Geodesic polyline length (sum of haversine segments).

use crate::{EARTH_RADIUS_M, EARTH_RADIUS_ROUTING_M};

/// Haversine metres with an explicit Earth radius.
fn hav_r(lon1: f64, lat1: f64, lon2: f64, lat2: f64, radius_m: f64) -> f64 {
    let p1 = lat1.to_radians();
    let p2 = lat2.to_radians();
    let dp = (lat2 - lat1).to_radians();
    let dl = (lon2 - lon1).to_radians();
    let a = (dp / 2.0).sin().powi(2)
        + p1.cos() * p2.cos() * (dl / 2.0).sin().powi(2);
    2.0 * radius_m * a.sqrt().asin()
}

/// Great-circle length using the search-ranking radius ([`EARTH_RADIUS_M`]).
pub fn polyline_length_m(coords: &[[f64; 2]]) -> f64 {
    polyline_length_m_r(coords, EARTH_RADIUS_M)
}

/// Great-circle length using the routing-network radius
/// ([`EARTH_RADIUS_ROUTING_M`]) — parity with `network.path_length_m`.
pub fn polyline_length_routing_m(coords: &[[f64; 2]]) -> f64 {
    polyline_length_m_r(coords, EARTH_RADIUS_ROUTING_M)
}

/// Great-circle length with an explicit Earth radius (metres).
pub fn polyline_length_m_r(coords: &[[f64; 2]], radius_m: f64) -> f64 {
    if coords.len() < 2 {
        return 0.0;
    }
    let mut total = 0.0;
    for w in coords.windows(2) {
        total += hav_r(w[0][0], w[0][1], w[1][0], w[1][1], radius_m);
    }
    total
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::EARTH_RADIUS_M;

    #[test]
    fn equator_one_degree() {
        let d = polyline_length_m(&[[0.0, 0.0], [1.0, 0.0]]);
        let expect = EARTH_RADIUS_M * 1.0_f64.to_radians();
        assert!((d - expect).abs() < 1e-3);
    }

    #[test]
    fn empty_and_point() {
        assert_eq!(polyline_length_m(&[]), 0.0);
        assert_eq!(polyline_length_m(&[[1.0, 2.0]]), 0.0);
    }
}
