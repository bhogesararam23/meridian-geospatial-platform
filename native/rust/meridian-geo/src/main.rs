//! CLI for meridian-geo kernels.
//!
//! ```text
//! meridian-geo haversine --lon1 … --lat1 … --lon2 … --lat2 …
//! meridian-geo haversine-batch   # JSON array of [lon1,lat1,lon2,lat2] on stdin
//! ```

use meridian_geo::{haversine_batch_m, haversine_m};
use std::env;
use std::io::{self, Read};
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut args = env::args().skip(1);
    match args.next().as_deref() {
        Some("haversine") => cmd_haversine(args),
        Some("haversine-batch") => cmd_haversine_batch(),
        Some("version") => {
            println!("meridian-geo {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        _ => {
            eprintln!(
                "usage: meridian-geo <haversine|haversine-batch|version>\n\
                 haversine --lon1 F --lat1 F --lon2 F --lat2 F\n\
                 haversine-batch < pairs.json"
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
