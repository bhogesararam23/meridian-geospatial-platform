//! Bilinear resampling for regular elevation / raster windows.
//!
//! Research kernel — production COG windows stay on GDAL/rasterio.
//! Source grid is row-major `height * width` samples; output is a
//! `out_h * out_w` grid spanning the same normalized [0,1]×[0,1]
//! domain (sample centres at ((c+0.5)/w, (r+0.5)/h)).

/// Bilinear resample of a dense f64 grid.
///
/// `src` length must be `src_h * src_w`. Non-finite source values
/// poison neighbouring outputs (NaN). Empty dims panic.
pub fn bilinear(
    src: &[f64],
    src_h: usize,
    src_w: usize,
    out_h: usize,
    out_w: usize,
) -> Vec<f64> {
    assert!(src_h > 0 && src_w > 0 && out_h > 0 && out_w > 0);
    assert_eq!(src.len(), src_h * src_w);
    let mut out = vec![0.0_f64; out_h * out_w];
    for or in 0..out_h {
        let fy = (or as f64 + 0.5) * (src_h as f64) / (out_h as f64) - 0.5;
        let y0 = fy.floor() as isize;
        let y1 = y0 + 1;
        let ty = fy - y0 as f64;
        for oc in 0..out_w {
            let fx = (oc as f64 + 0.5) * (src_w as f64) / (out_w as f64) - 0.5;
            let x0 = fx.floor() as isize;
            let x1 = x0 + 1;
            let tx = fx - x0 as f64;
            let v00 = sample(src, src_h, src_w, y0, x0);
            let v10 = sample(src, src_h, src_w, y0, x1);
            let v01 = sample(src, src_h, src_w, y1, x0);
            let v11 = sample(src, src_h, src_w, y1, x1);
            if !(v00.is_finite() && v10.is_finite() && v01.is_finite() && v11.is_finite()) {
                out[or * out_w + oc] = f64::NAN;
                continue;
            }
            let a = v00 * (1.0 - tx) + v10 * tx;
            let b = v01 * (1.0 - tx) + v11 * tx;
            out[or * out_w + oc] = a * (1.0 - ty) + b * ty;
        }
    }
    out
}

fn sample(src: &[f64], h: usize, w: usize, r: isize, c: isize) -> f64 {
    let rr = r.clamp(0, (h as isize) - 1) as usize;
    let cc = c.clamp(0, (w as isize) - 1) as usize;
    src[rr * w + cc]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn identity_on_same_size() {
        let src = vec![1.0, 2.0, 3.0, 4.0];
        let out = bilinear(&src, 2, 2, 2, 2);
        for (a, b) in src.iter().zip(out.iter()) {
            assert!((a - b).abs() < 1e-12, "{a} vs {b}");
        }
    }

    #[test]
    fn upsample_ramp() {
        // 2x2 ramp → 3x3; centre should be mean of all four ≈ 2.5
        let src = vec![1.0, 2.0, 3.0, 4.0];
        let out = bilinear(&src, 2, 2, 3, 3);
        assert_eq!(out.len(), 9);
        assert!((out[4] - 2.5).abs() < 1e-9, "centre={}", out[4]);
    }
}
