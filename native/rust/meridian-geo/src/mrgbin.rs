//! Compact edge-graph binary (`MRGBIN01`) for offline Rust routing.
//!
//! Layout (little-endian):
//! - magic `MRGBIN01` (8 bytes)
//! - `u32` node_count
//! - `u32` edge_count
//! - repeated edge records:
//!   - `u64` id
//!   - `u32` from, `u32` to
//!   - `f64` length_m
//!   - `u8` oneway (0=no, 1=forward, 2=reverse)
//!   - 3 pad bytes
//!   - 8-byte NUL-padded ASCII road_class
//!   - `f64` maxspeed_kmh (NaN if none)

use crate::edge_route::{Edge, EdgeGraph, Oneway};
use std::fs::File;
use std::io::{Read, Write};
use std::path::Path;

pub const MAGIC: &[u8; 8] = b"MRGBIN01";
pub const EDGE_RECORD_SIZE: usize = 8 + 4 + 4 + 8 + 1 + 3 + 8 + 8;

#[derive(Debug)]
pub enum MrgbinError {
    Io(std::io::Error),
    Format(&'static str),
}

impl From<std::io::Error> for MrgbinError {
    fn from(e: std::io::Error) -> Self {
        MrgbinError::Io(e)
    }
}

impl std::fmt::Display for MrgbinError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            MrgbinError::Io(e) => write!(f, "io: {e}"),
            MrgbinError::Format(m) => write!(f, "format: {m}"),
        }
    }
}

fn read_u32(buf: &[u8], off: &mut usize) -> Result<u32, MrgbinError> {
    if *off + 4 > buf.len() {
        return Err(MrgbinError::Format("truncated u32"));
    }
    let v = u32::from_le_bytes(buf[*off..*off + 4].try_into().unwrap());
    *off += 4;
    Ok(v)
}

fn read_u64(buf: &[u8], off: &mut usize) -> Result<u64, MrgbinError> {
    if *off + 8 > buf.len() {
        return Err(MrgbinError::Format("truncated u64"));
    }
    let v = u64::from_le_bytes(buf[*off..*off + 8].try_into().unwrap());
    *off += 8;
    Ok(v)
}

fn read_f64(buf: &[u8], off: &mut usize) -> Result<f64, MrgbinError> {
    if *off + 8 > buf.len() {
        return Err(MrgbinError::Format("truncated f64"));
    }
    let v = f64::from_le_bytes(buf[*off..*off + 8].try_into().unwrap());
    *off += 8;
    Ok(v)
}

pub fn load_graph(path: &Path) -> Result<EdgeGraph, MrgbinError> {
    let mut f = File::open(path)?;
    let mut buf = Vec::new();
    f.read_to_end(&mut buf)?;
    parse_graph(&buf)
}

pub fn parse_graph(buf: &[u8]) -> Result<EdgeGraph, MrgbinError> {
    if buf.len() < 16 {
        return Err(MrgbinError::Format("header too short"));
    }
    if &buf[0..8] != MAGIC {
        return Err(MrgbinError::Format("bad magic"));
    }
    let mut off = 8;
    let node_count = read_u32(buf, &mut off)? as usize;
    let edge_count = read_u32(buf, &mut off)? as usize;
    let need = 16 + edge_count * EDGE_RECORD_SIZE;
    if buf.len() < need {
        return Err(MrgbinError::Format("truncated edge table"));
    }
    let mut edges = Vec::with_capacity(edge_count);
    // Intern road_class strings — DE graphs reuse a handful of codes.
    let mut class_intern: std::collections::HashMap<[u8; 8], String> =
        std::collections::HashMap::new();
    for _ in 0..edge_count {
        let id = read_u64(buf, &mut off)?;
        let from = read_u32(buf, &mut off)? as usize;
        let to = read_u32(buf, &mut off)? as usize;
        let length_m = read_f64(buf, &mut off)?;
        let ow = buf[off];
        off += 1;
        off += 3; // pad
        let mut rc_key = [0u8; 8];
        rc_key.copy_from_slice(&buf[off..off + 8]);
        off += 8;
        let road_class = class_intern
            .entry(rc_key)
            .or_insert_with(|| {
                let end = rc_key.iter().position(|&b| b == 0).unwrap_or(8);
                let s = String::from_utf8_lossy(&rc_key[..end]).into_owned();
                if s.is_empty() {
                    "S1400".into()
                } else {
                    s
                }
            })
            .clone();
        let maxspeed = read_f64(buf, &mut off)?;
        let oneway = match ow {
            1 => Oneway::Forward,
            2 => Oneway::Reverse,
            _ => Oneway::No,
        };
        edges.push(Edge {
            id,
            from,
            to,
            length_m,
            oneway,
            road_class,
            maxspeed_kmh: if maxspeed.is_nan() {
                None
            } else {
                Some(maxspeed)
            },
        });
    }
    Ok(EdgeGraph::from_edges(node_count, edges))
}

