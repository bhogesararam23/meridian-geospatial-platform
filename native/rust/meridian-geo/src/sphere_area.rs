//! Spherical polygon area (Chamberlain–Duquette) on the mean sphere.
//!
//! Suitable for small-to-moderate geographic rings. Not a substitute for
//! PostGIS `geography` area on production rows. Antimeridian-crossing
//! rings should be split first ([`crate::split_antimeridian_bbox`] only
//! covers AABBs — cut geometry separately).

use crate::EARTH_RADIUS_M;

/// Absolute surface area (m²) of a closed lon/lat ring on the mean sphere.
///
/// Uses the Chamberlain–Duquette formula:
/// `A = ½ R² |Σ (λᵢ₊₁ − λᵢ) (sin φᵢ + sin φᵢ₊₁)|` with λ, φ in radians.
/// Returns 0 for degenerate rings (<3 vertices).
pub fn spherical_ring_area_m2(ring: &[[f64; 2]]) -> f64 {
    let n = if ring.first() == ring.last() && ring.len() > 1 {
        ring.len() - 1
    } else {
        ring.len()
    };
    if n < 3 {
        return 0.0;
    }
    let mut sum = 0.0;
    for i in 0..n {
        let j = (i + 1) % n;
        let lon1 = ring[i][0].to_radians();
        let lat1 = ring[i][1].to_radians();
        let lon2 = ring[j][0].to_radians();
        let lat2 = ring[j][1].to_radians();
        let mut d_lon = lon2 - lon1;
        // Take the short arc across ±π to reduce antimeridian artifacts
        // for nearly-local rings.
        if d_lon > std::f64::consts::PI {
            d_lon -= 2.0 * std::f64::consts::PI;
        } else if d_lon < -std::f64::consts::PI {
            d_lon += 2.0 * std::f64::consts::PI;
        }
        sum += d_lon * (lat1.sin() + lat2.sin());
    }
    (sum.abs() * EARTH_RADIUS_M * EARTH_RADIUS_M) / 2.0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn equator_quad_positive() {
        // Roughly 1°×1° near equator ≈ (111195 m)^2.
        let ring = [
            [0.0, 0.0],
            [1.0, 0.0],
            [1.0, 1.0],
            [0.0, 1.0],
            [0.0, 0.0],
        ];
        let a = spherical_ring_area_m2(&ring);
        let expect = 111_195.0_f64.powi(2);
        assert!(a > 0.0, "a={a}");
        assert!((a - expect).abs() / expect < 0.02, "a={a} expect≈{expect}");
    }

    #[test]
    fn short_ring_zero() {
        assert_eq!(spherical_ring_area_m2(&[[0.0, 0.0], [1.0, 0.0]]), 0.0);
    }

    #[test]
    fn orientation_abs_equal() {
        let ccw = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]];
        let cw = [[0.0, 0.0], [0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]];
        let a = spherical_ring_area_m2(&ccw);
        let b = spherical_ring_area_m2(&cw);
        assert!((a - b).abs() < 1e-3, "a={a} b={b}");
    }
}
