//! Horn 3×3 slope (degrees) for a dense elevation grid.
//!
//! Parity target: `meridian.raster.terrain.compute_block(..., kind="slope")`
//! for finite elevations (no nodata). Edges remain NODATA.

pub const NODATA: f32 = -9999.0;

fn horn_grads(
    elev: &[f64],
    _h: usize,
    w: usize,
    r: usize,
    c: usize,
    csx: f64,
    csy: f64,
) -> Option<(f64, f64)> {
    let z = |dr: isize, dc: isize| {
        let rr = (r as isize + dr) as usize;
        let cc = (c as isize + dc) as usize;
        elev[rr * w + cc]
    };
    for dr in -1isize..=1 {
        for dc in -1isize..=1 {
            if !z(dr, dc).is_finite() {
                return None;
            }
        }
    }
    let dzdx = ((z(-1, 1) + 2.0 * z(0, 1) + z(1, 1))
        - (z(-1, -1) + 2.0 * z(0, -1) + z(1, -1)))
        / (8.0 * csx);
    let dzdy = ((z(1, -1) + 2.0 * z(1, 0) + z(1, 1))
        - (z(-1, -1) + 2.0 * z(-1, 0) + z(-1, 1)))
        / (8.0 * csy);
    Some((dzdx, dzdy))
}

/// Compute slope degrees for an `h×w` row-major elevation grid.
/// `csx`/`csy` are cell sizes in the same units as elevation.
pub fn slope_deg(elev: &[f64], h: usize, w: usize, csx: f64, csy: f64) -> Vec<f32> {
    assert_eq!(elev.len(), h.saturating_mul(w));
    let mut out = vec![NODATA; h * w];
    if h < 3 || w < 3 || !(csx.is_finite() && csy.is_finite()) || csx == 0.0 || csy == 0.0 {
        return out;
    }
    for r in 1..h - 1 {
        for c in 1..w - 1 {
            if let Some((dzdx, dzdy)) = horn_grads(elev, h, w, r, c, csx, csy) {
                out[r * w + c] = (dzdx.hypot(dzdy)).atan().to_degrees() as f32;
            }
        }
    }
    out
}

/// Aspect degrees (0..360 clockwise from north, downslope) for a dense grid.
pub fn aspect_deg(elev: &[f64], h: usize, w: usize, csx: f64, csy: f64) -> Vec<f32> {
    assert_eq!(elev.len(), h.saturating_mul(w));
    let mut out = vec![NODATA; h * w];
    if h < 3 || w < 3 || !(csx.is_finite() && csy.is_finite()) || csx == 0.0 || csy == 0.0 {
        return out;
    }
    for r in 1..h - 1 {
        for c in 1..w - 1 {
            if let Some((dzdx, dzdy)) = horn_grads(elev, h, w, r, c, csx, csy) {
                let a = ((-dzdx).atan2(dzdy).to_degrees() + 360.0) % 360.0;
                out[r * w + c] = a as f32;
            }
        }
    }
    out
}

/// Hillshade 0..1 (azimuth/altitude degrees, clockwise from north).
pub fn hillshade(
    elev: &[f64],
    h: usize,
    w: usize,
    csx: f64,
    csy: f64,
    azimuth_deg: f64,
    altitude_deg: f64,
) -> Vec<f32> {
    assert_eq!(elev.len(), h.saturating_mul(w));
    let mut out = vec![NODATA; h * w];
    if h < 3 || w < 3 || !(csx.is_finite() && csy.is_finite()) || csx == 0.0 || csy == 0.0 {
        return out;
    }
    let alt = altitude_deg.to_radians();
    let az = azimuth_deg.to_radians();
    for r in 1..h - 1 {
        for c in 1..w - 1 {
            if let Some((dzdx, dzdy)) = horn_grads(elev, h, w, r, c, csx, csy) {
                let slope = (dzdx.hypot(dzdy)).atan();
                let aspect = (-dzdx).atan2(dzdy);
                let hs = alt.sin() * slope.cos() + alt.cos() * slope.sin() * (az - aspect).cos();
                out[r * w + c] = hs.clamp(0.0, 1.0) as f32;
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn flat_grid_zero_slope() {
        let elev = vec![10.0_f64; 5 * 5];
        let out = slope_deg(&elev, 5, 5, 1.0, 1.0);
        for r in 1..4 {
            for c in 1..4 {
                assert!((out[r * 5 + c]).abs() < 1e-5, "{} {}", r, c);
            }
        }
        assert_eq!(out[0], NODATA);
    }
}
