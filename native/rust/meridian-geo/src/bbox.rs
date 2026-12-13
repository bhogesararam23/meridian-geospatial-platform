//! Axis-aligned point-in-bbox filters (planar lon/lat degrees) and
//! haversine radius filters.
//!
//! Used for cheap prefilters before heavier spatial predicates.
//! AABB helpers do not handle antimeridian wrap — callers must normalize
//! or split. Radius filter uses mean-sphere haversine (`EARTH_RADIUS_M`).

use crate::clip::Aabb;
use crate::haversine_m;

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

/// Indices of points within `radius_m` of `(lon, lat)` (inclusive).
///
/// Uses mean-sphere haversine. Invalid / non-finite radius returns empty.
/// When `prefilter` is true, candidates are first restricted to
/// [`crate::radius_bbox`] (split for antimeridian) before the exact test.
pub fn filter_points_in_radius(
    points: &[(f64, f64)],
    lon: f64,
    lat: f64,
    radius_m: f64,
) -> Vec<usize> {
    filter_points_in_radius_ex(points, lon, lat, radius_m, false)
}

/// Like [`filter_points_in_radius`] with optional AABB prefilter.
pub fn filter_points_in_radius_ex(
    points: &[(f64, f64)],
    lon: f64,
    lat: f64,
    radius_m: f64,
    prefilter: bool,
) -> Vec<usize> {
    if !radius_m.is_finite() || radius_m < 0.0 {
        return Vec::new();
    }
    if prefilter && !points.is_empty() {
        let [w, s, e, n] = crate::radius_bbox(lon, lat, radius_m);
        let boxes = crate::split_antimeridian_bbox(w, s, e, n);
        let cand = filter_points_in_boxes(points, &boxes);
        return cand
            .into_iter()
            .filter(|&i| haversine_m(lon, lat, points[i].0, points[i].1) <= radius_m)
            .collect();
    }
    points
        .iter()
        .enumerate()
        .filter(|(_, p)| haversine_m(lon, lat, p.0, p.1) <= radius_m)
        .map(|(i, _)| i)
        .collect()
}

/// Indices of points inside any AABB in `boxes` (inclusive edges).
///
/// Order-preserving, de-duplicated. Intended for post-`split_antimeridian_bbox`
/// unions. Empty `boxes` → empty result.
pub fn filter_points_in_boxes(points: &[(f64, f64)], boxes: &[Aabb]) -> Vec<usize> {
    let mut seen = vec![false; points.len()];
    let mut out = Vec::new();
    for bb in boxes {
        for (i, p) in points.iter().enumerate() {
            if !seen[i] && bb.contains(p.0, p.1) {
                seen[i] = true;
                out.push(i);
            }
        }
    }
    out
}

/// True when `doc` overlaps any AABB in `boxes` (inclusive edges).
///
/// Mirrors `meridian.search.bboxutil.overlaps_any`. Empty `boxes` → false.
pub fn overlaps_any(doc: Aabb, boxes: &[Aabb]) -> bool {
    boxes.iter().any(|b| doc.intersects(b))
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
    fn radius_filter_equator() {
        let pts = [(0.0, 0.0), (1.0, 0.0), (0.01, 0.0)];
        // 0.01° ≈ 1.1 km at equator
        let hit = filter_points_in_radius(&pts, 0.0, 0.0, 2_000.0);
        assert_eq!(hit, vec![0, 2]);
        let fast = filter_points_in_radius_ex(&pts, 0.0, 0.0, 2_000.0, true);
        assert_eq!(hit, fast);
    }

    #[test]
    fn boxes_union_across_antimeridian() {
        let pts = [(175.0, 0.0), (-175.0, 0.0), (0.0, 0.0)];
        let boxes = [
            Aabb::new(170.0, -10.0, 180.0, 10.0),
            Aabb::new(-180.0, -10.0, -170.0, 10.0),
        ];
        assert_eq!(filter_points_in_boxes(&pts, &boxes), vec![0, 1]);
    }

    #[test]
    fn overlaps_any_touching_edges() {
        let doc = Aabb::new(0.0, 0.0, 1.0, 1.0);
        let boxes = [Aabb::new(1.0, 0.5, 2.0, 2.0)];
        assert!(overlaps_any(doc, &boxes));
        let miss = [Aabb::new(1.1, 0.5, 2.0, 2.0)];
        assert!(!overlaps_any(doc, &miss));
        assert!(!overlaps_any(doc, &[]));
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
