//! Rhumb-line (constant bearing) helpers on the mean sphere.
//!
//! Distinct from great-circle [`crate::destination_point`]. Useful for
//! charting / loxodrome research. Production routing remains graph-based
//! geodesic assembly; do not substitute rhumb for road costs.

use crate::EARTH_RADIUS_M;

const EPS: f64 = 1e-12;

/// Rhumb (loxodrome) destination: travel `distance_m` at constant
/// `bearing_deg` (clockwise from north) from `(lon, lat)`.
pub fn rhumb_destination(
    lon: f64,
    lat: f64,
    bearing_deg: f64,
    distance_m: f64,
) -> [f64; 2] {
    if distance_m == 0.0 {
        return [lon, lat];
    }
    let delta = distance_m / EARTH_RADIUS_M;
    let theta = bearing_deg.to_radians();
    let phi1 = lat.to_radians();
    let mut phi2 = phi1 + delta * theta.cos();
    // Clamp to poles.
    if phi2 > std::f64::consts::FRAC_PI_2 - EPS {
        phi2 = std::f64::consts::FRAC_PI_2 - EPS;
    } else if phi2 < -std::f64::consts::FRAC_PI_2 + EPS {
        phi2 = -std::f64::consts::FRAC_PI_2 + EPS;
    }
    let d_psi = ((phi2 / 2.0 + std::f64::consts::FRAC_PI_4).tan().ln())
        - ((phi1 / 2.0 + std::f64::consts::FRAC_PI_4).tan().ln());
    let q = if d_psi.abs() > EPS {
        (phi2 - phi1) / d_psi
    } else {
        phi1.cos()
    };
    let d_lambda = delta * theta.sin() / q;
    let mut lon2 = lon + d_lambda.to_degrees();
    lon2 = ((lon2 + 180.0) % 360.0 + 360.0) % 360.0 - 180.0;
    [lon2, phi2.to_degrees()]
}

/// Point at fraction `t` ∈ [0, 1] along the rhumb a→b.
pub fn interpolate_rhumb(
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
    let dist = rhumb_distance_m(lon_a, lat_a, lon_b, lat_b);
    if dist == 0.0 {
        return [lon_a, lat_a];
    }
    let bearing = rhumb_bearing_deg(lon_a, lat_a, lon_b, lat_b);
    rhumb_destination(lon_a, lat_a, bearing, dist * t)
}

/// Initial rhumb bearing (degrees, 0..360) from a→b.
pub fn rhumb_bearing_deg(lon_a: f64, lat_a: f64, lon_b: f64, lat_b: f64) -> f64 {
    let phi1 = lat_a.to_radians();
    let phi2 = lat_b.to_radians();
    let mut d_lambda = (lon_b - lon_a).to_radians();
    // Take shorter longitude difference.
    if d_lambda > std::f64::consts::PI {
        d_lambda -= 2.0 * std::f64::consts::PI;
    } else if d_lambda < -std::f64::consts::PI {
        d_lambda += 2.0 * std::f64::consts::PI;
    }
    let d_psi = ((phi2 / 2.0 + std::f64::consts::FRAC_PI_4).tan().ln())
        - ((phi1 / 2.0 + std::f64::consts::FRAC_PI_4).tan().ln());
    let theta = d_lambda.atan2(d_psi);
    (theta.to_degrees() + 360.0) % 360.0
}

/// Rhumb distance (metres) between two points on the mean sphere.
pub fn rhumb_distance_m(lon_a: f64, lat_a: f64, lon_b: f64, lat_b: f64) -> f64 {
    let phi1 = lat_a.to_radians();
    let phi2 = lat_b.to_radians();
    let mut d_lambda = (lon_b - lon_a).to_radians();
    if d_lambda > std::f64::consts::PI {
        d_lambda -= 2.0 * std::f64::consts::PI;
    } else if d_lambda < -std::f64::consts::PI {
        d_lambda += 2.0 * std::f64::consts::PI;
    }
    let d_phi = phi2 - phi1;
    let d_psi = ((phi2 / 2.0 + std::f64::consts::FRAC_PI_4).tan().ln())
        - ((phi1 / 2.0 + std::f64::consts::FRAC_PI_4).tan().ln());
    let q = if d_psi.abs() > EPS {
        d_phi / d_psi
    } else {
        phi1.cos()
    };
    let delta = (d_phi * d_phi + q * q * d_lambda * d_lambda).sqrt();
    delta * EARTH_RADIUS_M
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::haversine_m;

    #[test]
    fn due_east_equator_matches_haversine_approx() {
        let d = rhumb_destination(0.0, 0.0, 90.0, 111_194.926_644_55);
        // ~1° east on equator; rhumb ≈ great-circle near equator.
        assert!((d[0] - 1.0).abs() < 1e-4, "lon={}", d[0]);
        assert!(d[1].abs() < 1e-6);
        let back = rhumb_distance_m(0.0, 0.0, d[0], d[1]);
        assert!((back - 111_194.926_644_55).abs() < 1.0);
    }

    #[test]
    fn bearing_north_is_zero() {
        let b = rhumb_bearing_deg(0.0, 10.0, 0.0, 20.0);
        assert!(b.abs() < 1e-6 || (b - 360.0).abs() < 1e-6, "b={b}");
    }

    #[test]
    fn zero_distance_identity() {
        let d = rhumb_destination(-75.5, 39.7, 45.0, 0.0);
        assert_eq!(d, [-75.5, 39.7]);
    }

    #[test]
    fn interpolate_half_east_midlat() {
        let [lon, lat] = interpolate_rhumb(0.0, 45.0, 2.0, 45.0, 0.5);
        assert!((lon - 1.0).abs() < 1e-6, "lon={lon}");
        assert!((lat - 45.0).abs() < 1e-6, "lat={lat}");
    }

    #[test]
    fn mid_lat_east_roundtrips_distance() {
        let dest_r = rhumb_destination(0.0, 60.0, 90.0, 100_000.0);
        assert!(dest_r[0].abs() > 0.5, "lon={}", dest_r[0]);
        let back = rhumb_distance_m(0.0, 60.0, dest_r[0], dest_r[1]);
        assert!((back - 100_000.0).abs() < 2.0, "back={back}");
        // Great-circle chord is shorter than rhumb at mid-latitudes for E-W.
        let gc = haversine_m(0.0, 60.0, dest_r[0], dest_r[1]);
        assert!(gc < back, "gc={gc} rhumb={back}");
    }
}
