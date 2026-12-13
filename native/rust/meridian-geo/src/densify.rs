//! Polyline densification on the mean sphere (geodesic + rhumb).
//!
//! Inserts intermediate points so consecutive vertices are at most
//! `max_step_m` apart. Research helper for map-match QC / high-lat snap
//! experiments — production geometry stays PostGIS/Shapely.

use crate::clip::Aabb;
use crate::{
    bearing_deg, coords_aabb, destination_point, haversine_m, rhumb_bearing_deg,
    rhumb_destination, rhumb_distance_m,
};

/// Densify a lon/lat polyline so consecutive points are ≤ `max_step_m`.
///
/// Empty / single-point inputs are returned unchanged. `max_step_m` must
/// be finite and > 0; otherwise the input is returned unchanged.
pub fn densify_geodesic(coords: &[[f64; 2]], max_step_m: f64) -> Vec<[f64; 2]> {
    if coords.len() < 2 || !max_step_m.is_finite() || max_step_m <= 0.0 {
        return coords.to_vec();
    }
    let mut out = Vec::with_capacity(coords.len());
    out.push(coords[0]);
    for w in coords.windows(2) {
        let a = w[0];
        let b = w[1];
        let d = haversine_m(a[0], a[1], b[0], b[1]);
        if d <= max_step_m {
            out.push(b);
            continue;
        }
        let n = (d / max_step_m).ceil() as usize;
        let bearing = bearing_deg(a[0], a[1], b[0], b[1]);
        for i in 1..n {
            let dist = d * (i as f64) / (n as f64);
            out.push(destination_point(a[0], a[1], bearing, dist));
        }
        out.push(b);
    }
    out
}

/// Densify along rhumb (loxodrome) segments so consecutive vertices are
/// ≤ `max_step_m` apart (rhumb distance). Research helper.
pub fn densify_rhumb(coords: &[[f64; 2]], max_step_m: f64) -> Vec<[f64; 2]> {
    if coords.len() < 2 || !max_step_m.is_finite() || max_step_m <= 0.0 {
        return coords.to_vec();
    }
    let mut out = Vec::with_capacity(coords.len());
    out.push(coords[0]);
    for w in coords.windows(2) {
        let a = w[0];
        let b = w[1];
        let d = rhumb_distance_m(a[0], a[1], b[0], b[1]);
        if d <= max_step_m {
            out.push(b);
            continue;
        }
        let n = (d / max_step_m).ceil() as usize;
        let bearing = rhumb_bearing_deg(a[0], a[1], b[0], b[1]);
        for i in 1..n {
            let dist = d * (i as f64) / (n as f64);
            out.push(rhumb_destination(a[0], a[1], bearing, dist));
        }
        out.push(b);
    }
    out
}

/// Axis-aligned bbox of a geodesic-densified polyline.
///
/// Endpoint-only AABBs can miss great-circle arcs that bulge in latitude.
/// Densify first (≤ `max_step_m`), then take `coords_aabb`. Returns `None`
/// for empty input.
pub fn corridor_aabb_geodesic(coords: &[[f64; 2]], max_step_m: f64) -> Option<Aabb> {
    let dense = densify_geodesic(coords, max_step_m);
    coords_aabb(&dense)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn short_segment_unchanged() {
        let c = [[0.0, 0.0], [0.001, 0.0]];
        let out = densify_geodesic(&c, 10_000.0);
        assert_eq!(out.len(), 2);
    }

    #[test]
    fn long_equator_splits() {
        // ~111 km → with 20 km max should insert several points.
        let c = [[0.0, 0.0], [1.0, 0.0]];
        let out = densify_geodesic(&c, 20_000.0);
        assert!(out.len() > 2, "len={}", out.len());
        assert_eq!(out.first().unwrap(), &[0.0, 0.0]);
        assert_eq!(out.last().unwrap(), &[1.0, 0.0]);
        for w in out.windows(2) {
            let d = haversine_m(w[0][0], w[0][1], w[1][0], w[1][1]);
            assert!(d <= 20_000.0 + 1.0, "d={d}");
        }
    }

    #[test]
    fn rhumb_east_splits() {
        let c = [[0.0, 45.0], [2.0, 45.0]];
        let out = densify_rhumb(&c, 30_000.0);
        assert!(out.len() > 2, "len={}", out.len());
        assert_eq!(out.first().unwrap(), &[0.0, 45.0]);
        assert_eq!(out.last().unwrap(), &[2.0, 45.0]);
        for w in out.windows(2) {
            let d = rhumb_distance_m(w[0][0], w[0][1], w[1][0], w[1][1]);
            assert!(d <= 30_000.0 + 1.0, "d={d}");
        }
    }

    #[test]
    fn corridor_aabb_covers_mid_arc() {
        // Constant-latitude E–W chord: GC bulges poleward (north of 60°N).
        let c = [[-10.0, 60.0], [10.0, 60.0]];
        let endpoints = coords_aabb(&c).unwrap();
        let corridor = corridor_aabb_geodesic(&c, 5_000.0).unwrap();
        assert!(corridor.min_y <= endpoints.min_y + 1e-9);
        assert!(corridor.max_y >= endpoints.max_y - 1e-9);
        assert!(
            corridor.max_y > endpoints.max_y + 1e-4,
            "expected GC poleward bulge: corridor.max_y={} endpoints.max_y={}",
            corridor.max_y,
            endpoints.max_y
        );
    }
}
