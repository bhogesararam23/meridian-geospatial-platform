//! Douglas–Peucker polyline simplification (planar).
//!
//! Parity target: Shapely `LineString.simplify(tol, preserve_topology=False)`
//! for open polylines (not rings). Topology-preserving polygon simplify is
//! out of scope — tile path uses Shapely preserve_topology=True for polygons.

/// Perpendicular distance from point `p` to segment `a`→`b`.
fn perp_dist(p: (f64, f64), a: (f64, f64), b: (f64, f64)) -> f64 {
    let (px, py) = p;
    let (ax, ay) = a;
    let (bx, by) = b;
    let dx = bx - ax;
    let dy = by - ay;
    if dx == 0.0 && dy == 0.0 {
        return (px - ax).hypot(py - ay);
    }
    // Absolute cross-product / length.
    ((dx * (ay - py) - dy * (ax - px)).abs()) / (dx.hypot(dy))
}

/// Douglas–Peucker: keep endpoints; recursively keep the farthest vertex
/// when its distance to the segment exceeds `tol`.
pub fn simplify_rdp(points: &[(f64, f64)], tol: f64) -> Vec<(f64, f64)> {
    if points.len() < 3 || !(tol.is_finite()) || tol < 0.0 {
        return points.to_vec();
    }
    let mut keep = vec![false; points.len()];
    keep[0] = true;
    keep[points.len() - 1] = true;
    rdp_mark(points, 0, points.len() - 1, tol, &mut keep);
    points
        .iter()
        .enumerate()
        .filter(|(i, _)| keep[*i])
        .map(|(_, p)| *p)
        .collect()
}

fn rdp_mark(pts: &[(f64, f64)], i0: usize, i1: usize, tol: f64, keep: &mut [bool]) {
    if i1 <= i0 + 1 {
        return;
    }
    let a = pts[i0];
    let b = pts[i1];
    let mut max_d = -1.0_f64;
    let mut max_i = i0;
    for (offset, &pt) in pts[(i0 + 1)..i1].iter().enumerate() {
        let i = i0 + 1 + offset;
        let d = perp_dist(pt, a, b);
        if d > max_d {
            max_d = d;
            max_i = i;
        }
    }
    if max_d > tol {
        keep[max_i] = true;
        rdp_mark(pts, i0, max_i, tol, keep);
        rdp_mark(pts, max_i, i1, tol, keep);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn short_polyline_unchanged() {
        let pts = [(0.0, 0.0), (1.0, 0.0)];
        assert_eq!(simplify_rdp(&pts, 0.1), pts.to_vec());
    }

    #[test]
    fn drops_colinear_midpoint() {
        let pts = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)];
        let out = simplify_rdp(&pts, 0.01);
        assert_eq!(out, vec![(0.0, 0.0), (2.0, 0.0)]);
    }

    #[test]
    fn keeps_spike_above_tol() {
        let pts = [(0.0, 0.0), (1.0, 1.0), (2.0, 0.0)];
        let out = simplify_rdp(&pts, 0.1);
        assert_eq!(out.len(), 3);
        let out2 = simplify_rdp(&pts, 2.0);
        assert_eq!(out2, vec![(0.0, 0.0), (2.0, 0.0)]);
    }
}
