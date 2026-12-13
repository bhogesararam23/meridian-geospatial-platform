//! Antimeridian helpers for lon/lat AABBs.
//!
//! When `max_lon < min_lon`, the box is interpreted as wrapping the
//! ±180° meridian and split into two non-wrapping AABBs.

use crate::clip::Aabb;

/// Normalize longitude into [-180, 180].
pub fn normalize_lon(lon: f64) -> f64 {
    let mut x = lon % 360.0;
    if x > 180.0 {
        x -= 360.0;
    } else if x < -180.0 {
        x += 360.0;
    }
    x
}

/// Split a possibly wrapping lon/lat box into 1–2 non-wrapping AABBs.
pub fn split_bbox(min_lon: f64, min_lat: f64, max_lon: f64, max_lat: f64) -> Vec<Aabb> {
    let min_lat = min_lat.clamp(-90.0, 90.0);
    let max_lat = max_lat.clamp(-90.0, 90.0);
    let a = normalize_lon(min_lon);
    let b = normalize_lon(max_lon);
    if a <= b {
        vec![Aabb::new(a, min_lat, b, max_lat)]
    } else {
        // Wraps: [a, 180] U [-180, b]
        vec![
            Aabb::new(a, min_lat, 180.0, max_lat),
            Aabb::new(-180.0, min_lat, b, max_lat),
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn non_wrapping() {
        let parts = split_bbox(-10.0, 0.0, 10.0, 5.0);
        assert_eq!(parts.len(), 1);
        assert_eq!(parts[0].min_x, -10.0);
        assert_eq!(parts[0].max_x, 10.0);
    }

    #[test]
    fn wrapping_pacific() {
        let parts = split_bbox(170.0, -10.0, -170.0, 10.0);
        assert_eq!(parts.len(), 2);
        assert_eq!(parts[0].min_x, 170.0);
        assert_eq!(parts[0].max_x, 180.0);
        assert_eq!(parts[1].min_x, -180.0);
        assert_eq!(parts[1].max_x, -170.0);
    }
}
