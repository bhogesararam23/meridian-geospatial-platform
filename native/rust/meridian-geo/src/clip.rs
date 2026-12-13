//! Axis-aligned bounding-box clipping for open polylines.
//!
//! Liang–Barsky per segment; adjacent in-box segments are merged.
//! Not a topology-preserving polygon clip — Shapely/GEOS remains
//! authoritative for tile `clip_to_tile` polygons.

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Aabb {
    pub min_x: f64,
    pub min_y: f64,
    pub max_x: f64,
    pub max_y: f64,
}

impl Aabb {
    pub fn new(min_x: f64, min_y: f64, max_x: f64, max_y: f64) -> Self {
        Self {
            min_x: min_x.min(max_x),
            min_y: min_y.min(max_y),
            max_x: min_x.max(max_x),
            max_y: min_y.max(max_y),
        }
    }

    pub fn contains(&self, x: f64, y: f64) -> bool {
        x >= self.min_x && x <= self.max_x && y >= self.min_y && y <= self.max_y
    }

    /// Inclusive axis-aligned overlap (edges touching counts as overlap).
    pub fn intersects(&self, other: &Aabb) -> bool {
        self.min_x <= other.max_x
            && self.max_x >= other.min_x
            && self.min_y <= other.max_y
            && self.max_y >= other.min_y
    }
}

/// Clip segment `a`→`b` to `box`. Returns `None` when fully outside.
pub fn clip_segment(a: (f64, f64), b: (f64, f64), bb: Aabb) -> Option<((f64, f64), (f64, f64))> {
    let (mut x0, mut y0) = a;
    let (mut x1, mut y1) = b;
    let dx = x1 - x0;
    let dy = y1 - y0;
    let mut t0 = 0.0_f64;
    let mut t1 = 1.0_f64;

    let clip = |p: f64, q: f64, t0: &mut f64, t1: &mut f64| -> bool {
        if p == 0.0 {
            return q >= 0.0;
        }
        let r = q / p;
        if p < 0.0 {
            if r > *t1 {
                return false;
            }
            if r > *t0 {
                *t0 = r;
            }
        } else {
            if r < *t0 {
                return false;
            }
            if r < *t1 {
                *t1 = r;
            }
        }
        true
    };

    if !clip(-dx, x0 - bb.min_x, &mut t0, &mut t1) {
        return None;
    }
    if !clip(dx, bb.max_x - x0, &mut t0, &mut t1) {
        return None;
    }
    if !clip(-dy, y0 - bb.min_y, &mut t0, &mut t1) {
        return None;
    }
    if !clip(dy, bb.max_y - y0, &mut t0, &mut t1) {
        return None;
    }

    if t1 < 1.0 {
        x1 = x0 + t1 * dx;
        y1 = y0 + t1 * dy;
    }
    if t0 > 0.0 {
        x0 += t0 * dx;
        y0 += t0 * dy;
    }
    Some(((x0, y0), (x1, y1)))
}

/// Clip an open polyline; returns zero or more polylines (each ≥2 points).
pub fn clip_polyline(points: &[(f64, f64)], bb: Aabb) -> Vec<Vec<(f64, f64)>> {
    if points.len() < 2 {
        return Vec::new();
    }
    let mut out: Vec<Vec<(f64, f64)>> = Vec::new();
    let mut cur: Vec<(f64, f64)> = Vec::new();
    for w in points.windows(2) {
        let Some((p0, p1)) = clip_segment(w[0], w[1], bb) else {
            if cur.len() >= 2 {
                out.push(std::mem::take(&mut cur));
            } else {
                cur.clear();
            }
            continue;
        };
        if cur.is_empty() {
            cur.push(p0);
            cur.push(p1);
        } else {
            let last = *cur.last().unwrap();
            let same = (last.0 - p0.0).abs() < 1e-12 && (last.1 - p0.1).abs() < 1e-12;
            if same {
                cur.push(p1);
            } else {
                if cur.len() >= 2 {
                    out.push(std::mem::take(&mut cur));
                } else {
                    cur.clear();
                }
                cur.push(p0);
                cur.push(p1);
            }
        }
    }
    if cur.len() >= 2 {
        out.push(cur);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fully_inside_unchanged() {
        let bb = Aabb::new(0.0, 0.0, 10.0, 10.0);
        let seg = clip_segment((1.0, 1.0), (2.0, 2.0), bb).unwrap();
        assert_eq!(seg, ((1.0, 1.0), (2.0, 2.0)));
    }

    #[test]
    fn fully_outside_none() {
        let bb = Aabb::new(0.0, 0.0, 1.0, 1.0);
        assert!(clip_segment((2.0, 2.0), (3.0, 3.0), bb).is_none());
    }

    #[test]
    fn clips_crossing() {
        let bb = Aabb::new(0.0, 0.0, 1.0, 1.0);
        let ((x0, y0), (x1, y1)) = clip_segment((-1.0, 0.5), (2.0, 0.5), bb).unwrap();
        assert!((x0 - 0.0).abs() < 1e-9 && (y0 - 0.5).abs() < 1e-9);
        assert!((x1 - 1.0).abs() < 1e-9 && (y1 - 0.5).abs() < 1e-9);
    }

    #[test]
    fn polyline_splits_outside_gap() {
        let bb = Aabb::new(0.0, 0.0, 1.0, 1.0);
        // Inside, jump outside, inside again → two pieces.
        let pts = [(0.2, 0.2), (0.8, 0.2), (5.0, 5.0), (0.2, 0.8), (0.8, 0.8)];
        let parts = clip_polyline(&pts, bb);
        assert_eq!(parts.len(), 2);
        assert!(parts[0].len() >= 2);
        assert!(parts[1].len() >= 2);
    }
}
