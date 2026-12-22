//! Polygon ring helpers for MVT / geometry parity.

/// Even-odd point-in-ring (ray casting) with half-open vertex rule.
///
/// Treats the ring as a planar polygon in the ring's coordinate units
/// (lon/lat degrees or projected metres). Boundary points may return
/// either true or false depending on edge orientation — callers that
/// need an explicit Boundary result should add a separate on-edge test.
///
/// Exterior rings: odd crossings ⇒ inside. Does not handle holes; test
/// holes separately and XOR / subtract.
pub fn point_in_ring(x: f64, y: f64, ring: &[[f64; 2]]) -> bool {
    if ring.len() < 3 {
        return false;
    }
    let n = if ring.first() == ring.last() && ring.len() > 1 {
        ring.len() - 1
    } else {
        ring.len()
    };
    if n < 3 {
        return false;
    }
    let mut inside = false;
    let mut j = n - 1;
    for i in 0..n {
        let (xi, yi) = (ring[i][0], ring[i][1]);
        let (xj, yj) = (ring[j][0], ring[j][1]);
        // Half-open: cross only when the edge straddles y with the
        // upper vertex exclusive — avoids double-counting vertices.
        let crosses = ((yi > y) != (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
        if crosses {
            inside = !inside;
        }
        j = i;
    }
    inside
}

/// Winding-number (non-zero) point-in-ring.
///
/// Agrees with [`point_in_ring`] on simple rings; differs on
/// self-intersecting ones (e.g. pentagram centre). Planar coords only.
pub fn point_in_ring_winding(x: f64, y: f64, ring: &[[f64; 2]]) -> bool {
    if ring.len() < 3 {
        return false;
    }
    let n = if ring.first() == ring.last() && ring.len() > 1 {
        ring.len() - 1
    } else {
        ring.len()
    };
    if n < 3 {
        return false;
    }
    let mut wn: i32 = 0;
    let mut j = n - 1;
    for i in 0..n {
        let (xi, yi) = (ring[i][0], ring[i][1]);
        let (xj, yj) = (ring[j][0], ring[j][1]);
        if yi <= y {
            if yj > y && is_left(xj, yj, xi, yi, x, y) > 0.0 {
                wn += 1;
            }
        } else if yj <= y && is_left(xj, yj, xi, yi, x, y) < 0.0 {
            wn -= 1;
        }
        j = i;
    }
    wn != 0
}

fn is_left(x0: f64, y0: f64, x1: f64, y1: f64, x: f64, y: f64) -> f64 {
    (x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)
}

/// Even-odd point-in-polygon with optional holes.
///
/// Inside the exterior and outside every hole ⇒ true. Hole rings are
/// assumed valid (contained, non-overlapping) and are not validated.
pub fn point_in_polygon(x: f64, y: f64, exterior: &[[f64; 2]], holes: &[&[[f64; 2]]]) -> bool {
    if !point_in_ring(x, y, exterior) {
        return false;
    }
    for h in holes {
        if point_in_ring(x, y, h) {
            return false;
        }
    }
    true
}

/// Squared distance from point `p` to segment `a`→`b` (planar coords).
fn dist2_point_segment(px: f64, py: f64, ax: f64, ay: f64, bx: f64, by: f64) -> f64 {
    let dx = bx - ax;
    let dy = by - ay;
    let l2 = dx * dx + dy * dy;
    let t = if l2 == 0.0 {
        0.0
    } else {
        ((px - ax) * dx + (py - ay) * dy) / l2
    };
    let t = t.clamp(0.0, 1.0);
    let qx = ax + t * dx;
    let qy = ay + t * dy;
    let ex = px - qx;
    let ey = py - qy;
    ex * ex + ey * ey
}

/// True when `(x,y)` lies within `eps` (coordinate units) of any ring edge.
///
/// Callers that need an explicit Boundary class for PIP should check this
/// before even-odd / winding. Planar coordinates only.
pub fn point_on_ring_edge(x: f64, y: f64, ring: &[[f64; 2]], eps: f64) -> bool {
    if ring.len() < 2 || !eps.is_finite() || eps < 0.0 {
        return false;
    }
    let n = if ring.first() == ring.last() && ring.len() > 1 {
        ring.len() - 1
    } else {
        ring.len()
    };
    if n < 2 {
        return false;
    }
    let eps2 = eps * eps;
    for i in 0..n {
        let j = (i + 1) % n;
        let d2 = dist2_point_segment(x, y, ring[i][0], ring[i][1], ring[j][0], ring[j][1]);
        if d2 <= eps2 {
            return true;
        }
    }
    false
}

/// PIP classification: `"boundary"` | `"inside"` | `"outside"`.
///
/// Boundary uses [`point_on_ring_edge`] on the exterior and every hole
/// (eps in coordinate units). Inside = even-odd exterior and not in any hole.
pub fn point_in_polygon_class(
    x: f64,
    y: f64,
    exterior: &[[f64; 2]],
    holes: &[&[[f64; 2]]],
    eps: f64,
) -> &'static str {
    if point_on_ring_edge(x, y, exterior, eps) {
        return "boundary";
    }
    for h in holes {
        if point_on_ring_edge(x, y, h, eps) {
            return "boundary";
        }
    }
    if point_in_polygon(x, y, exterior, holes) {
        "inside"
    } else {
        "outside"
    }
}

/// Signed area via shoelace (positive = counter-clockwise for y-up).
pub fn signed_area(ring: &[[f64; 2]]) -> f64 {
    if ring.len() < 3 {
        return 0.0;
    }
    let n = if ring.first() == ring.last() && ring.len() > 1 {
        ring.len() - 1
    } else {
        ring.len()
    };
    let mut a = 0.0;
    for i in 0..n {
        let j = (i + 1) % n;
        a += ring[i][0] * ring[j][1] - ring[j][0] * ring[i][1];
    }
    a / 2.0
}

/// Flip MVT y-down coordinates to y-up: `y' = extent - y`.
pub fn flip_y(ring: &[[f64; 2]], extent: f64) -> Vec<[f64; 2]> {
    ring.iter().map(|p| [p[0], extent - p[1]]).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unit_square_ccw_positive_y_up() {
        let ring = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]];
        assert!(signed_area(&ring) > 0.0);
    }

    #[test]
    fn point_in_unit_square() {
        let ring = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]];
        assert!(point_in_ring(0.5, 0.5, &ring));
        assert!(!point_in_ring(1.5, 0.5, &ring));
        assert!(!point_in_ring(-0.1, 0.5, &ring));
    }

    #[test]
    fn winding_agrees_on_simple_square() {
        let ring = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]];
        for (x, y) in [(0.5, 0.5), (1.5, 0.5), (-0.1, 0.5), (0.25, 0.75)] {
            assert_eq!(
                point_in_ring(x, y, &ring),
                point_in_ring_winding(x, y, &ring),
                "at ({x},{y})"
            );
        }
    }

    #[test]
    fn polygon_with_hole() {
        let exterior = [
            [0.0, 0.0],
            [10.0, 0.0],
            [10.0, 10.0],
            [0.0, 10.0],
            [0.0, 0.0],
        ];
        let hole = [[4.0, 4.0], [6.0, 4.0], [6.0, 6.0], [4.0, 6.0], [4.0, 4.0]];
        let holes: [&[[f64; 2]]; 1] = [&hole];
        assert!(point_in_polygon(1.0, 1.0, &exterior, &holes));
        assert!(!point_in_polygon(5.0, 5.0, &exterior, &holes));
        assert!(!point_in_polygon(20.0, 20.0, &exterior, &holes));
    }

    #[test]
    fn on_edge_detects_mid_edge() {
        let ring = [
            [0.0, 0.0],
            [10.0, 0.0],
            [10.0, 10.0],
            [0.0, 10.0],
            [0.0, 0.0],
        ];
        assert!(point_on_ring_edge(5.0, 0.0, &ring, 1e-9));
        assert!(!point_on_ring_edge(5.0, 5.0, &ring, 1e-9));
    }

    #[test]
    fn class_boundary_vs_inside() {
        let exterior = [
            [0.0, 0.0],
            [10.0, 0.0],
            [10.0, 10.0],
            [0.0, 10.0],
            [0.0, 0.0],
        ];
        let holes: &[&[[f64; 2]]] = &[];
        assert_eq!(
            point_in_polygon_class(5.0, 0.0, &exterior, holes, 1e-9),
            "boundary"
        );
        assert_eq!(
            point_in_polygon_class(5.0, 5.0, &exterior, holes, 1e-9),
            "inside"
        );
        assert_eq!(
            point_in_polygon_class(20.0, 20.0, &exterior, holes, 1e-9),
            "outside"
        );
    }

    #[test]
    fn flip_y_preserves_abs_area() {
        let ring = [
            [10.0, 20.0],
            [50.0, 20.0],
            [50.0, 60.0],
            [10.0, 60.0],
            [10.0, 20.0],
        ];
        let flipped = flip_y(&ring, 4096.0);
        assert!((signed_area(&ring).abs() - signed_area(&flipped).abs()).abs() < 1e-9);
    }
}
