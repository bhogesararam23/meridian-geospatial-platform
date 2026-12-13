//! Dense-grid scalar statistics (research; COG path stays GDAL/numpy).

/// Min / max / mean / count of finite samples. NaN/Inf ignored.
pub fn finite_minmax_mean(values: &[f64]) -> Option<(f64, f64, f64, usize)> {
    let mut n = 0usize;
    let mut min = f64::INFINITY;
    let mut max = f64::NEG_INFINITY;
    let mut sum = 0.0;
    for &v in values {
        if !v.is_finite() {
            continue;
        }
        n += 1;
        if v < min {
            min = v;
        }
        if v > max {
            max = v;
        }
        sum += v;
    }
    if n == 0 {
        None
    } else {
        Some((min, max, sum / n as f64, n))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn skips_nan() {
        let (mn, mx, mean, n) = finite_minmax_mean(&[1.0, f64::NAN, 3.0, 5.0]).unwrap();
        assert_eq!(n, 3);
        assert!((mn - 1.0).abs() < 1e-12);
        assert!((mx - 5.0).abs() < 1e-12);
        assert!((mean - 3.0).abs() < 1e-12);
    }

    #[test]
    fn empty_is_none() {
        assert!(finite_minmax_mean(&[]).is_none());
        assert!(finite_minmax_mean(&[f64::NAN]).is_none());
    }
}
