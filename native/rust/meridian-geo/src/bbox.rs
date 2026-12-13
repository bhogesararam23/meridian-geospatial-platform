//! Axis-aligned point-in-bbox filters (planar lon/lat degrees).
//!
//! Used for cheap prefilters before heavier spatial predicates.
//! Does not handle antimeridian wrap — callers must normalize or split.

use crate::clip::Aabb;

/// True when `(lon, lat)` lies inside `bb` (inclusive edges).
pub fn point_in_aabb(lon: f64, lat: f64, bb: Aabb) -> bool {
    bb.contains(lon, lat)
}

/// Filter indices of points inside `bb`.
pub fn filter_points_in_aabb(points: &[(f64, f64)], bb: Aabb) -> Vec<usize> {
    points
        .iter()
        .enumerate()
        .filter(|(_, p)| bb.contains(p.0, p.1))
        .map(|(i, _)| i)
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn edges_inclusive() {
        let bb = Aabb::new(-1.0, -1.0, 1.0, 1.0);
        assert!(point_in_aabb(1.0, 0.0, bb));
        assert!(point_in_aabb(-1.0, -1.0, bb));
        assert!(!point_in_aabb(1.0001, 0.0, bb));
    }

    #[test]
    fn filter_indices() {
        let bb = Aabb::new(0.0, 0.0, 1.0, 1.0);
        let pts = [(0.5, 0.5), (2.0, 2.0), (0.1, 0.9)];
        assert_eq!(filter_points_in_aabb(&pts, bb), vec![0, 2]);
    }
}
