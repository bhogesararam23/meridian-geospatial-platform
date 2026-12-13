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

/// Axis-aligned bounding box of a coordinate list (inclusive edges).
///
/// Returns `None` for an empty list. Does not unwrap antimeridian —
/// longitudes are used as given.
pub fn coords_aabb(points: &[[f64; 2]]) -> Option<Aabb> {
    let mut iter = points.iter();
    let first = iter.next()?;
    let mut min_x = first[0];
    let mut min_y = first[1];
    let mut max_x = first[0];
    let mut max_y = first[1];
    for p in iter {
        min_x = min_x.min(p[0]);
        min_y = min_y.min(p[1]);
        max_x = max_x.max(p[0]);
        max_y = max_y.max(p[1]);
    }
    Some(Aabb::new(min_x, min_y, max_x, max_y))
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

    #[test]
    fn coords_aabb_empty_none() {
        assert!(coords_aabb(&[]).is_none());
    }

    #[test]
    fn coords_aabb_span() {
        let bb = coords_aabb(&[[1.0, 2.0], [-3.0, 4.0], [0.0, -1.0]]).unwrap();
        assert_eq!(bb.min_x, -3.0);
        assert_eq!(bb.min_y, -1.0);
        assert_eq!(bb.max_x, 1.0);
        assert_eq!(bb.max_y, 4.0);
    }
}