pub fn write_graph(path: &Path, node_count: u32, edges: &[Edge]) -> Result<(), MrgbinError> {
    let mut f = File::create(path)?;
    f.write_all(MAGIC)?;
    f.write_all(&node_count.to_le_bytes())?;
    f.write_all(&(edges.len() as u32).to_le_bytes())?;
    for e in edges {
        f.write_all(&e.id.to_le_bytes())?;
        f.write_all(&(e.from as u32).to_le_bytes())?;
        f.write_all(&(e.to as u32).to_le_bytes())?;
        f.write_all(&e.length_m.to_le_bytes())?;
        let ow: u8 = match e.oneway {
            Oneway::No => 0,
            Oneway::Forward => 1,
            Oneway::Reverse => 2,
        };
        f.write_all(&[ow, 0, 0, 0])?;
        let mut rc = [0u8; 8];
        let bytes = e.road_class.as_bytes();
        let n = bytes.len().min(8);
        rc[..n].copy_from_slice(&bytes[..n]);
        f.write_all(&rc)?;
        let ms = e.maxspeed_kmh.unwrap_or(f64::NAN);
        f.write_all(&ms.to_le_bytes())?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::edge_route::Edge;

    #[test]
    fn roundtrip_two_edges() {
        let edges = vec![
            Edge::bidirectional(10, 0, 1, 100.0),
            Edge::bidirectional(11, 1, 2, 50.0),
        ];
        let dir = std::env::temp_dir();
        let path = dir.join("meridian_mrgbin_test.bin");
        write_graph(&path, 3, &edges).unwrap();
        let g = load_graph(&path).unwrap();
        assert_eq!(g.edges.len(), 2);
        assert_eq!(g.edges[0].id, 10);
        assert_eq!(g.edges[0].from, 0);
        assert_eq!(g.edges[0].to, 1);
        assert_eq!(g.edges[1].from, 1);
        assert_eq!(g.edges[1].to, 2);
        assert!((g.edges[0].length_m - 100.0).abs() < 1e-12);
        assert!((g.edges[1].length_m - 50.0).abs() < 1e-12);
        let (c, path_ids) = g.route(0, 0.5, 1, 0.5).unwrap();
        assert_eq!(path_ids, vec![10, 11]);
        // half of 100 + half of 50
        assert!((c - 75.0).abs() < 1e-9, "cost={c}");
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn reject_bad_magic_and_truncated() {
        assert!(matches!(
            parse_graph(b"NOPE"),
            Err(MrgbinError::Format(_))
        ));
        let mut ok = Vec::from(*MAGIC);
        ok.extend_from_slice(&3u32.to_le_bytes());
        ok.extend_from_slice(&1u32.to_le_bytes());
        // claim one edge but supply no records
        assert!(matches!(
            parse_graph(&ok),
            Err(MrgbinError::Format(_))
        ));
    }

    #[test]
    fn roundtrip_line_of_64_edges() {
        let n = 65usize;
        let mut edges = Vec::with_capacity(n - 1);
        for i in 0..n - 1 {
            edges.push(Edge::bidirectional(i as u64 + 1, i, i + 1, 10.0 + i as f64));
        }
        let dir = std::env::temp_dir();
        let path = dir.join("meridian_mrgbin_line64.bin");
        write_graph(&path, n as u32, &edges).unwrap();
        let g = load_graph(&path).unwrap();
        assert_eq!(g.edges.len(), n - 1);
        let (c, path_ids) = g.route(0, 0.0, n - 2, 1.0).unwrap();
        assert_eq!(path_ids.len(), n - 1);
        let expect: f64 = edges.iter().map(|e| e.length_m).sum();
        assert!((c - expect).abs() < 1e-6, "cost={c} expect={expect}");
        let _ = std::fs::remove_file(&path);
    }
}
