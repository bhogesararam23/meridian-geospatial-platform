//! Normalised-difference kernels matching `meridian.raster.indices`.
//!
//! NDVI/NDWI style: `(a - b) / (a + b)` with NODATA when either input is
//! NODATA, either reflectance is negative, or `(a + b) <= 0`.

pub const NODATA: f32 = -9999.0;

/// In-place-friendly batch: writes `out[i]` for each pair.
pub fn normalised_difference(a: &[f32], b: &[f32], out: &mut [f32]) {
    assert_eq!(a.len(), b.len());
    assert_eq!(a.len(), out.len());
    for i in 0..a.len() {
        let x = a[i];
        let y = b[i];
        if !x.is_finite() || !y.is_finite() || x == NODATA || y == NODATA || x < 0.0 || y < 0.0 {
            out[i] = NODATA;
            continue;
        }
        let denom = x + y;
        if denom <= 0.0 {
            out[i] = NODATA;
            continue;
        }
        out[i] = (x - y) / denom;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn vegetation_positive() {
        let a = [0.8_f32];
        let b = [0.2_f32];
        let mut out = [0.0];
        normalised_difference(&a, &b, &mut out);
        assert!((out[0] - 0.6).abs() < 1e-6);
    }

    #[test]
    fn nodata_on_negative() {
        let a = [0.1_f32];
        let b = [-0.05_f32];
        let mut out = [0.0];
        normalised_difference(&a, &b, &mut out);
        assert_eq!(out[0], NODATA);
    }

    #[test]
    fn nodata_on_zero_sum() {
        let a = [0.0_f32];
        let b = [0.0_f32];
        let mut out = [0.0];
        normalised_difference(&a, &b, &mut out);
        assert_eq!(out[0], NODATA);
    }
}
