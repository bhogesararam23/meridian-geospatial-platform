//! Base32 geohash encode/decode (lon/lat degrees).
//!
//! Research kernel for hierarchical cell identifiers. Meridian hybrid IDs
//! are unchanged — this does not replace coverage XYZ cells.

const BASE32: &[u8] = b"0123456789bcdefghjkmnpqrstuvwxyz";

/// Encode `(lon, lat)` to a geohash of `precision` characters (1..=12).
pub fn encode(lon: f64, lat: f64, precision: usize) -> Result<String, &'static str> {
    if !(1..=12).contains(&precision) {
        return Err("precision must be 1..=12");
    }
    if !(-180.0..=180.0).contains(&lon) || !(-90.0..=90.0).contains(&lat) {
        return Err("lon/lat out of range");
    }
    let mut lat_int = (-90.0_f64, 90.0_f64);
    let mut lon_int = (-180.0_f64, 180.0_f64);
    let mut hash = String::with_capacity(precision);
    let mut bit = 0u8;
    let mut ch = 0u8;
    let mut even = true;
    while hash.len() < precision {
        if even {
            let mid = (lon_int.0 + lon_int.1) / 2.0;
            if lon >= mid {
                ch |= 1 << (4 - bit);
                lon_int.0 = mid;
            } else {
                lon_int.1 = mid;
            }
        } else {
            let mid = (lat_int.0 + lat_int.1) / 2.0;
            if lat >= mid {
                ch |= 1 << (4 - bit);
                lat_int.0 = mid;
            } else {
                lat_int.1 = mid;
            }
        }
        even = !even;
        if bit < 4 {
            bit += 1;
        } else {
            hash.push(BASE32[ch as usize] as char);
            bit = 0;
            ch = 0;
        }
    }
    Ok(hash)
}

/// Decode geohash to `(lon, lat)` center and error half-widths.
pub fn decode(hash: &str) -> Result<(f64, f64, f64, f64), &'static str> {
    if hash.is_empty() || hash.len() > 12 {
        return Err("hash length must be 1..=12");
    }
    let mut lat_int = (-90.0_f64, 90.0_f64);
    let mut lon_int = (-180.0_f64, 180.0_f64);
    let mut even = true;
    for c in hash.chars() {
        let cd = BASE32
            .iter()
            .position(|&b| b == c as u8)
            .ok_or("invalid geohash character")? as u8;
        for mask in [16u8, 8, 4, 2, 1] {
            if even {
                let mid = (lon_int.0 + lon_int.1) / 2.0;
                if cd & mask != 0 {
                    lon_int.0 = mid;
                } else {
                    lon_int.1 = mid;
                }
            } else {
                let mid = (lat_int.0 + lat_int.1) / 2.0;
                if cd & mask != 0 {
                    lat_int.0 = mid;
                } else {
                    lat_int.1 = mid;
                }
            }
            even = !even;
        }
    }
    let lat = (lat_int.0 + lat_int.1) / 2.0;
    let lon = (lon_int.0 + lon_int.1) / 2.0;
    Ok((
        lon,
        lat,
        (lon_int.1 - lon_int.0) / 2.0,
        (lat_int.1 - lat_int.0) / 2.0,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wikipedia_munkholm_known() {
        // Wikipedia Geohash example: (57.64911, 10.40744) → u4pruydqqvj
        let h = encode(10.40744, 57.64911, 11).unwrap();
        assert_eq!(h, "u4pruydqqvj");
        let (lon, lat, elon, elat) = decode(&h).unwrap();
        assert!((lon - 10.40744).abs() <= elon + 1e-9);
        assert!((lat - 57.64911).abs() <= elat + 1e-9);
    }

    #[test]
    fn wellington_southern_hemisphere() {
        let h = encode(174.766, -41.283, 6).unwrap();
        assert_eq!(h, "rbsm0u");
        let (lon, lat, elon, elat) = decode(&h).unwrap();
        assert!((lon - 174.766).abs() <= elon + 1e-6);
        assert!((lat + 41.283).abs() <= elat + 1e-6);
    }

    #[test]
    fn roundtrip_zurich() {
        let h = encode(8.54, 47.37, 8).unwrap();
        let (lon, lat, elon, elat) = decode(&h).unwrap();
        assert!((lon - 8.54).abs() <= elon + 1e-9);
        assert!((lat - 47.37).abs() <= elat + 1e-9);
        assert_eq!(encode(lon, lat, 8).unwrap(), h);
    }
}
