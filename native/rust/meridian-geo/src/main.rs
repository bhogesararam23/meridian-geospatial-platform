//! CLI for meridian-geo kernels.
//!
//! ```text
//! meridian-geo haversine --lon1 … --lat1 … --lon2 … --lat2 …
//! meridian-geo haversine-batch   # JSON array of [lon1,lat1,lon2,lat2] on stdin
//! ```

use meridian_geo::{haversine_batch_m, haversine_m, Digraph};
use std::env;
use std::io::{self, Read};
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut args = env::args().skip(1);
    match args.next().as_deref() {
        Some("haversine") => cmd_haversine(args),
        Some("haversine-batch") => cmd_haversine_batch(),
        Some("dijkstra") => cmd_dijkstra(),
        Some("version") => {
            println!("meridian-geo {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        _ => {
            eprintln!(
                "usage: meridian-geo <haversine|haversine-batch|dijkstra|version>\n\
                 haversine --lon1 F --lat1 F --lon2 F --lat2 F\n\
                 haversine-batch < pairs.json\n\
                 dijkstra < {{\"nodes\":N,\"edges\":[[u,v,w],...],\"source\":S,\"target\":T}}"
            );
            ExitCode::from(2)
        }
    }
}

fn cmd_haversine(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    while let Some(a) = args.next() {
        let v = args.next();
        match (a.as_str(), v) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            _ => {
                eprintln!("bad haversine args");
                return ExitCode::from(2);
            }
        }
    }
    match (lon1, lat1, lon2, lat2) {
        (Some(a), Some(b), Some(c), Some(d)) => {
            println!("{:.9}", haversine_m(a, b, c, d));
            ExitCode::SUCCESS
        }
        _ => {
            eprintln!("haversine requires --lon1 --lat1 --lon2 --lat2");
            ExitCode::from(2)
        }
    }
}

fn cmd_haversine_batch() -> ExitCode {
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let pairs: Vec<[f64; 4]> = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(1);
        }
    };
    let out = haversine_batch_m(&pairs);
    match serde_json::to_string(&out) {
        Ok(s) => {
            println!("{s}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("encode: {e}");
            ExitCode::from(1)
        }
    }
}

fn cmd_dijkstra() -> ExitCode {
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(1);
        }
    };
    let nodes = match v.get("nodes").and_then(|x| x.as_u64()) {
        Some(n) => n as usize,
        None => {
            eprintln!("missing nodes");
            return ExitCode::from(2);
        }
    };
    let source = match v.get("source").and_then(|x| x.as_u64()) {
        Some(n) => n as usize,
        None => {
            eprintln!("missing source");
            return ExitCode::from(2);
        }
    };
    let target = match v.get("target").and_then(|x| x.as_u64()) {
        Some(n) => n as usize,
        None => {
            eprintln!("missing target");
            return ExitCode::from(2);
        }
    };
    let edges_v = match v.get("edges").and_then(|x| x.as_array()) {
        Some(a) => a,
        None => {
            eprintln!("missing edges");
            return ExitCode::from(2);
        }
    };
    let mut edges = Vec::with_capacity(edges_v.len());
    for e in edges_v {
        let arr = match e.as_array() {
            Some(a) if a.len() == 3 => a,
            _ => {
                eprintln!("edge must be [u,v,w]");
                return ExitCode::from(2);
            }
        };
        let u = arr[0].as_u64().unwrap_or(u64::MAX) as usize;
        let vtx = arr[1].as_u64().unwrap_or(u64::MAX) as usize;
        let w = arr[2].as_f64().unwrap_or(f64::NAN);
        edges.push((u, vtx, w));
    }
    let g = Digraph::from_edges(nodes, &edges);
    match g.shortest_path(source, target) {
        Some((cost, path)) => {
            let out = serde_json::json!({
                "ok": true,
                "cost": cost,
                "path": path,
            });
            println!("{out}");
            ExitCode::SUCCESS
        }
        None => {
            println!("{{\"ok\":false,\"error\":\"unreachable\"}}");
            ExitCode::SUCCESS
        }
    }
}
