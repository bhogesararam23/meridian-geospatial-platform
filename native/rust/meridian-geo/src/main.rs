//! CLI for meridian-geo kernels.
//!
//! ```text
//! meridian-geo haversine --lon1 … --lat1 … --lon2 … --lat2 …
//! meridian-geo haversine-batch   # JSON array of [lon1,lat1,lon2,lat2] on stdin
//! ```

use meridian_geo::{
    degree_stats, haversine_batch_m, haversine_m, mrgbin, parse_restriction_sidecar,
    strongly_connected_components, undirected_components, Digraph, Edge, EdgeGraph, Objective,
    Oneway,
};
use std::env;
use std::io::{self, Read};
use std::path::PathBuf;
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut args = env::args().skip(1);
    match args.next().as_deref() {
        Some("haversine") => cmd_haversine(args),
        Some("haversine-batch") => cmd_haversine_batch(),
        Some("dijkstra") => cmd_dijkstra(),
        Some("bench-haversine") => cmd_bench_haversine(args),
        Some("bench-dijkstra") => cmd_bench_dijkstra(args),
        Some("bench-alt-mrgbin") => cmd_bench_alt_mrgbin(args),
        Some("bench-edge-alt-mrgbin") => cmd_bench_edge_alt_mrgbin(args),
        Some("write-alt-mrgbin") => cmd_write_alt_mrgbin(args),
        Some("bench-mvt") => cmd_bench_mvt(args),
        Some("edge-route") => cmd_edge_route(),
        Some("edge-route-bin") => cmd_edge_route_bin(args),
        Some("edge-route-bin-server") => cmd_edge_route_bin_server(args),
        Some("encode-mvt-demo") => cmd_encode_mvt_demo(args),
        Some("encode-mvt-layers") => cmd_encode_mvt_layers(),
        Some("graph-connectivity") => cmd_graph_connectivity(args),
        Some("graph-degrees") => cmd_graph_degrees(args),
        Some("bench-ndvi") => cmd_bench_ndvi(args),
        Some("bench-simplify-rdp") => cmd_bench_simplify_rdp(args),
        Some("normalize-name") => cmd_normalize_name(args),
        Some("ring-area") => cmd_ring_area(),
        Some("spherical-ring-area") => cmd_spherical_ring_area(),
        Some("densify-geodesic") => cmd_densify_geodesic(args),
        Some("densify-rhumb") => cmd_densify_rhumb(args),
        Some("corridor-aabb") => cmd_corridor_aabb(args),
        Some("flip-y") => cmd_flip_y(args),
        Some("tile-xy") => cmd_tile_xy(args),
        Some("tile-bounds") => cmd_tile_bounds(args),
        Some("aggregate-cells") => cmd_aggregate_cells(args),
        Some("coarsen-cells") => cmd_coarsen_cells(),
        Some("simplify-rdp") => cmd_simplify_rdp(args),
        Some("clip-polyline") => cmd_clip_polyline(args),
        Some("bearing") => cmd_bearing(args),
        Some("final-bearing") => cmd_final_bearing(args),
        Some("destination") => cmd_destination(args),
        Some("rhumb-destination") => cmd_rhumb_destination(args),
        Some("rhumb-bearing") => cmd_rhumb_bearing(args),
        Some("rhumb-distance") => cmd_rhumb_distance(args),
        Some("midpoint") => cmd_midpoint(args),
        Some("radius-bbox") => cmd_radius_bbox(args),
        Some("expand-bbox") => cmd_expand_bbox(args),
        Some("polyline-length") => cmd_polyline_length(args),
        Some("cross-track") => cmd_cross_track(args),
        Some("interpolate-geodesic") => cmd_interpolate_geodesic(args),
        Some("interpolate-rhumb") => cmd_interpolate_rhumb(args),
        Some("point-in-ring") => cmd_point_in_ring(args),
        Some("point-in-polygon") => cmd_point_in_polygon(args),
        Some("point-on-edge") => cmd_point_on_edge(args),
        Some("filter-bbox") => cmd_filter_bbox(args),
        Some("filter-radius") => cmd_filter_radius(args),
        Some("filter-boxes") => cmd_filter_boxes(),
        Some("overlaps-any") => cmd_overlaps_any(),
        Some("coords-aabb") => cmd_coords_aabb(),
        Some("geohash-encode") => cmd_geohash_encode(args),
        Some("geohash-decode") => cmd_geohash_decode(args),
        Some("split-bbox") => cmd_split_bbox(args),
        Some("normalize-lon") => cmd_normalize_lon(args),
        Some("terrain-slope") => cmd_terrain_slope(args),
        Some("terrain-aspect") => cmd_terrain_aspect(args),
        Some("terrain-hillshade") => cmd_terrain_hillshade(args),
        Some("resample-bilinear") => cmd_resample_bilinear(args),
        Some("grid-stats") => cmd_grid_stats(),
        Some("engine-batch") => cmd_engine_batch(),
        Some("ch-parity") => cmd_ch_parity(),
        Some("version") => {
            println!("meridian-geo {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        _ => {
            eprintln!(
                "usage: meridian-geo <haversine|haversine-batch|dijkstra|bench-haversine|bench-dijkstra|bench-mvt|version>\n\
                 haversine --lon1 F --lat1 F --lon2 F --lat2 F\n\
                 haversine-batch < pairs.json\n\
                 dijkstra < {{\"nodes\":N,\"edges\":[[u,v,w],...],\"source\":S,\"target\":T}}\n\
                 bench-haversine --n N\n\
                 bench-dijkstra --side N\n\
                 bench-alt-mrgbin --graph g.mrgbin [--landmarks N] [--pairs N]\n\
                 bench-edge-alt-mrgbin --graph g.mrgbin [--landmarks N] [--pairs N]\n\
                 write-alt-mrgbin --graph g.mrgbin --out t.mralt [--landmarks N]\n\
                 bench-mvt --features N --encodes N\n\
                 edge-route < graph.json\n\
                 edge-route-bin --graph g.mrgbin --query q.json\n\
                 edge-route-bin-server --graph g.mrgbin [--landmarks N|--alt-table t.mralt]\n\
                 encode-mvt-demo --features N > tile.mvt\n\
                 encode-mvt-layers < layers.json > tile.mvt\n\
                 graph-connectivity --graph g.mrgbin\n\
                 bench-ndvi --n N --iters N\n\
                 normalize-name --text STR\n\
                 ring-area < [[x,y],...]\n\
                 flip-y --extent N < [[x,y],...]\n\
                 tile-xy --lon F --lat F --zoom N\n\
                 simplify-rdp --tol F < [[x,y],...]\n\
                 bench-simplify-rdp --points N --iters N --tol F\n\
                 clip-polyline --minx F --miny F --maxx F --maxy F < [[x,y],...]\n\
                 bearing --lon1 F --lat1 F --lon2 F --lat2 F\n\
                 destination --lon F --lat F --bearing F --distance-m F\n\
                 midpoint --lon1 F --lat1 F --lon2 F --lat2 F\n\
                 radius-bbox --lon F --lat F --radius-m F\n\
                 polyline-length [--routing] < [[lon,lat],...]\n\
                 cross-track --lon-a F --lat-a F --lon-b F --lat-b F --lon-p F --lat-p F\n\
                 interpolate-geodesic --lon1 F --lat1 F --lon2 F --lat2 F --fraction F\n\
                 point-in-ring --x F --y F < [[x,y],...]\n\
                 point-in-polygon --x F --y F < {{\"exterior\":[[x,y],...],\"holes\":[[[x,y],...],...]}}\n\
                 filter-bbox --minx F --miny F --maxx F --maxy F < [[lon,lat],...]\n\
                 filter-radius --lon F --lat F --radius-m F < [[lon,lat],...]\n\
                 geohash-encode --lon F --lat F --precision N\n\
                 geohash-decode --hash STR\n\
                 split-bbox --minx F --miny F --maxx F --maxy F\n\
                 terrain-slope --h N --w N --csx F --csy F < [e00,e01,...]\n\
                 terrain-aspect --h N --w N --csx F --csy F < [e00,e01,...]\n\
                 terrain-hillshade --h N --w N --csx F --csy F [--azimuth F --altitude F] < [..]\n\
                 resample-bilinear --h N --w N --out-h N --out-w N < [e00,...]\n\
                 grid-stats < [v0,v1,...]"
            );
            ExitCode::from(2)
        }
    }
}

fn read_elev_grid(
    mut args: impl Iterator<Item = String>,
    usage: &str,
) -> Result<(usize, usize, f64, f64, Vec<f64>), ExitCode> {
    let mut h = None;
    let mut w = None;
    let mut csx = 1.0_f64;
    let mut csy = 1.0_f64;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--h", Some(v)) => h = v.parse().ok(),
            ("--w", Some(v)) => w = v.parse().ok(),
            ("--csx", Some(v)) => csx = v.parse().unwrap_or(csx),
            ("--csy", Some(v)) => csy = v.parse().unwrap_or(csy),
            _ => {
                eprintln!("{usage}");
                return Err(ExitCode::from(2));
            }
        }
    }
    let (Some(h), Some(w)) = (h, w) else {
        eprintln!("{usage}");
        return Err(ExitCode::from(2));
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return Err(ExitCode::from(1));
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return Err(ExitCode::from(2));
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected flat elevation array");
            return Err(ExitCode::from(2));
        }
    };
    if arr.len() != h * w {
        eprintln!("expected {} values, got {}", h * w, arr.len());
        return Err(ExitCode::from(2));
    }
    let elev: Vec<f64> = arr.iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect();
    Ok((h, w, csx, csy, elev))
}

fn cmd_terrain_slope(args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::terrain_slope_deg;
    let usage = "usage: terrain-slope --h N --w N --csx F --csy F < [..]";
    let (h, w, csx, csy, elev) = match read_elev_grid(args, usage) {
        Ok(v) => v,
        Err(c) => return c,
    };
    let out = terrain_slope_deg(&elev, h, w, csx, csy);
    println!("{}", serde_json::json!({"slope_deg": out, "h": h, "w": w}));
    ExitCode::SUCCESS
}

fn cmd_terrain_aspect(args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::terrain_aspect_deg;
    let usage = "usage: terrain-aspect --h N --w N --csx F --csy F < [..]";
    let (h, w, csx, csy, elev) = match read_elev_grid(args, usage) {
        Ok(v) => v,
        Err(c) => return c,
    };
    let out = terrain_aspect_deg(&elev, h, w, csx, csy);
    println!("{}", serde_json::json!({"aspect_deg": out, "h": h, "w": w}));
    ExitCode::SUCCESS
}

fn cmd_terrain_hillshade(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::terrain_hillshade;

    let mut h = None;
    let mut w = None;
    let mut csx = 1.0_f64;
    let mut csy = 1.0_f64;
    let mut azimuth = 315.0_f64;
    let mut altitude = 45.0_f64;
    let usage =
        "usage: terrain-hillshade --h N --w N --csx F --csy F [--azimuth F --altitude F] < [..]";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--h", Some(v)) => h = v.parse().ok(),
            ("--w", Some(v)) => w = v.parse().ok(),
            ("--csx", Some(v)) => csx = v.parse().unwrap_or(csx),
            ("--csy", Some(v)) => csy = v.parse().unwrap_or(csy),
            ("--azimuth", Some(v)) => azimuth = v.parse().unwrap_or(azimuth),
            ("--altitude", Some(v)) => altitude = v.parse().unwrap_or(altitude),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(h), Some(w)) = (h, w) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) if a.len() == h * w => a,
        _ => {
            eprintln!("expected flat elevation array of length {}", h * w);
            return ExitCode::from(2);
        }
    };
    let elev: Vec<f64> = arr.iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect();
    let out = terrain_hillshade(&elev, h, w, csx, csy, azimuth, altitude);
    println!(
        "{}",
        serde_json::json!({
            "hillshade": out, "h": h, "w": w,
            "azimuth": azimuth, "altitude": altitude
        })
    );
    ExitCode::SUCCESS
}

fn cmd_grid_stats() -> ExitCode {
    use meridian_geo::finite_minmax_mean;

    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match raw.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected flat number array");
            return ExitCode::from(2);
        }
    };
    let vals: Vec<f64> = arr
        .iter()
        .map(|x| {
            if x.is_null() {
                f64::NAN
            } else {
                x.as_f64().unwrap_or(f64::NAN)
            }
        })
        .collect();
    match finite_minmax_mean(&vals) {
        Some((mn, mx, mean, n)) => {
            println!(
                "{}",
                serde_json::json!({
                    "min": mn, "max": mx, "mean": mean, "count": n
                })
            );
            ExitCode::SUCCESS
        }
        None => {
            println!("{}", serde_json::json!({"count": 0}));
            ExitCode::SUCCESS
        }
    }
}

fn cmd_resample_bilinear(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::resample_bilinear;

    let mut h = None;
    let mut w = None;
    let mut out_h = None;
    let mut out_w = None;
    let usage = "usage: resample-bilinear --h N --w N --out-h N --out-w N < [..]";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--h", Some(v)) => h = v.parse().ok(),
            ("--w", Some(v)) => w = v.parse().ok(),
            ("--out-h", Some(v)) => out_h = v.parse().ok(),
            ("--out-w", Some(v)) => out_w = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(h), Some(w), Some(out_h), Some(out_w)) = (h, w, out_h, out_w) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) if a.len() == h * w => a,
        _ => {
            eprintln!("expected flat array of length {}", h * w);
            return ExitCode::from(2);
        }
    };
    let elev: Vec<f64> = arr.iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect();
    let out = resample_bilinear(&elev, h, w, out_h, out_w);
    println!(
        "{}",
        serde_json::json!({"values": out, "h": out_h, "w": out_w})
    );
    ExitCode::SUCCESS
}

fn cmd_split_bbox(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::split_antimeridian_bbox;

    let mut minx = None;
    let mut miny = None;
    let mut maxx = None;
    let mut maxy = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--minx", Some(v)) => minx = v.parse().ok(),
            ("--miny", Some(v)) => miny = v.parse().ok(),
            ("--maxx", Some(v)) => maxx = v.parse().ok(),
            ("--maxy", Some(v)) => maxy = v.parse().ok(),
            _ => {
                eprintln!("usage: split-bbox --minx F --miny F --maxx F --maxy F");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(minx), Some(miny), Some(maxx), Some(maxy)) = (minx, miny, maxx, maxy) else {
        eprintln!("usage: split-bbox --minx F --miny F --maxx F --maxy F");
        return ExitCode::from(2);
    };
    let parts = split_antimeridian_bbox(minx, miny, maxx, maxy);
    let json: Vec<_> = parts
        .into_iter()
        .map(|b| {
            serde_json::json!({
                "min_lon": b.min_x, "min_lat": b.min_y,
                "max_lon": b.max_x, "max_lat": b.max_y,
            })
        })
        .collect();
    println!(
        "{}",
        serde_json::json!({"boxes": json, "count": json.len()})
    );
    ExitCode::SUCCESS
}

fn cmd_normalize_lon(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::normalize_lon;

    let mut lon = None;
    let usage = "usage: normalize-lon --lon F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let Some(lon) = lon else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    println!("{}", serde_json::json!({"lon": normalize_lon(lon)}));
    ExitCode::SUCCESS
}

fn cmd_geohash_encode(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::geohash_encode;

    let mut lon = None;
    let mut lat = None;
    let mut precision: usize = 8;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            ("--lat", Some(v)) => lat = v.parse().ok(),
            ("--precision", Some(v)) => precision = v.parse().unwrap_or(precision),
            _ => {
                eprintln!("usage: geohash-encode --lon F --lat F --precision N");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon), Some(lat)) = (lon, lat) else {
        eprintln!("usage: geohash-encode --lon F --lat F --precision N");
        return ExitCode::from(2);
    };
    match geohash_encode(lon, lat, precision) {
        Ok(h) => {
            println!(
                "{}",
                serde_json::json!({"geohash": h, "precision": precision})
            );
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::from(2)
        }
    }
}

fn cmd_geohash_decode(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::geohash_decode;

    let mut hash = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--hash", Some(v)) => hash = Some(v),
            _ => {
                eprintln!("usage: geohash-decode --hash STR");
                return ExitCode::from(2);
            }
        }
    }
    let Some(hash) = hash else {
        eprintln!("usage: geohash-decode --hash STR");
        return ExitCode::from(2);
    };
    match geohash_decode(&hash) {
        Ok((lon, lat, elon, elat)) => {
            println!(
                "{}",
                serde_json::json!({
                    "lon": lon, "lat": lat,
                    "lon_err": elon, "lat_err": elat,
                    "geohash": hash,
                })
            );
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::from(2)
        }
    }
}

fn cmd_filter_bbox(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::{filter_points_in_aabb, Aabb};

    let mut minx = None;
    let mut miny = None;
    let mut maxx = None;
    let mut maxy = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--minx", Some(v)) => minx = v.parse().ok(),
            ("--miny", Some(v)) => miny = v.parse().ok(),
            ("--maxx", Some(v)) => maxx = v.parse().ok(),
            ("--maxy", Some(v)) => maxy = v.parse().ok(),
            _ => {
                eprintln!(
                    "usage: filter-bbox --minx F --miny F --maxx F --maxy F < [[lon,lat],...]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let (Some(minx), Some(miny), Some(maxx), Some(maxy)) = (minx, miny, maxx, maxy) else {
        eprintln!("usage: filter-bbox --minx F --miny F --maxx F --maxy F < [[lon,lat],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[lon,lat],...]");
            return ExitCode::from(2);
        }
    };
    let mut pts = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        pts.push((
            p[0].as_f64().unwrap_or(f64::NAN),
            p[1].as_f64().unwrap_or(f64::NAN),
        ));
    }
    let idx = filter_points_in_aabb(&pts, Aabb::new(minx, miny, maxx, maxy));
    println!(
        "{}",
        serde_json::json!({"indices": idx, "count": idx.len()})
    );
    ExitCode::SUCCESS
}

fn cmd_filter_radius(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::filter_points_in_radius_ex;

    let mut lon = None;
    let mut lat = None;
    let mut radius_m = None;
    let mut prefilter = false;
    let usage = "usage: filter-radius --lon F --lat F --radius-m F [--prefilter] < [[lon,lat],...]";
    while let Some(a) = args.next() {
        if a.as_str() == "--prefilter" {
            prefilter = true;
            continue;
        }
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            ("--lat", Some(v)) => lat = v.parse().ok(),
            ("--radius-m", Some(v)) => radius_m = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon), Some(lat), Some(radius_m)) = (lon, lat, radius_m) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[lon,lat],...]");
            return ExitCode::from(2);
        }
    };
    let mut pts = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        pts.push((
            p[0].as_f64().unwrap_or(f64::NAN),
            p[1].as_f64().unwrap_or(f64::NAN),
        ));
    }
    let idx = filter_points_in_radius_ex(&pts, lon, lat, radius_m, prefilter);
    println!(
        "{}",
        serde_json::json!({
            "indices": idx, "count": idx.len(), "radius_m": radius_m,
            "prefilter": prefilter,
        })
    );
    ExitCode::SUCCESS
}

fn cmd_filter_boxes() -> ExitCode {
    use meridian_geo::{filter_points_in_boxes, Aabb};

    // stdin: {"points":[[lon,lat],...],"boxes":[[minx,miny,maxx,maxy],...]}
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let Some(parr) = v.get("points").and_then(|x| x.as_array()) else {
        eprintln!("usage: filter-boxes < {{\"points\":[[lon,lat],...],\"boxes\":[[minx,miny,maxx,maxy],...]}}");
        return ExitCode::from(2);
    };
    let Some(barr) = v.get("boxes").and_then(|x| x.as_array()) else {
        eprintln!("usage: filter-boxes < {{\"points\":[[lon,lat],...],\"boxes\":[[minx,miny,maxx,maxy],...]}}");
        return ExitCode::from(2);
    };
    let mut pts = Vec::with_capacity(parr.len());
    for pt in parr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        pts.push((
            p[0].as_f64().unwrap_or(f64::NAN),
            p[1].as_f64().unwrap_or(f64::NAN),
        ));
    }
    let mut boxes = Vec::with_capacity(barr.len());
    for b in barr {
        let a = match b.as_array() {
            Some(a) if a.len() >= 4 => a,
            _ => {
                eprintln!("bad box");
                return ExitCode::from(2);
            }
        };
        boxes.push(Aabb::new(
            a[0].as_f64().unwrap_or(f64::NAN),
            a[1].as_f64().unwrap_or(f64::NAN),
            a[2].as_f64().unwrap_or(f64::NAN),
            a[3].as_f64().unwrap_or(f64::NAN),
        ));
    }
    let idx = filter_points_in_boxes(&pts, &boxes);
    println!(
        "{}",
        serde_json::json!({"indices": idx, "count": idx.len()})
    );
    ExitCode::SUCCESS
}

fn cmd_overlaps_any() -> ExitCode {
    use meridian_geo::{overlaps_any, Aabb};

    // stdin: {"doc":[minx,miny,maxx,maxy],"boxes":[[minx,miny,maxx,maxy],...]}
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let Some(darr) = v.get("doc").and_then(|x| x.as_array()) else {
        eprintln!("usage: overlaps-any < {{\"doc\":[minx,miny,maxx,maxy],\"boxes\":[[...],...]}}");
        return ExitCode::from(2);
    };
    if darr.len() < 4 {
        eprintln!("bad doc bbox");
        return ExitCode::from(2);
    }
    let doc = Aabb::new(
        darr[0].as_f64().unwrap_or(f64::NAN),
        darr[1].as_f64().unwrap_or(f64::NAN),
        darr[2].as_f64().unwrap_or(f64::NAN),
        darr[3].as_f64().unwrap_or(f64::NAN),
    );
    let Some(barr) = v.get("boxes").and_then(|x| x.as_array()) else {
        eprintln!("usage: overlaps-any < {{\"doc\":[minx,miny,maxx,maxy],\"boxes\":[[...],...]}}");
        return ExitCode::from(2);
    };
    let mut boxes = Vec::with_capacity(barr.len());
    for b in barr {
        let a = match b.as_array() {
            Some(a) if a.len() >= 4 => a,
            _ => {
                eprintln!("bad box");
                return ExitCode::from(2);
            }
        };
        boxes.push(Aabb::new(
            a[0].as_f64().unwrap_or(f64::NAN),
            a[1].as_f64().unwrap_or(f64::NAN),
            a[2].as_f64().unwrap_or(f64::NAN),
            a[3].as_f64().unwrap_or(f64::NAN),
        ));
    }
    let hit = overlaps_any(doc, &boxes);
    println!("{}", serde_json::json!({"overlaps": hit}));
    ExitCode::SUCCESS
}

fn cmd_ch_parity() -> ExitCode {
    // stdin: {"adj":[[[v,w],...],...], "pairs":[[s,t],...], "order":[...]?}
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let adj_v = match v.get("adj").and_then(|x| x.as_array()) {
        Some(a) => a,
        None => {
            eprintln!(
                "usage: ch-parity < {{\"adj\":[...],\"pairs\":[[s,t],...],\"order\":[...]?}}"
            );
            return ExitCode::from(2);
        }
    };
    let mut adj: Vec<Vec<(usize, f64)>> = Vec::with_capacity(adj_v.len());
    for row in adj_v {
        let Some(arr) = row.as_array() else {
            eprintln!("adj row must be array");
            return ExitCode::from(2);
        };
        let mut out = Vec::new();
        for e in arr {
            let Some(pair) = e.as_array() else {
                eprintln!("edge must be [v,w]");
                return ExitCode::from(2);
            };
            if pair.len() < 2 {
                eprintln!("edge must be [v,w]");
                return ExitCode::from(2);
            }
            let v_node = pair[0].as_u64().unwrap_or(u64::MAX) as usize;
            let w = pair[1].as_f64().unwrap_or(f64::NAN);
            if !w.is_finite() {
                eprintln!("weight must be finite");
                return ExitCode::from(2);
            }
            out.push((v_node, w));
        }
        adj.push(out);
    }
    let pairs_v = match v.get("pairs").and_then(|x| x.as_array()) {
        Some(a) => a,
        None => {
            eprintln!("pairs required");
            return ExitCode::from(2);
        }
    };
    let mut pairs = Vec::new();
    for p in pairs_v {
        let Some(arr) = p.as_array() else {
            eprintln!("pair must be [s,t]");
            return ExitCode::from(2);
        };
        if arr.len() < 2 {
            eprintln!("pair must be [s,t]");
            return ExitCode::from(2);
        }
        pairs.push((
            arr[0].as_u64().unwrap_or(u64::MAX) as usize,
            arr[1].as_u64().unwrap_or(u64::MAX) as usize,
        ));
    }
    let order_owned: Option<Vec<usize>> = v.get("order").and_then(|o| {
        o.as_array().map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_u64().map(|n| n as usize))
                .collect()
        })
    });
    let report = meridian_geo::ch_parity_report(&adj, &pairs, order_owned.as_deref());
    match serde_json::to_string(&report) {
        Ok(s) => {
            println!("{s}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("encode: {e}");
            ExitCode::from(2)
        }
    }
}

fn cmd_engine_batch() -> ExitCode {
    use meridian_geo::engine;
    use meridian_geo::Aabb;

    // stdin: {"ops":[{"op":"distances","pairs":[[lon1,lat1,lon2,lat2],...]},
    //               {"op":"corridor_bbox","coords":[[lon,lat],...],"max_step_m":F},
    //               {"op":"filter_radius","points":[[lon,lat],...],"lon":F,"lat":F,"radius_m":F,"prefilter":bool},
    //               {"op":"overlaps","doc":[minx,miny,maxx,maxy],"boxes":[[...],...]}]}
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let Some(ops) = v.get("ops").and_then(|x| x.as_array()) else {
        eprintln!("usage: engine-batch < {{\"ops\":[...]}}");
        return ExitCode::from(2);
    };
    let mut results = Vec::new();
    for opv in ops {
        let op = opv.get("op").and_then(|x| x.as_str()).unwrap_or("");
        match op {
            "distances" => {
                let mut pairs = Vec::new();
                if let Some(arr) = opv.get("pairs").and_then(|x| x.as_array()) {
                    for p in arr {
                        if let Some(a) = p.as_array() {
                            if a.len() >= 4 {
                                pairs.push([
                                    a[0].as_f64().unwrap_or(f64::NAN),
                                    a[1].as_f64().unwrap_or(f64::NAN),
                                    a[2].as_f64().unwrap_or(f64::NAN),
                                    a[3].as_f64().unwrap_or(f64::NAN),
                                ]);
                            }
                        }
                    }
                }
                results.push(serde_json::json!({
                    "op": "distances",
                    "distances_m": engine::distances_m(&pairs),
                }));
            }
            "corridor_bbox" => {
                let max_step = opv
                    .get("max_step_m")
                    .and_then(|x| x.as_f64())
                    .unwrap_or(0.0);
                let mut coords = Vec::new();
                if let Some(arr) = opv.get("coords").and_then(|x| x.as_array()) {
                    for p in arr {
                        if let Some(a) = p.as_array() {
                            if a.len() >= 2 {
                                coords.push([
                                    a[0].as_f64().unwrap_or(f64::NAN),
                                    a[1].as_f64().unwrap_or(f64::NAN),
                                ]);
                            }
                        }
                    }
                }
                match engine::corridor_bbox(&coords, max_step) {
                    Some(bb) => results.push(serde_json::json!({
                        "op": "corridor_bbox",
                        "min_lon": bb.min_x, "min_lat": bb.min_y,
                        "max_lon": bb.max_x, "max_lat": bb.max_y,
                    })),
                    None => results.push(serde_json::json!({
                        "op": "corridor_bbox", "empty": true,
                    })),
                }
            }
            "filter_radius" => {
                let lon = opv.get("lon").and_then(|x| x.as_f64()).unwrap_or(0.0);
                let lat = opv.get("lat").and_then(|x| x.as_f64()).unwrap_or(0.0);
                let radius = opv.get("radius_m").and_then(|x| x.as_f64()).unwrap_or(0.0);
                let prefilter = opv
                    .get("prefilter")
                    .and_then(|x| x.as_bool())
                    .unwrap_or(false);
                let mut pts = Vec::new();
                if let Some(arr) = opv.get("points").and_then(|x| x.as_array()) {
                    for p in arr {
                        if let Some(a) = p.as_array() {
                            if a.len() >= 2 {
                                pts.push((
                                    a[0].as_f64().unwrap_or(f64::NAN),
                                    a[1].as_f64().unwrap_or(f64::NAN),
                                ));
                            }
                        }
                    }
                }
                let idx = engine::filter_radius(&pts, lon, lat, radius, prefilter);
                results.push(serde_json::json!({
                    "op": "filter_radius", "indices": idx, "count": idx.len(),
                }));
            }
            "overlaps" => {
                let darr = opv.get("doc").and_then(|x| x.as_array());
                let Some(darr) = darr else {
                    results.push(serde_json::json!({"op":"overlaps","error":"bad doc"}));
                    continue;
                };
                if darr.len() < 4 {
                    results.push(serde_json::json!({"op":"overlaps","error":"bad doc"}));
                    continue;
                }
                let doc = Aabb::new(
                    darr[0].as_f64().unwrap_or(f64::NAN),
                    darr[1].as_f64().unwrap_or(f64::NAN),
                    darr[2].as_f64().unwrap_or(f64::NAN),
                    darr[3].as_f64().unwrap_or(f64::NAN),
                );
                let mut boxes = Vec::new();
                if let Some(barr) = opv.get("boxes").and_then(|x| x.as_array()) {
                    for b in barr {
                        if let Some(a) = b.as_array() {
                            if a.len() >= 4 {
                                boxes.push(Aabb::new(
                                    a[0].as_f64().unwrap_or(f64::NAN),
                                    a[1].as_f64().unwrap_or(f64::NAN),
                                    a[2].as_f64().unwrap_or(f64::NAN),
                                    a[3].as_f64().unwrap_or(f64::NAN),
                                ));
                            }
                        }
                    }
                }
                results.push(serde_json::json!({
                    "op": "overlaps",
                    "overlaps": engine::doc_overlaps(doc, &boxes),
                }));
            }
            "ch_research" => {
                // Research-only toy CH — not production routing.
                let nodes = opv.get("nodes").and_then(|x| x.as_u64()).unwrap_or(0) as usize;
                let source = opv.get("source").and_then(|x| x.as_u64()).unwrap_or(0) as usize;
                let target = opv.get("target").and_then(|x| x.as_u64()).unwrap_or(0) as usize;
                let mut edges = Vec::new();
                if let Some(arr) = opv.get("edges").and_then(|x| x.as_array()) {
                    for e in arr {
                        if let Some(a) = e.as_array() {
                            if a.len() >= 3 {
                                edges.push((
                                    a[0].as_u64().unwrap_or(u64::MAX) as usize,
                                    a[1].as_u64().unwrap_or(u64::MAX) as usize,
                                    a[2].as_f64().unwrap_or(f64::NAN),
                                ));
                            }
                        }
                    }
                }
                let cost = engine::route_nodes_ch_research(nodes, &edges, source, target);
                results.push(serde_json::json!({
                    "op": "ch_research",
                    "cost": cost,
                    "research_only": true,
                }));
            }
            "validate_ring" => {
                let mut ring = Vec::new();
                if let Some(arr) = opv.get("ring").and_then(|x| x.as_array()) {
                    for p in arr {
                        if let Some(a) = p.as_array() {
                            if a.len() >= 2 {
                                ring.push([
                                    a[0].as_f64().unwrap_or(f64::NAN),
                                    a[1].as_f64().unwrap_or(f64::NAN),
                                ]);
                            }
                        }
                    }
                }
                let (ok, codes) = engine::validate_ring(&ring);
                results.push(serde_json::json!({
                    "op": "validate_ring",
                    "ok": ok,
                    "codes": codes,
                    "vertex_count": ring.len(),
                }));
            }
            "tile_xy" => {
                let lon = opv.get("lon").and_then(|x| x.as_f64()).unwrap_or(0.0);
                let lat = opv.get("lat").and_then(|x| x.as_f64()).unwrap_or(0.0);
                let z = opv.get("z").and_then(|x| x.as_u64()).unwrap_or(0) as u32;
                let (x, y) = engine::tile_xy(lon, lat, z);
                results.push(serde_json::json!({
                    "op": "tile_xy",
                    "z": z, "x": x, "y": y,
                }));
            }
            other => {
                results.push(serde_json::json!({
                    "op": other, "error": "unsupported op",
                }));
            }
        }
    }
    println!(
        "{}",
        serde_json::json!({"results": results, "count": results.len()})
    );
    ExitCode::SUCCESS
}

fn cmd_coords_aabb() -> ExitCode {
    use meridian_geo::coords_aabb;

    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: Vec<[f64; 2]> = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    match coords_aabb(&raw) {
        Some(bb) => {
            println!(
                "{}",
                serde_json::json!({
                    "min_lon": bb.min_x, "min_lat": bb.min_y,
                    "max_lon": bb.max_x, "max_lat": bb.max_y,
                    "count": raw.len(),
                })
            );
            ExitCode::SUCCESS
        }
        None => {
            println!("{}", serde_json::json!({"empty": true, "count": 0}));
            ExitCode::SUCCESS
        }
    }
}

fn cmd_final_bearing(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::final_bearing_deg;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    let usage = "usage: final-bearing --lon1 F --lat1 F --lon2 F --lat2 F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2)) = (lon1, lat1, lon2, lat2) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let b = final_bearing_deg(lon1, lat1, lon2, lat2);
    println!("{}", serde_json::json!({"bearing_deg": b}));
    ExitCode::SUCCESS
}

fn cmd_bearing(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::bearing_deg;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            _ => {
                eprintln!("usage: bearing --lon1 F --lat1 F --lon2 F --lat2 F");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2)) = (lon1, lat1, lon2, lat2) else {
        eprintln!("usage: bearing --lon1 F --lat1 F --lon2 F --lat2 F");
        return ExitCode::from(2);
    };
    let b = bearing_deg(lon1, lat1, lon2, lat2);
    println!("{}", serde_json::json!({"bearing_deg": b}));
    ExitCode::SUCCESS
}

fn cmd_destination(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::destination_point;

    let mut lon = None;
    let mut lat = None;
    let mut bearing = None;
    let mut distance_m = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            ("--lat", Some(v)) => lat = v.parse().ok(),
            ("--bearing", Some(v)) => bearing = v.parse().ok(),
            ("--distance-m", Some(v)) => distance_m = v.parse().ok(),
            _ => {
                eprintln!("usage: destination --lon F --lat F --bearing F --distance-m F");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon), Some(lat), Some(bearing), Some(distance_m)) = (lon, lat, bearing, distance_m)
    else {
        eprintln!("usage: destination --lon F --lat F --bearing F --distance-m F");
        return ExitCode::from(2);
    };
    let [olon, olat] = destination_point(lon, lat, bearing, distance_m);
    println!("{}", serde_json::json!({"lon": olon, "lat": olat}));
    ExitCode::SUCCESS
}

fn cmd_rhumb_destination(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::rhumb_destination;

    let mut lon = None;
    let mut lat = None;
    let mut bearing = None;
    let mut distance_m = None;
    let usage = "usage: rhumb-destination --lon F --lat F --bearing F --distance-m F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            ("--lat", Some(v)) => lat = v.parse().ok(),
            ("--bearing", Some(v)) => bearing = v.parse().ok(),
            ("--distance-m", Some(v)) => distance_m = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon), Some(lat), Some(bearing), Some(distance_m)) = (lon, lat, bearing, distance_m)
    else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let [olon, olat] = rhumb_destination(lon, lat, bearing, distance_m);
    println!("{}", serde_json::json!({"lon": olon, "lat": olat}));
    ExitCode::SUCCESS
}

fn cmd_rhumb_bearing(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::rhumb_bearing_deg;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    let usage = "usage: rhumb-bearing --lon1 F --lat1 F --lon2 F --lat2 F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2)) = (lon1, lat1, lon2, lat2) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let b = rhumb_bearing_deg(lon1, lat1, lon2, lat2);
    println!("{}", serde_json::json!({"bearing_deg": b}));
    ExitCode::SUCCESS
}

fn cmd_rhumb_distance(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::rhumb_distance_m;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    let usage = "usage: rhumb-distance --lon1 F --lat1 F --lon2 F --lat2 F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2)) = (lon1, lat1, lon2, lat2) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let d = rhumb_distance_m(lon1, lat1, lon2, lat2);
    println!("{}", serde_json::json!({"distance_m": d}));
    ExitCode::SUCCESS
}

fn cmd_midpoint(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::midpoint;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            _ => {
                eprintln!("usage: midpoint --lon1 F --lat1 F --lon2 F --lat2 F");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2)) = (lon1, lat1, lon2, lat2) else {
        eprintln!("usage: midpoint --lon1 F --lat1 F --lon2 F --lat2 F");
        return ExitCode::from(2);
    };
    let [olon, olat] = midpoint(lon1, lat1, lon2, lat2);
    println!("{}", serde_json::json!({"lon": olon, "lat": olat}));
    ExitCode::SUCCESS
}

fn cmd_radius_bbox(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::radius_bbox;

    let mut lon = None;
    let mut lat = None;
    let mut radius_m = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            ("--lat", Some(v)) => lat = v.parse().ok(),
            ("--radius-m", Some(v)) => radius_m = v.parse().ok(),
            _ => {
                eprintln!("usage: radius-bbox --lon F --lat F --radius-m F");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon), Some(lat), Some(radius_m)) = (lon, lat, radius_m) else {
        eprintln!("usage: radius-bbox --lon F --lat F --radius-m F");
        return ExitCode::from(2);
    };
    let [mnx, mny, mxx, mxy] = radius_bbox(lon, lat, radius_m);
    println!(
        "{}",
        serde_json::json!({
            "min_lon": mnx, "min_lat": mny,
            "max_lon": mxx, "max_lat": mxy
        })
    );
    ExitCode::SUCCESS
}

fn cmd_expand_bbox(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::expand_lonlat_bbox;

    let mut minx = None;
    let mut miny = None;
    let mut maxx = None;
    let mut maxy = None;
    let mut meters = None;
    let usage = "usage: expand-bbox --minx F --miny F --maxx F --maxy F --meters F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--minx", Some(v)) => minx = v.parse().ok(),
            ("--miny", Some(v)) => miny = v.parse().ok(),
            ("--maxx", Some(v)) => maxx = v.parse().ok(),
            ("--maxy", Some(v)) => maxy = v.parse().ok(),
            ("--meters", Some(v)) => meters = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(minx), Some(miny), Some(maxx), Some(maxy), Some(meters)) =
        (minx, miny, maxx, maxy, meters)
    else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let boxes = expand_lonlat_bbox(minx, miny, maxx, maxy, meters);
    let json: Vec<_> = boxes
        .iter()
        .map(|b| {
            serde_json::json!({
                "min_lon": b[0], "min_lat": b[1],
                "max_lon": b[2], "max_lat": b[3],
            })
        })
        .collect();
    println!(
        "{}",
        serde_json::json!({"boxes": json, "count": json.len()})
    );
    ExitCode::SUCCESS
}

fn cmd_cross_track(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::{along_track_m, closest_on_segment, cross_track_m};

    let mut lon_a = None;
    let mut lat_a = None;
    let mut lon_b = None;
    let mut lat_b = None;
    let mut lon_p = None;
    let mut lat_p = None;
    let usage = "usage: cross-track --lon-a F --lat-a F --lon-b F --lat-b F --lon-p F --lat-p F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon-a", Some(v)) => lon_a = v.parse().ok(),
            ("--lat-a", Some(v)) => lat_a = v.parse().ok(),
            ("--lon-b", Some(v)) => lon_b = v.parse().ok(),
            ("--lat-b", Some(v)) => lat_b = v.parse().ok(),
            ("--lon-p", Some(v)) => lon_p = v.parse().ok(),
            ("--lat-p", Some(v)) => lat_p = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon_a), Some(lat_a), Some(lon_b), Some(lat_b), Some(lon_p), Some(lat_p)) =
        (lon_a, lat_a, lon_b, lat_b, lon_p, lat_p)
    else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let xt = cross_track_m(lon_a, lat_a, lon_b, lat_b, lon_p, lat_p);
    let at = along_track_m(lon_a, lat_a, lon_b, lat_b, lon_p, lat_p);
    let [clon, clat] = closest_on_segment(lon_a, lat_a, lon_b, lat_b, lon_p, lat_p);
    println!(
        "{}",
        serde_json::json!({
            "cross_track_m": xt,
            "along_track_m": at,
            "closest": {"lon": clon, "lat": clat}
        })
    );
    ExitCode::SUCCESS
}

fn cmd_interpolate_geodesic(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::interpolate_geodesic;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    let mut fraction = None;
    let usage = "usage: interpolate-geodesic --lon1 F --lat1 F --lon2 F --lat2 F --fraction F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            ("--fraction", Some(v)) => fraction = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2), Some(fraction)) =
        (lon1, lat1, lon2, lat2, fraction)
    else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let [lon, lat] = interpolate_geodesic(lon1, lat1, lon2, lat2, fraction);
    println!("{}", serde_json::json!({"lon": lon, "lat": lat}));
    ExitCode::SUCCESS
}

fn cmd_interpolate_rhumb(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::interpolate_rhumb;

    let mut lon1 = None;
    let mut lat1 = None;
    let mut lon2 = None;
    let mut lat2 = None;
    let mut fraction = None;
    let usage = "usage: interpolate-rhumb --lon1 F --lat1 F --lon2 F --lat2 F --fraction F";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon1", Some(v)) => lon1 = v.parse().ok(),
            ("--lat1", Some(v)) => lat1 = v.parse().ok(),
            ("--lon2", Some(v)) => lon2 = v.parse().ok(),
            ("--lat2", Some(v)) => lat2 = v.parse().ok(),
            ("--fraction", Some(v)) => fraction = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon1), Some(lat1), Some(lon2), Some(lat2), Some(fraction)) =
        (lon1, lat1, lon2, lat2, fraction)
    else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    let [lon, lat] = interpolate_rhumb(lon1, lat1, lon2, lat2, fraction);
    println!("{}", serde_json::json!({"lon": lon, "lat": lat}));
    ExitCode::SUCCESS
}

fn cmd_polyline_length(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::{polyline_length_m, polyline_length_routing_m};

    let mut routing = false;
    for a in args.by_ref() {
        match a.as_str() {
            "--routing" => routing = true,
            _ => {
                eprintln!("usage: polyline-length [--routing] < [[lon,lat],...]");
                return ExitCode::from(2);
            }
        }
    }
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: serde_json::Value = match serde_json::from_str(&buf) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match raw.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected JSON array of [lon,lat]");
            return ExitCode::from(2);
        }
    };
    let mut coords: Vec<[f64; 2]> = Vec::with_capacity(arr.len());
    for p in arr {
        let pair = match p.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("expected [lon,lat] pairs");
                return ExitCode::from(2);
            }
        };
        coords.push([
            pair[0].as_f64().unwrap_or(f64::NAN),
            pair[1].as_f64().unwrap_or(f64::NAN),
        ]);
    }
    let len = if routing {
        polyline_length_routing_m(&coords)
    } else {
        polyline_length_m(&coords)
    };
    println!(
        "{}",
        serde_json::json!({
            "length_m": len,
            "earth_radius_m": if routing {
                meridian_geo::EARTH_RADIUS_ROUTING_M
            } else {
                meridian_geo::EARTH_RADIUS_M
            }
        })
    );
    ExitCode::SUCCESS
}

fn cmd_point_in_ring(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::point_in_ring;

    let mut x = None;
    let mut y = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--x", Some(v)) => x = v.parse().ok(),
            ("--y", Some(v)) => y = v.parse().ok(),
            _ => {
                eprintln!("usage: point-in-ring --x F --y F < [[x,y],...]");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(x), Some(y)) = (x, y) else {
        eprintln!("usage: point-in-ring --x F --y F < [[x,y],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: serde_json::Value = match serde_json::from_str(&buf) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match raw.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected JSON array of [x,y]");
            return ExitCode::from(2);
        }
    };
    let mut ring: Vec<[f64; 2]> = Vec::with_capacity(arr.len());
    for p in arr {
        let pair = match p.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("expected [x,y] pairs");
                return ExitCode::from(2);
            }
        };
        ring.push([
            pair[0].as_f64().unwrap_or(f64::NAN),
            pair[1].as_f64().unwrap_or(f64::NAN),
        ]);
    }
    let even_odd = point_in_ring(x, y, &ring);
    let winding = meridian_geo::point_in_ring_winding(x, y, &ring);
    println!(
        "{}",
        serde_json::json!({
            "inside": even_odd,
            "even_odd": even_odd,
            "winding": winding
        })
    );
    ExitCode::SUCCESS
}

fn cmd_point_on_edge(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::point_on_ring_edge;

    let mut x = None;
    let mut y = None;
    let mut eps = 1e-9;
    while let Some(a) = args.next() {
        match a.as_str() {
            "--x" => x = args.next().and_then(|v| v.parse().ok()),
            "--y" => y = args.next().and_then(|v| v.parse().ok()),
            "--eps" => {
                if let Some(v) = args.next().and_then(|v| v.parse().ok()) {
                    eps = v;
                }
            }
            _ => {
                eprintln!("usage: point-on-edge --x F --y F [--eps F] < [[x,y],...]");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(x), Some(y)) = (x, y) else {
        eprintln!("usage: point-on-edge --x F --y F [--eps F] < [[x,y],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let ring: Vec<[f64; 2]> = match serde_json::from_str(&buf) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let on = point_on_ring_edge(x, y, &ring, eps);
    println!("{}", serde_json::json!({"on_edge": on, "eps": eps}));
    ExitCode::SUCCESS
}

fn cmd_point_in_polygon(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::{point_in_polygon, point_in_polygon_class};

    let mut x = None;
    let mut y = None;
    let mut classify = false;
    let mut eps = 1e-9;
    while let Some(a) = args.next() {
        match a.as_str() {
            "--x" => x = args.next().and_then(|v| v.parse().ok()),
            "--y" => y = args.next().and_then(|v| v.parse().ok()),
            "--classify" => classify = true,
            "--eps" => {
                if let Some(v) = args.next().and_then(|v| v.parse().ok()) {
                    eps = v;
                }
            }
            _ => {
                eprintln!(
                    "usage: point-in-polygon --x F --y F [--classify] [--eps F] < {{\"exterior\":[...],\"holes\":[...]}}"
                );
                return ExitCode::from(2);
            }
        }
    }
    let (Some(x), Some(y)) = (x, y) else {
        eprintln!(
            "usage: point-in-polygon --x F --y F [--classify] [--eps F] < {{\"exterior\":[...],\"holes\":[...]}}"
        );
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: serde_json::Value = match serde_json::from_str(&buf) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let ext_raw = match raw.get("exterior").and_then(|v| v.as_array()) {
        Some(a) => a,
        None => {
            eprintln!("expected exterior array");
            return ExitCode::from(2);
        }
    };
    let mut exterior: Vec<[f64; 2]> = Vec::with_capacity(ext_raw.len());
    for p in ext_raw {
        let pair = match p.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("expected [x,y] in exterior");
                return ExitCode::from(2);
            }
        };
        exterior.push([
            pair[0].as_f64().unwrap_or(f64::NAN),
            pair[1].as_f64().unwrap_or(f64::NAN),
        ]);
    }
    let mut hole_owned: Vec<Vec<[f64; 2]>> = Vec::new();
    if let Some(holes) = raw.get("holes").and_then(|v| v.as_array()) {
        for h in holes {
            let arr = match h.as_array() {
                Some(a) => a,
                None => {
                    eprintln!("expected hole ring array");
                    return ExitCode::from(2);
                }
            };
            let mut ring = Vec::with_capacity(arr.len());
            for p in arr {
                let pair = match p.as_array() {
                    Some(a) if a.len() >= 2 => a,
                    _ => {
                        eprintln!("expected [x,y] in hole");
                        return ExitCode::from(2);
                    }
                };
                ring.push([
                    pair[0].as_f64().unwrap_or(f64::NAN),
                    pair[1].as_f64().unwrap_or(f64::NAN),
                ]);
            }
            hole_owned.push(ring);
        }
    }
    let hole_refs: Vec<&[[f64; 2]]> = hole_owned.iter().map(|h| h.as_slice()).collect();
    if classify {
        let class = point_in_polygon_class(x, y, &exterior, &hole_refs, eps);
        println!(
            "{}",
            serde_json::json!({
                "class": class,
                "inside": class == "inside",
                "eps": eps,
            })
        );
    } else {
        let inside = point_in_polygon(x, y, &exterior, &hole_refs);
        println!("{}", serde_json::json!({"inside": inside}));
    }
    ExitCode::SUCCESS
}

fn cmd_clip_polyline(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::{clip_polyline, Aabb};

    let mut minx = None;
    let mut miny = None;
    let mut maxx = None;
    let mut maxy = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--minx", Some(v)) => minx = v.parse().ok(),
            ("--miny", Some(v)) => miny = v.parse().ok(),
            ("--maxx", Some(v)) => maxx = v.parse().ok(),
            ("--maxy", Some(v)) => maxy = v.parse().ok(),
            _ => {
                eprintln!("usage: clip-polyline --minx F --miny F --maxx F --maxy F < [[x,y],...]");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(minx), Some(miny), Some(maxx), Some(maxy)) = (minx, miny, maxx, maxy) else {
        eprintln!("usage: clip-polyline --minx F --miny F --maxx F --maxy F < [[x,y],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[x,y],...]");
            return ExitCode::from(2);
        }
    };
    let mut pts = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        pts.push((
            p[0].as_f64().unwrap_or(f64::NAN),
            p[1].as_f64().unwrap_or(f64::NAN),
        ));
    }
    let parts = clip_polyline(&pts, Aabb::new(minx, miny, maxx, maxy));
    let json: Vec<serde_json::Value> = parts
        .into_iter()
        .map(|poly| {
            serde_json::Value::Array(
                poly.into_iter()
                    .map(|(x, y)| serde_json::json!([x, y]))
                    .collect(),
            )
        })
        .collect();
    println!("{}", serde_json::Value::Array(json));
    ExitCode::SUCCESS
}

fn cmd_tile_xy(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::webmerc_tile_xy;

    let mut lon: Option<f64> = None;
    let mut lat: Option<f64> = None;
    let mut zoom: Option<u32> = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--lon", Some(v)) => lon = v.parse().ok(),
            ("--lat", Some(v)) => lat = v.parse().ok(),
            ("--zoom", Some(v)) => zoom = v.parse().ok(),
            _ => {
                eprintln!("usage: tile-xy --lon F --lat F --zoom N");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(lon), Some(lat), Some(zoom)) = (lon, lat, zoom) else {
        eprintln!("usage: tile-xy --lon F --lat F --zoom N");
        return ExitCode::from(2);
    };
    if zoom > 30 {
        eprintln!("zoom must be 0..30");
        return ExitCode::from(2);
    }
    let (x, y) = webmerc_tile_xy(lon, lat, zoom);
    println!("{}", serde_json::json!({"x": x, "y": y, "z": zoom}));
    ExitCode::SUCCESS
}

fn cmd_tile_bounds(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::webmerc_tile_bounds_deg;

    let mut zoom = None;
    let mut x = None;
    let mut y = None;
    let usage = "usage: tile-bounds --zoom N --x N --y N";
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--zoom", Some(v)) => zoom = v.parse().ok(),
            ("--x", Some(v)) => x = v.parse().ok(),
            ("--y", Some(v)) => y = v.parse().ok(),
            _ => {
                eprintln!("{usage}");
                return ExitCode::from(2);
            }
        }
    }
    let (Some(zoom), Some(x), Some(y)) = (zoom, x, y) else {
        eprintln!("{usage}");
        return ExitCode::from(2);
    };
    match webmerc_tile_bounds_deg(zoom, x, y) {
        Some([west, south, east, north]) => {
            println!(
                "{}",
                serde_json::json!({
                    "west": west, "south": south, "east": east, "north": north,
                    "z": zoom, "x": x, "y": y,
                })
            );
            ExitCode::SUCCESS
        }
        None => {
            eprintln!("tile out of range for zoom");
            ExitCode::from(2)
        }
    }
}

fn cmd_aggregate_cells(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::webmerc_aggregate_cells;

    let mut zoom: Option<u32> = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--zoom", Some(v)) => zoom = v.parse().ok(),
            _ => {
                eprintln!("usage: aggregate-cells --zoom N < [[lon,lat],...]");
                return ExitCode::from(2);
            }
        }
    }
    let Some(zoom) = zoom else {
        eprintln!("usage: aggregate-cells --zoom N < [[lon,lat],...]");
        return ExitCode::from(2);
    };
    if zoom > 30 {
        eprintln!("zoom must be 0..30");
        return ExitCode::from(2);
    }
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: Vec<[f64; 2]> = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let points: Vec<(f64, f64)> = raw.iter().map(|p| (p[0], p[1])).collect();
    let (cells, oor) = webmerc_aggregate_cells(&points, zoom);
    let listing: Vec<_> = cells
        .iter()
        .map(|(&(x, y), &n)| serde_json::json!({"x": x, "y": y, "count": n}))
        .collect();
    println!(
        "{}",
        serde_json::json!({
            "zoom": zoom,
            "cells": listing,
            "cell_count": listing.len(),
            "features_binned": points.len() as u64 - oor,
            "out_of_range": oor,
        })
    );
    ExitCode::SUCCESS
}

fn cmd_coarsen_cells() -> ExitCode {
    use meridian_geo::webmerc_coarsen_cells;
    use std::collections::BTreeMap;

    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    // Accept {"cells":[{"x":..,"y":..,"count":..},...]} or bare array.
    let raw: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = if let Some(a) = raw.as_array() {
        a.clone()
    } else if let Some(a) = raw.get("cells").and_then(|v| v.as_array()) {
        a.clone()
    } else {
        eprintln!("expected cells array or {{\"cells\":[...]}}");
        return ExitCode::from(2);
    };
    let mut cells: BTreeMap<(u32, u32), u64> = BTreeMap::new();
    for item in &arr {
        let x = item.get("x").and_then(|v| v.as_u64()).unwrap_or(u64::MAX);
        let y = item.get("y").and_then(|v| v.as_u64()).unwrap_or(u64::MAX);
        let n = item.get("count").and_then(|v| v.as_u64()).unwrap_or(0);
        if x > u32::MAX as u64 || y > u32::MAX as u64 {
            eprintln!("x/y out of u32 range");
            return ExitCode::from(2);
        }
        *cells.entry((x as u32, y as u32)).or_insert(0) += n;
    }
    let out = webmerc_coarsen_cells(&cells);
    let listing: Vec<_> = out
        .iter()
        .map(|(&(x, y), &n)| serde_json::json!({"x": x, "y": y, "count": n}))
        .collect();
    println!(
        "{}",
        serde_json::json!({
            "cells": listing,
            "cell_count": listing.len(),
            "features": listing.iter().map(|c| c["count"].as_u64().unwrap_or(0)).sum::<u64>(),
        })
    );
    ExitCode::SUCCESS
}

fn cmd_simplify_rdp(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::simplify_rdp;

    let mut tol: Option<f64> = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--tol", Some(v)) => tol = v.parse().ok(),
            _ => {
                eprintln!("usage: simplify-rdp --tol F < [[x,y],...]");
                return ExitCode::from(2);
            }
        }
    }
    let Some(tol) = tol else {
        eprintln!("usage: simplify-rdp --tol F < [[x,y],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[x,y],...]");
            return ExitCode::from(2);
        }
    };
    let mut pts = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        let x = match p[0].as_f64() {
            Some(x) => x,
            None => {
                eprintln!("bad x");
                return ExitCode::from(2);
            }
        };
        let y = match p[1].as_f64() {
            Some(y) => y,
            None => {
                eprintln!("bad y");
                return ExitCode::from(2);
            }
        };
        pts.push((x, y));
    }
    let out = simplify_rdp(&pts, tol);
    let json: Vec<serde_json::Value> = out
        .into_iter()
        .map(|(x, y)| serde_json::json!([x, y]))
        .collect();
    println!("{}", serde_json::Value::Array(json));
    ExitCode::SUCCESS
}

fn cmd_flip_y(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::flip_y;

    let mut extent: f64 = 4096.0;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--extent", Some(v)) => extent = v.parse().unwrap_or(extent),
            _ => {
                eprintln!("usage: flip-y --extent N < [[x,y],...]");
                return ExitCode::from(2);
            }
        }
    }
    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[x,y],...]");
            return ExitCode::from(2);
        }
    };
    let mut ring = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        ring.push([p[0].as_f64().unwrap_or(0.0), p[1].as_f64().unwrap_or(0.0)]);
    }
    let out = flip_y(&ring, extent);
    println!("{}", serde_json::json!({"extent": extent, "ring": out}));
    ExitCode::SUCCESS
}

fn cmd_ring_area() -> ExitCode {
    use meridian_geo::signed_area;

    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[x,y],...]");
            return ExitCode::from(2);
        }
    };
    let mut ring = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        ring.push([p[0].as_f64().unwrap_or(0.0), p[1].as_f64().unwrap_or(0.0)]);
    }
    let a = signed_area(&ring);
    println!(
        "{}",
        serde_json::json!({"signed_area": a, "abs_area": a.abs()})
    );
    ExitCode::SUCCESS
}

fn cmd_spherical_ring_area() -> ExitCode {
    use meridian_geo::spherical_ring_area_m2;

    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let arr = match v.as_array() {
        Some(a) => a,
        None => {
            eprintln!("expected [[lon,lat],...]");
            return ExitCode::from(2);
        }
    };
    let mut ring = Vec::with_capacity(arr.len());
    for pt in arr {
        let p = match pt.as_array() {
            Some(a) if a.len() >= 2 => a,
            _ => {
                eprintln!("bad point");
                return ExitCode::from(2);
            }
        };
        ring.push([p[0].as_f64().unwrap_or(0.0), p[1].as_f64().unwrap_or(0.0)]);
    }
    let a = spherical_ring_area_m2(&ring);
    println!("{}", serde_json::json!({"area_m2": a}));
    ExitCode::SUCCESS
}

fn cmd_densify_geodesic(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::densify_geodesic;

    let mut max_step_m = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--max-step-m", Some(v)) => max_step_m = v.parse().ok(),
            _ => {
                eprintln!("usage: densify-geodesic --max-step-m F < [[lon,lat],...]");
                return ExitCode::from(2);
            }
        }
    }
    let Some(max_step_m) = max_step_m else {
        eprintln!("usage: densify-geodesic --max-step-m F < [[lon,lat],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: Vec<[f64; 2]> = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let out = densify_geodesic(&raw, max_step_m);
    println!(
        "{}",
        serde_json::json!({
            "coords": out,
            "count": out.len(),
            "max_step_m": max_step_m,
        })
    );
    ExitCode::SUCCESS
}

fn cmd_corridor_aabb(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::corridor_aabb_geodesic;

    let mut max_step_m = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--max-step-m", Some(v)) => max_step_m = v.parse().ok(),
            _ => {
                eprintln!("usage: corridor-aabb --max-step-m F < [[lon,lat],...]");
                return ExitCode::from(2);
            }
        }
    }
    let Some(max_step_m) = max_step_m else {
        eprintln!("usage: corridor-aabb --max-step-m F < [[lon,lat],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: Vec<[f64; 2]> = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    match corridor_aabb_geodesic(&raw, max_step_m) {
        Some(bb) => {
            println!(
                "{}",
                serde_json::json!({
                    "min_lon": bb.min_x, "min_lat": bb.min_y,
                    "max_lon": bb.max_x, "max_lat": bb.max_y,
                    "max_step_m": max_step_m,
                    "input_count": raw.len(),
                })
            );
            ExitCode::SUCCESS
        }
        None => {
            println!(
                "{}",
                serde_json::json!({
                    "empty": true, "max_step_m": max_step_m, "input_count": 0,
                })
            );
            ExitCode::SUCCESS
        }
    }
}

fn cmd_densify_rhumb(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::densify_rhumb;

    let mut max_step_m = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--max-step-m", Some(v)) => max_step_m = v.parse().ok(),
            _ => {
                eprintln!("usage: densify-rhumb --max-step-m F < [[lon,lat],...]");
                return ExitCode::from(2);
            }
        }
    }
    let Some(max_step_m) = max_step_m else {
        eprintln!("usage: densify-rhumb --max-step-m F < [[lon,lat],...]");
        return ExitCode::from(2);
    };
    let mut buf = String::new();
    if io::stdin().read_to_string(&mut buf).is_err() {
        eprintln!("failed to read stdin");
        return ExitCode::from(2);
    }
    let raw: Vec<[f64; 2]> = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("invalid JSON: {e}");
            return ExitCode::from(2);
        }
    };
    let out = densify_rhumb(&raw, max_step_m);
    println!(
        "{}",
        serde_json::json!({
            "coords": out,
            "count": out.len(),
            "max_step_m": max_step_m,
        })
    );
    ExitCode::SUCCESS
}

fn cmd_normalize_name(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::normalize_name;

    let mut text: Option<String> = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--text", Some(v)) => text = Some(v),
            _ => {
                eprintln!("usage: normalize-name --text STR");
                return ExitCode::from(2);
            }
        }
    }
    let Some(text) = text else {
        eprintln!("usage: normalize-name --text STR");
        return ExitCode::from(2);
    };
    println!(
        "{}",
        serde_json::json!({"normalized": normalize_name(&text)})
    );
    ExitCode::SUCCESS
}

fn cmd_bench_simplify_rdp(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::simplify_rdp;

    let mut points: usize = 50_000;
    let mut iters: usize = 20;
    let mut tol: f64 = 0.5;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--points", Some(v)) => points = v.parse().unwrap_or(points),
            ("--iters", Some(v)) => iters = v.parse().unwrap_or(iters),
            ("--tol", Some(v)) => tol = v.parse().unwrap_or(tol),
            _ => {
                eprintln!("usage: bench-simplify-rdp --points N --iters N --tol F");
                return ExitCode::from(2);
            }
        }
    }
    // Synthetic polyline with mild noise so RDP has work to do.
    let mut pts: Vec<(f64, f64)> = Vec::with_capacity(points);
    for i in 0..points {
        let t = i as f64;
        let noise = ((i % 17) as f64 - 8.0) * 0.05;
        pts.push((t, (t * 0.01).sin() * 10.0 + noise));
    }
    let _ = simplify_rdp(&pts, tol); // warmup
    let t0 = std::time::Instant::now();
    let mut last_len = 0usize;
    for _ in 0..iters {
        last_len = simplify_rdp(&pts, tol).len();
    }
    let elapsed = t0.elapsed().as_secs_f64();
    let pts_per_s = (points as f64 * iters as f64) / elapsed;
    println!(
        "{{\"points\":{points},\"iters\":{iters},\"tol\":{tol},\"elapsed_s\":{elapsed:.4},\"points_per_s\":{pts_per_s:.0},\"out_len\":{last_len}}}"
    );
    ExitCode::SUCCESS
}

fn cmd_bench_ndvi(mut args: impl Iterator<Item = String>) -> ExitCode {
    use meridian_geo::ndvi_normalised_difference;

    let mut n: usize = 1_000_000;
    let mut iters: usize = 20;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--n", Some(v)) => n = v.parse().unwrap_or(n),
            ("--iters", Some(v)) => iters = v.parse().unwrap_or(iters),
            _ => {
                eprintln!("usage: bench-ndvi --n N --iters N");
                return ExitCode::from(2);
            }
        }
    }
    let a: Vec<f32> = (0..n).map(|i| 0.1 + (i % 50) as f32 * 0.01).collect();
    let b: Vec<f32> = (0..n).map(|i| 0.05 + (i % 40) as f32 * 0.01).collect();
    let mut out = vec![0.0f32; n];
    ndvi_normalised_difference(&a, &b, &mut out); // warmup
    let t0 = std::time::Instant::now();
    for _ in 0..iters {
        ndvi_normalised_difference(&a, &b, &mut out);
    }
    let elapsed = t0.elapsed().as_secs_f64();
    let mpx_s = (n as f64 * iters as f64) / elapsed / 1e6;
    let checksum: f64 = out.iter().map(|&x| x as f64).sum();
    println!(
        "{{\"n\":{n},\"iters\":{iters},\"elapsed_s\":{elapsed:.4},\"mpix_per_s\":{mpx_s:.1},\"checksum\":{checksum:.4}}}"
    );
    ExitCode::SUCCESS
}

fn cmd_graph_connectivity(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut graph: Option<PathBuf> = None;
    let mut directed = false;
    while let Some(a) = args.next() {
        match a.as_str() {
            "--directed" | "--scc" => directed = true,
            "--graph" => {
                if let Some(v) = args.next() {
                    graph = Some(PathBuf::from(v));
                } else {
                    eprintln!("usage: graph-connectivity --graph g.mrgbin [--directed]");
                    return ExitCode::from(2);
                }
            }
            _ => {
                eprintln!("usage: graph-connectivity --graph g.mrgbin [--directed]");
                return ExitCode::from(2);
            }
        }
    }
    let Some(path) = graph else {
        eprintln!("usage: graph-connectivity --graph g.mrgbin [--directed]");
        return ExitCode::from(2);
    };
    let t0 = std::time::Instant::now();
    let g = match mrgbin::load_graph(&path) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("load: {e}");
            return ExitCode::from(1);
        }
    };
    let load_s = t0.elapsed().as_secs_f64();
    let t1 = std::time::Instant::now();
    let s = if directed {
        strongly_connected_components(&g)
    } else {
        undirected_components(&g)
    };
    let analyze_s = t1.elapsed().as_secs_f64();
    let out = serde_json::json!({
        "mode": if directed { "scc" } else { "undirected" },
        "nodes": g.adj.len(),
        "edges": g.edges.len(),
        "components": s.component_count,
        "largest_nodes": s.largest_nodes,
        "largest_ppm": s.largest_fraction,
        "isolated_nodes": s.isolated_nodes,
        "top_sizes": s.top_sizes,
        "load_s": (load_s * 1000.0).round() / 1000.0,
        "analyze_s": (analyze_s * 1000.0).round() / 1000.0,
    });
    println!("{out}");
    ExitCode::SUCCESS
}

fn cmd_graph_degrees(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut graph: Option<PathBuf> = None;
    while let Some(a) = args.next() {
        match a.as_str() {
            "--graph" => {
                if let Some(v) = args.next() {
                    graph = Some(PathBuf::from(v));
                } else {
                    eprintln!("usage: graph-degrees --graph g.mrgbin");
                    return ExitCode::from(2);
                }
            }
            _ => {
                eprintln!("usage: graph-degrees --graph g.mrgbin");
                return ExitCode::from(2);
            }
        }
    }
    let Some(path) = graph else {
        eprintln!("usage: graph-degrees --graph g.mrgbin");
        return ExitCode::from(2);
    };
    let t0 = std::time::Instant::now();
    let g = match mrgbin::load_graph(&path) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("load: {e}");
            return ExitCode::from(1);
        }
    };
    let load_s = t0.elapsed().as_secs_f64();
    let t1 = std::time::Instant::now();
    let d = degree_stats(&g);
    let analyze_s = t1.elapsed().as_secs_f64();
    let out = serde_json::json!({
        "nodes": d.nodes,
        "edges": g.edges.len(),
        "directed_arcs": d.directed_arcs,
        "max_out": d.max_out,
        "max_in": d.max_in,
        "sinks": d.sinks,
        "sources": d.sources,
        "isolates": d.isolates,
        "through_nodes": d.through_nodes,
        "load_s": (load_s * 1000.0).round() / 1000.0,
        "analyze_s": (analyze_s * 1000.0).round() / 1000.0,
    });
    println!("{out}");
    ExitCode::SUCCESS
}

fn route_query_value(
    g: &EdgeGraph,
    v: &serde_json::Value,
    alt: Option<&meridian_geo::AltTable>,
) -> serde_json::Value {
    let start_edge = v["start_edge"].as_u64().unwrap_or(0) as usize;
    let goal_edge = v["goal_edge"].as_u64().unwrap_or(0) as usize;
    let start_frac = v["start_frac"].as_f64().unwrap_or(0.0);
    let goal_frac = v["goal_frac"].as_f64().unwrap_or(0.0);
    let objective = match v["objective"].as_str().unwrap_or("shortest") {
        "fastest" => Objective::Fastest,
        _ => Objective::Shortest,
    };
    let want_alt = matches!(
        v["algorithm"].as_str().unwrap_or(""),
        "alt" | "edge_alt" | "edge-alt"
    ) || v["alt"].as_bool() == Some(true);
    let result = if want_alt {
        if !matches!(objective, Objective::Shortest) {
            return serde_json::json!({
                "ok": false,
                "error": "alt_shortest_only",
            });
        }
        let Some(table) = alt else {
            return serde_json::json!({
                "ok": false,
                "error": "alt_not_preprocessed",
            });
        };
        g.route_objective_alt_stats(start_edge, start_frac, goal_edge, goal_frac, table)
            .map(|(r, settled)| (r, Some(settled), "edge_alt"))
    } else {
        g.route_objective_detailed(start_edge, start_frac, goal_edge, goal_frac, objective)
            .map(|r| (r, None, "dijkstra"))
    };
    match result {
        Some((r, settled, algo)) => {
            let segs: Vec<_> = r
                .segments
                .iter()
                .map(|s| {
                    serde_json::json!({
                        "edge_index": s.edge_index,
                        "edge_id": s.edge_id,
                        "f0": s.f0,
                        "f1": s.f1,
                    })
                })
                .collect();
            let mut out = serde_json::json!({
                "ok": true,
                "cost": r.cost,
                "path": r.path,
                "segments": segs,
                "algorithm": algo,
            });
            if let Some(s) = settled {
                out["settled"] = serde_json::json!(s);
            }
            out
        }
        None => serde_json::json!({"ok": false, "error": "unreachable"}),
    }
}

fn load_graph_with_optional_restrictions(
    graph: &std::path::Path,
    restrictions: Option<&PathBuf>,
    nodes: Option<&PathBuf>,
) -> Result<EdgeGraph, String> {
    let mut g = mrgbin::load_graph(graph).map_err(|e| format!("load graph: {e}"))?;
    if let Some(path) = nodes {
        let txt = std::fs::read_to_string(path).map_err(|e| format!("nodes: {e}"))?;
        let v: serde_json::Value =
            serde_json::from_str(txt.trim()).map_err(|e| format!("nodes json: {e}"))?;
        let coords = meridian_geo::parse_nodes_sidecar(&v)?;
        if coords.len() != g.adj.len() {
            return Err(format!(
                "nodes sidecar length {} != graph node_count {}",
                coords.len(),
                g.adj.len()
            ));
        }
        g.node_lonlat = Some(coords);
    }
    if let Some(path) = restrictions {
        let txt = std::fs::read_to_string(path).map_err(|e| format!("restrictions: {e}"))?;
        let v: serde_json::Value =
            serde_json::from_str(txt.trim()).map_err(|e| format!("restrictions json: {e}"))?;
        let rows = parse_restriction_sidecar(&v)?;
        g.apply_restriction_rows(&rows);
    }
    Ok(g)
}

fn cmd_edge_route_bin(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut graph = None;
    let mut query = None;
    let mut restrictions = None;
    let mut nodes = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--graph", Some(v)) => graph = Some(PathBuf::from(v)),
            ("--query", Some(v)) => query = Some(PathBuf::from(v)),
            ("--restrictions", Some(v)) => restrictions = Some(PathBuf::from(v)),
            ("--nodes", Some(v)) => nodes = Some(PathBuf::from(v)),
            _ => {
                eprintln!(
                    "usage: edge-route-bin --graph PATH --query PATH \
                     [--restrictions PATH] [--nodes PATH]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let (Some(graph), Some(query)) = (graph, query) else {
        eprintln!(
            "usage: edge-route-bin --graph PATH --query PATH \
             [--restrictions PATH] [--nodes PATH]"
        );
        return ExitCode::from(2);
    };
    let g = match load_graph_with_optional_restrictions(
        &graph,
        restrictions.as_ref(),
        nodes.as_ref(),
    ) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(1);
        }
    };
    let qtxt = match std::fs::read_to_string(&query) {
        Ok(t) => t,
        Err(e) => {
            eprintln!("query: {e}");
            return ExitCode::from(1);
        }
    };
    let v: serde_json::Value = match serde_json::from_str(qtxt.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("query json: {e}");
            return ExitCode::from(1);
        }
    };
    println!("{}", route_query_value(&g, &v, None));
    ExitCode::SUCCESS
}

fn cmd_edge_route_bin_server(mut args: impl Iterator<Item = String>) -> ExitCode {
    use std::io::{BufRead, Write};

    let mut graph = None;
    let mut restrictions = None;
    let mut nodes = None;
    let mut landmarks: usize = 0;
    let mut landmark_seed: usize = 0;
    let mut alt_table_path: Option<PathBuf> = None;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--graph", Some(v)) => graph = Some(PathBuf::from(v)),
            ("--restrictions", Some(v)) => restrictions = Some(PathBuf::from(v)),
            ("--nodes", Some(v)) => nodes = Some(PathBuf::from(v)),
            ("--alt-table", Some(v)) => alt_table_path = Some(PathBuf::from(v)),
            ("--landmarks", Some(v)) => {
                landmarks = match v.parse() {
                    Ok(n) => n,
                    Err(_) => {
                        eprintln!("bad --landmarks");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--landmark-seed", Some(v)) => {
                landmark_seed = match v.parse() {
                    Ok(n) => n,
                    Err(_) => {
                        eprintln!("bad --landmark-seed");
                        return ExitCode::from(2);
                    }
                };
            }
            _ => {
                eprintln!(
                    "usage: edge-route-bin-server --graph PATH \
                     [--restrictions PATH] [--nodes PATH] \
                     [--landmarks N] [--landmark-seed N] [--alt-table PATH]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let Some(graph) = graph else {
        eprintln!(
            "usage: edge-route-bin-server --graph PATH \
             [--restrictions PATH] [--nodes PATH] \
             [--landmarks N] [--landmark-seed N] [--alt-table PATH]"
        );
        return ExitCode::from(2);
    };
    let g = match load_graph_with_optional_restrictions(
        &graph,
        restrictions.as_ref(),
        nodes.as_ref(),
    ) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(1);
        }
    };
    let t_pre = std::time::Instant::now();
    let alt = if let Some(ref path) = alt_table_path {
        match std::fs::read(path) {
            Ok(bytes) => match meridian_geo::AltTable::from_bytes(&bytes) {
                Ok(t) => Some(t),
                Err(e) => {
                    eprintln!("alt-table: {e}");
                    return ExitCode::from(1);
                }
            },
            Err(e) => {
                eprintln!("alt-table: {e}");
                return ExitCode::from(1);
            }
        }
    } else if landmarks > 0 && !g.adj.is_empty() {
        let dig = Digraph::from_edge_graph(&g);
        let seed = landmark_seed.min(dig.adj.len().saturating_sub(1));
        Some(meridian_geo::AltTable::build(&dig, landmarks, seed))
    } else {
        None
    };
    let preprocess_s = t_pre.elapsed().as_secs_f64();
    // One ready line so clients know the graph is resident.
    println!(
        "{}",
        serde_json::json!({
            "ready": true,
            "edges": g.edges.len(),
            "nodes": g.adj.len(),
            "restrictions": g.restrictions.len(),
            "nodes_lonlat": g.node_lonlat.is_some(),
            "landmarks": alt.as_ref().map(|a| a.landmarks.len()).unwrap_or(0),
            "alt_ready": alt.is_some(),
            "alt_from_sidecar": alt_table_path.is_some(),
            "alt_preprocess_s": if alt.is_some() {
                (preprocess_s * 1000.0).round() / 1000.0
            } else {
                0.0
            },
        })
    );
    let _ = io::stdout().flush();
    let stdin = io::stdin();
    for line in stdin.lock().lines() {
        let line = match line {
            Ok(l) => l,
            Err(e) => {
                eprintln!("stdin: {e}");
                return ExitCode::from(1);
            }
        };
        let t = line.trim();
        if t.is_empty() || t == "quit" || t == "exit" {
            break;
        }
        match serde_json::from_str::<serde_json::Value>(t) {
            Ok(v) => {
                println!("{}", route_query_value(&g, &v, alt.as_ref()));
                let _ = io::stdout().flush();
            }
            Err(e) => {
                println!(
                    "{}",
                    serde_json::json!({"ok": false, "error": format!("json: {e}")})
                );
                let _ = io::stdout().flush();
            }
        }
    }
    ExitCode::SUCCESS
}

fn cmd_encode_mvt_demo(mut args: impl Iterator<Item = String>) -> ExitCode {
    use mvt::{GeomEncoder, GeomType, Tile};
    use std::io::Write;

    let mut features: usize = 5;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--features", Some(v)) => features = v.parse().unwrap_or(features),
            _ => {
                eprintln!("usage: encode-mvt-demo --features N");
                return ExitCode::from(2);
            }
        }
    }
    let mut tile = Tile::new(4096);
    let mut layer = tile.create_layer("places");
    for i in 0..features {
        let x0 = (i * 100) as f64;
        let y0 = (i * 50) as f64;
        let geom = match GeomEncoder::new(GeomType::Polygon)
            .point(x0, y0)
            .and_then(|e| e.point(x0 + 40.0, y0))
            .and_then(|e| e.point(x0 + 40.0, y0 + 40.0))
            .and_then(|e| e.point(x0, y0 + 40.0))
            .and_then(|e| e.point(x0, y0))
            .and_then(|e| e.encode())
        {
            Ok(g) => g,
            Err(e) => {
                eprintln!("geom: {e}");
                return ExitCode::from(1);
            }
        };
        let mut feature = layer.into_feature(geom);
        feature.set_id(i as u64);
        feature.add_tag_string("name", &format!("f{i}"));
        layer = feature.into_layer();
    }
    if let Err(e) = tile.add_layer(layer) {
        eprintln!("layer: {e}");
        return ExitCode::from(1);
    }
    match tile.to_bytes() {
        Ok(b) => {
            let _ = std::io::stdout().write_all(&b);
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("encode: {e}");
            ExitCode::from(1)
        }
    }
}

/// Multi-layer MVT encode from JSON stdin (dual-run partition harness).
///
/// ```json
/// {"extent":4096,"layers":[{"name":"roads","features":[
///   {"id":1,"geometry":{"type":"LineString","coordinates":[[0,0],[10,20]]},
///    "properties":{"name":"r1"}}]}]}
/// ```
/// Coordinates are tile-space; Rust `mvt` encodes y-down (MVT native).
fn cmd_encode_mvt_layers() -> ExitCode {
    use mvt::{GeomEncoder, GeomType, Tile};
    use std::io::Write;

    let mut buf = String::new();
    if let Err(e) = io::stdin().read_to_string(&mut buf) {
        eprintln!("stdin: {e}");
        return ExitCode::from(1);
    }
    let v: serde_json::Value = match serde_json::from_str(buf.trim()) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("json: {e}");
            return ExitCode::from(2);
        }
    };
    let extent = v["extent"].as_u64().unwrap_or(4096) as u32;
    let layers = match v["layers"].as_array() {
        Some(a) if !a.is_empty() => a,
        _ => {
            eprintln!("missing layers");
            return ExitCode::from(2);
        }
    };
    let mut tile = Tile::new(extent);
    for layer_v in layers {
        let name = layer_v["name"].as_str().unwrap_or("layer");
        let mut layer = tile.create_layer(name);
        let feats = match layer_v["features"].as_array() {
            Some(a) => a,
            None => continue,
        };
        for f in feats {
            let g = &f["geometry"];
            let gtype = g["type"].as_str().unwrap_or("");
            let geom = match gtype {
                "Point" => {
                    let c = match g["coordinates"].as_array() {
                        Some(a) if a.len() >= 2 => a,
                        _ => {
                            eprintln!("bad Point");
                            return ExitCode::from(2);
                        }
                    };
                    let x = c[0].as_f64().unwrap_or(0.0);
                    let y = c[1].as_f64().unwrap_or(0.0);
                    match GeomEncoder::new(GeomType::Point)
                        .point(x, y)
                        .and_then(|e| e.encode())
                    {
                        Ok(g) => g,
                        Err(e) => {
                            eprintln!("geom: {e}");
                            return ExitCode::from(1);
                        }
                    }
                }
                "LineString" => {
                    let coords = match g["coordinates"].as_array() {
                        Some(a) => a,
                        None => {
                            eprintln!("bad LineString");
                            return ExitCode::from(2);
                        }
                    };
                    let mut enc = GeomEncoder::new(GeomType::Linestring);
                    for pt in coords {
                        let arr = match pt.as_array() {
                            Some(a) if a.len() >= 2 => a,
                            _ => {
                                eprintln!("bad line point");
                                return ExitCode::from(2);
                            }
                        };
                        let x = arr[0].as_f64().unwrap_or(0.0);
                        let y = arr[1].as_f64().unwrap_or(0.0);
                        enc = match enc.point(x, y) {
                            Ok(e) => e,
                            Err(e) => {
                                eprintln!("geom: {e}");
                                return ExitCode::from(1);
                            }
                        };
                    }
                    match enc.encode() {
                        Ok(g) => g,
                        Err(e) => {
                            eprintln!("geom: {e}");
                            return ExitCode::from(1);
                        }
                    }
                }
                "Polygon" => {
                    let rings = match g["coordinates"].as_array() {
                        Some(a) if !a.is_empty() => a,
                        _ => {
                            eprintln!("bad Polygon");
                            return ExitCode::from(2);
                        }
                    };
                    // Exterior only for dual-run fixture simplicity.
                    let ring = match rings[0].as_array() {
                        Some(a) => a,
                        None => {
                            eprintln!("bad ring");
                            return ExitCode::from(2);
                        }
                    };
                    let mut enc = GeomEncoder::new(GeomType::Polygon);
                    for pt in ring {
                        let arr = match pt.as_array() {
                            Some(a) if a.len() >= 2 => a,
                            _ => {
                                eprintln!("bad poly point");
                                return ExitCode::from(2);
                            }
                        };
                        let x = arr[0].as_f64().unwrap_or(0.0);
                        let y = arr[1].as_f64().unwrap_or(0.0);
                        enc = match enc.point(x, y) {
                            Ok(e) => e,
                            Err(e) => {
                                eprintln!("geom: {e}");
                                return ExitCode::from(1);
                            }
                        };
                    }
                    match enc.encode() {
                        Ok(g) => g,
                        Err(e) => {
                            eprintln!("geom: {e}");
                            return ExitCode::from(1);
                        }
                    }
                }
                other => {
                    eprintln!("unsupported geometry type: {other}");
                    return ExitCode::from(2);
                }
            };
            let mut feature = layer.into_feature(geom);
            if let Some(id) = f["id"].as_u64() {
                feature.set_id(id);
            }
            if let Some(props) = f["properties"].as_object() {
                for (k, val) in props {
                    if let Some(s) = val.as_str() {
                        feature.add_tag_string(k, s);
                    } else if let Some(n) = val.as_i64() {
                        feature.add_tag_int(k, n);
                    } else if let Some(n) = val.as_f64() {
                        feature.add_tag_double(k, n);
                    } else if let Some(b) = val.as_bool() {
                        feature.add_tag_bool(k, b);
                    }
                }
            }
            layer = feature.into_layer();
        }
        if let Err(e) = tile.add_layer(layer) {
            eprintln!("layer: {e}");
            return ExitCode::from(1);
        }
    }
    match tile.to_bytes() {
        Ok(b) => {
            let _ = std::io::stdout().write_all(&b);
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("encode: {e}");
            ExitCode::from(1)
        }
    }
}

fn cmd_edge_route() -> ExitCode {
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
    let nodes = v["nodes"].as_u64().unwrap_or(0) as usize;
    let start_edge = v["start_edge"].as_u64().unwrap_or(0) as usize;
    let goal_edge = v["goal_edge"].as_u64().unwrap_or(0) as usize;
    let start_frac = v["start_frac"].as_f64().unwrap_or(0.0);
    let goal_frac = v["goal_frac"].as_f64().unwrap_or(0.0);
    let edges_v = match v["edges"].as_array() {
        Some(a) => a,
        None => {
            eprintln!("missing edges");
            return ExitCode::from(2);
        }
    };
    let mut edges = Vec::new();
    for e in edges_v {
        let id = e["id"].as_u64().unwrap_or(0);
        let from = e["from"].as_u64().unwrap_or(0) as usize;
        let to = e["to"].as_u64().unwrap_or(0) as usize;
        let length_m = e["length_m"].as_f64().unwrap_or(0.0);
        let oneway = match e["oneway"].as_str().unwrap_or("no") {
            "yes" | "forward" => Oneway::Forward,
            "reverse" => Oneway::Reverse,
            _ => Oneway::No,
        };
        let road_class = e["road_class"].as_str().unwrap_or("S1400").to_string();
        let maxspeed_kmh = e["maxspeed_kmh"].as_f64();
        edges.push(Edge {
            id,
            from,
            to,
            length_m,
            oneway,
            road_class,
            maxspeed_kmh,
        });
    }
    let objective = match v["objective"].as_str().unwrap_or("shortest") {
        "fastest" => meridian_geo::Objective::Fastest,
        _ => meridian_geo::Objective::Shortest,
    };
    let g = EdgeGraph::from_edges(nodes, edges);
    match g.route_objective(start_edge, start_frac, goal_edge, goal_frac, objective) {
        Some((cost, path)) => {
            println!(
                "{}",
                serde_json::json!({"ok": true, "cost": cost, "path": path})
            );
            ExitCode::SUCCESS
        }
        None => {
            println!("{{\"ok\":false,\"error\":\"unreachable\"}}");
            ExitCode::SUCCESS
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

fn cmd_bench_haversine(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut n: usize = 50_000;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--n", Some(v)) => {
                n = match v.parse() {
                    Ok(v) if v > 0 => v,
                    _ => {
                        eprintln!("bad --n");
                        return ExitCode::from(2);
                    }
                };
            }
            _ => {
                eprintln!("usage: bench-haversine --n N");
                return ExitCode::from(2);
            }
        }
    }
    let mut pairs = Vec::with_capacity(n);
    for i in 0..n {
        let lon1 = -75.5 + ((i % 100) as f64) * 0.001;
        let lat1 = 39.7 + ((i % 50) as f64) * 0.001;
        pairs.push([lon1, lat1, lon1 + 0.01, lat1 + 0.01]);
    }
    let t0 = std::time::Instant::now();
    let out = haversine_batch_m(&pairs);
    let elapsed = t0.elapsed().as_secs_f64();
    // touch result so nothing is optimized away
    let checksum: f64 = out.iter().sum();
    let rps = (n as f64) / elapsed;
    println!(
        "{{\"n\":{n},\"elapsed_s\":{elapsed:.6},\"rps\":{rps:.1},\"checksum\":{checksum:.6}}}"
    );
    ExitCode::SUCCESS
}

fn cmd_bench_mvt(mut args: impl Iterator<Item = String>) -> ExitCode {
    use mvt::{GeomEncoder, GeomType, Tile};

    let mut features: usize = 200;
    let mut encodes: usize = 200;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--features", Some(v)) => features = v.parse().unwrap_or(features),
            ("--encodes", Some(v)) => encodes = v.parse().unwrap_or(encodes),
            _ => {
                eprintln!("usage: bench-mvt --features N --encodes N");
                return ExitCode::from(2);
            }
        }
    }

    let encode_once = || -> Result<usize, mvt::Error> {
        let mut tile = Tile::new(4096);
        let mut layer = tile.create_layer("places");
        for i in 0..features {
            let x0 = ((i % 20) * 100) as f64;
            let y0 = ((i / 20) * 100) as f64;
            let geom = GeomEncoder::new(GeomType::Polygon)
                .point(x0, y0)?
                .point(x0 + 80.0, y0)?
                .point(x0 + 80.0, y0 + 80.0)?
                .point(x0, y0 + 80.0)?
                .point(x0, y0)?
                .encode()?;
            let mut feature = layer.into_feature(geom);
            feature.set_id(i as u64);
            feature.add_tag_string("name", &format!("f{i}"));
            layer = feature.into_layer();
        }
        tile.add_layer(layer)?;
        Ok(tile.to_bytes()?.len())
    };

    // warmup
    if let Err(e) = encode_once() {
        eprintln!("mvt encode failed: {e}");
        return ExitCode::from(1);
    }
    let t0 = std::time::Instant::now();
    let mut total = 0usize;
    for _ in 0..encodes {
        match encode_once() {
            Ok(n) => total += n,
            Err(e) => {
                eprintln!("mvt encode failed: {e}");
                return ExitCode::from(1);
            }
        }
    }
    let elapsed = t0.elapsed().as_secs_f64();
    let eps = (encodes as f64) / elapsed;
    let mean = (total as f64) / (encodes as f64);
    println!(
        "{{\"features_per_tile\":{features},\"encodes\":{encodes},\"elapsed_s\":{elapsed:.4},\"encodes_per_s\":{eps:.1},\"mean_bytes\":{mean:.1}}}"
    );
    ExitCode::SUCCESS
}

fn cmd_write_alt_mrgbin(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut graph = None;
    let mut out = None;
    let mut landmarks: usize = 8;
    let mut seed: usize = 0;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--graph", Some(v)) => graph = Some(PathBuf::from(v)),
            ("--out", Some(v)) => out = Some(PathBuf::from(v)),
            ("--landmarks", Some(v)) => {
                landmarks = match v.parse() {
                    Ok(n) => n,
                    Err(_) => {
                        eprintln!("bad --landmarks");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--seed", Some(v)) => {
                seed = match v.parse() {
                    Ok(n) => n,
                    Err(_) => {
                        eprintln!("bad --seed");
                        return ExitCode::from(2);
                    }
                };
            }
            _ => {
                eprintln!(
                    "usage: write-alt-mrgbin --graph g.mrgbin --out t.mralt \
                     [--landmarks N] [--seed N]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let (Some(graph), Some(out)) = (graph, out) else {
        eprintln!(
            "usage: write-alt-mrgbin --graph g.mrgbin --out t.mralt \
             [--landmarks N] [--seed N]"
        );
        return ExitCode::from(2);
    };
    let eg = match mrgbin::load_graph(&graph) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("load: {e}");
            return ExitCode::from(1);
        }
    };
    if eg.adj.is_empty() {
        eprintln!("empty graph");
        return ExitCode::from(1);
    }
    let dig = Digraph::from_edge_graph(&eg);
    let seed = seed.min(dig.adj.len().saturating_sub(1));
    let t0 = std::time::Instant::now();
    let alt = meridian_geo::AltTable::build(&dig, landmarks, seed);
    let preprocess_s = t0.elapsed().as_secs_f64();
    let bytes = alt.to_bytes();
    if let Err(e) = std::fs::write(&out, &bytes) {
        eprintln!("write: {e}");
        return ExitCode::from(1);
    }
    println!(
        "{}",
        serde_json::json!({
            "ok": true,
            "format": "MRALT01",
            "out": out.display().to_string(),
            "bytes": bytes.len(),
            "landmarks": alt.landmarks.len(),
            "nodes": dig.adj.len(),
            "preprocess_s": preprocess_s,
            "note": "Research ALT sidecar; does not change MRGBIN01.",
        })
    );
    ExitCode::SUCCESS
}

fn cmd_bench_edge_alt_mrgbin(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut graph: Option<PathBuf> = None;
    let mut landmarks: usize = 8;
    let mut pairs: usize = 8;
    let mut seed: usize = 0;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--graph", Some(v)) => graph = Some(PathBuf::from(v)),
            ("--landmarks", Some(v)) => {
                landmarks = match v.parse() {
                    Ok(v) if v >= 1 => v,
                    _ => {
                        eprintln!("bad --landmarks");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--pairs", Some(v)) => {
                pairs = match v.parse() {
                    Ok(v) if v >= 1 => v,
                    _ => {
                        eprintln!("bad --pairs");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--seed", Some(v)) => {
                seed = match v.parse() {
                    Ok(v) => v,
                    _ => {
                        eprintln!("bad --seed");
                        return ExitCode::from(2);
                    }
                };
            }
            _ => {
                eprintln!(
                    "usage: bench-edge-alt-mrgbin --graph g.mrgbin [--landmarks N] [--pairs N] [--seed N]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let Some(path) = graph else {
        eprintln!("usage: bench-edge-alt-mrgbin --graph g.mrgbin [--landmarks N] [--pairs N]");
        return ExitCode::from(2);
    };
    let eg = match mrgbin::load_graph(&path) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("load: {e}");
            return ExitCode::from(1);
        }
    };
    let n_edges = eg.edges.len();
    if n_edges < 2 {
        eprintln!("need at least 2 edges");
        return ExitCode::from(1);
    }
    let dig = Digraph::from_edge_graph(&eg);
    let t_pre = std::time::Instant::now();
    let alt =
        meridian_geo::AltTable::build(&dig, landmarks, seed.min(dig.adj.len().saturating_sub(1)));
    let preprocess_s = t_pre.elapsed().as_secs_f64();
    let stride = (n_edges / (pairs + 1)).max(1);
    let mut rows = Vec::new();
    let mut equal = 0u64;
    let mut dijk_s_sum = 0.0;
    let mut alt_s_sum = 0.0;
    let mut alt_settled_sum = 0u64;
    for i in 0..pairs {
        let se = (seed + i * stride) % n_edges;
        let ge = (seed + (i + 1) * stride) % n_edges;
        if se == ge {
            continue;
        }
        let sf = 0.25;
        let gf = 0.75;
        let t0 = std::time::Instant::now();
        let dijk = eg.route_objective_detailed(se, sf, ge, gf, Objective::Shortest);
        let dijk_s = t0.elapsed().as_secs_f64();
        let t1 = std::time::Instant::now();
        let altr = eg.route_objective_alt_stats(se, sf, ge, gf, &alt);
        let alt_s = t1.elapsed().as_secs_f64();
        let (status, dc, ac, alt_set) = match (&dijk, &altr) {
            (Some(d), Some((a, settled))) => {
                dijk_s_sum += dijk_s;
                alt_s_sum += alt_s;
                alt_settled_sum += *settled;
                if (d.cost - a.cost).abs() <= 1e-6 * d.cost.max(1.0) && d.path == a.path {
                    equal += 1;
                    ("equal", Some(d.cost), Some(a.cost), Some(*settled))
                } else if (d.cost - a.cost).abs() <= 1e-6 * d.cost.max(1.0) {
                    equal += 1;
                    (
                        "equal_cost_path_diff",
                        Some(d.cost),
                        Some(a.cost),
                        Some(*settled),
                    )
                } else {
                    ("cost_mismatch", Some(d.cost), Some(a.cost), Some(*settled))
                }
            }
            (None, None) => ("both_unreachable", None, None, None),
            _ => ("reachability_mismatch", None, None, None),
        };
        rows.push(serde_json::json!({
            "start_edge": se,
            "goal_edge": ge,
            "status": status,
            "dijk_cost": dc,
            "alt_cost": ac,
            "alt_settled": alt_set,
            "dijk_s": dijk_s,
            "alt_s": alt_s,
        }));
    }
    let compared = rows
        .iter()
        .filter(|r| r.get("dijk_cost").and_then(|x| x.as_f64()).is_some())
        .count();
    let out = serde_json::json!({
        "ok": true,
        "graph": path.display().to_string(),
        "edges": n_edges,
        "nodes": eg.adj.len(),
        "landmarks": alt.landmarks.len(),
        "preprocess_s": preprocess_s,
        "pairs_requested": pairs,
        "pairs_compared": compared,
        "cost_equal": equal,
        "dijk_query_s_sum": dijk_s_sum,
        "alt_query_s_sum": alt_s_sum,
        "alt_settled_sum": alt_settled_sum,
        "rows": rows,
        "note": "Edge-fraction Shortest: Dijkstra vs route_objective_alt (+ settled). Research only.",
    });
    println!("{out}");
    ExitCode::SUCCESS
}

fn cmd_bench_alt_mrgbin(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut graph: Option<PathBuf> = None;
    let mut landmarks: usize = 8;
    let mut pairs: usize = 8;
    let mut seed: usize = 0;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--graph", Some(v)) => graph = Some(PathBuf::from(v)),
            ("--landmarks", Some(v)) => {
                landmarks = match v.parse() {
                    Ok(v) if v >= 1 => v,
                    _ => {
                        eprintln!("bad --landmarks");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--pairs", Some(v)) => {
                pairs = match v.parse() {
                    Ok(v) if v >= 1 => v,
                    _ => {
                        eprintln!("bad --pairs");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--seed", Some(v)) => {
                seed = match v.parse() {
                    Ok(v) => v,
                    _ => {
                        eprintln!("bad --seed");
                        return ExitCode::from(2);
                    }
                };
            }
            _ => {
                eprintln!(
                    "usage: bench-alt-mrgbin --graph g.mrgbin [--landmarks N] [--pairs N] [--seed N]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let Some(path) = graph else {
        eprintln!("usage: bench-alt-mrgbin --graph g.mrgbin [--landmarks N] [--pairs N]");
        return ExitCode::from(2);
    };
    let eg = match mrgbin::load_graph(&path) {
        Ok(g) => g,
        Err(e) => {
            eprintln!("load: {e}");
            return ExitCode::from(1);
        }
    };
    let n = eg.adj.len();
    if n == 0 || seed >= n {
        eprintln!("empty graph or seed out of range");
        return ExitCode::from(1);
    }
    let g = Digraph::from_edge_graph(&eg);
    let t_pre = std::time::Instant::now();
    let alt = meridian_geo::AltTable::build(&g, landmarks, seed);
    let preprocess_s = t_pre.elapsed().as_secs_f64();
    let stride = (n / (pairs + 1)).max(1);
    let mut rows = Vec::new();
    let mut equal = 0u64;
    let mut uni_settled_sum = 0u64;
    let mut alt_settled_sum = 0u64;
    let mut bi_settled_sum = 0u64;
    let mut uni_s_sum = 0.0;
    let mut alt_s_sum = 0.0;
    let mut bi_s_sum = 0.0;
    for i in 0..pairs {
        let s = (seed + i * stride) % n;
        let t = (seed + (i + 1) * stride) % n;
        if s == t {
            continue;
        }
        let t0 = std::time::Instant::now();
        let uni = g.shortest_path_stats(s, t);
        let uni_s = t0.elapsed().as_secs_f64();
        let t1 = std::time::Instant::now();
        let alt_r = meridian_geo::shortest_path_alt_stats(&g, &alt, s, t);
        let alt_s = t1.elapsed().as_secs_f64();
        let t2 = std::time::Instant::now();
        let bi_r = g.shortest_path_bidirectional_stats(s, t);
        let bi_s = t2.elapsed().as_secs_f64();
        let (status, uni_cost, alt_cost, uni_set, alt_set, bi_cost, bi_set) =
            match (&uni, &alt_r, &bi_r) {
                (Some((cu, _, su)), Some((ca, _, sa)), Some((cb, _, sb))) => {
                    uni_settled_sum += *su;
                    alt_settled_sum += *sa;
                    bi_settled_sum += *sb;
                    uni_s_sum += uni_s;
                    alt_s_sum += alt_s;
                    bi_s_sum += bi_s;
                    let ok_alt = (cu - ca).abs() <= 1e-6 * cu.max(1.0);
                    let ok_bi = (cu - cb).abs() <= 1e-6 * cu.max(1.0);
                    if ok_alt && ok_bi {
                        equal += 1;
                        (
                            "equal",
                            Some(*cu),
                            Some(*ca),
                            Some(*su),
                            Some(*sa),
                            Some(*cb),
                            Some(*sb),
                        )
                    } else {
                        (
                            "cost_mismatch",
                            Some(*cu),
                            Some(*ca),
                            Some(*su),
                            Some(*sa),
                            Some(*cb),
                            Some(*sb),
                        )
                    }
                }
                (None, None, None) => ("both_unreachable", None, None, None, None, None, None),
                _ => ("reachability_mismatch", None, None, None, None, None, None),
            };
        rows.push(serde_json::json!({
            "s": s,
            "t": t,
            "status": status,
            "uni_cost": uni_cost,
            "alt_cost": alt_cost,
            "bi_cost": bi_cost,
            "uni_settled": uni_set,
            "alt_settled": alt_set,
            "bi_settled": bi_set,
            "uni_s": uni_s,
            "alt_s": alt_s,
            "bi_s": bi_s,
        }));
    }
    let compared = rows
        .iter()
        .filter(|r| r.get("uni_settled").and_then(|x| x.as_u64()).is_some())
        .count();
    let out = serde_json::json!({
        "ok": true,
        "graph": path.display().to_string(),
        "nodes": n,
        "edges": eg.edges.len(),
        "landmarks": alt.landmarks.len(),
        "landmark_ids": alt.landmarks,
        "preprocess_s": preprocess_s,
        "pairs_requested": pairs,
        "pairs_compared": compared,
        "cost_equal": equal,
        "uni_settled_sum": uni_settled_sum,
        "alt_settled_sum": alt_settled_sum,
        "bi_settled_sum": bi_settled_sum,
        "settled_ratio_alt_over_uni": if uni_settled_sum > 0 {
            alt_settled_sum as f64 / uni_settled_sum as f64
        } else {
            0.0
        },
        "settled_ratio_bi_over_uni": if uni_settled_sum > 0 {
            bi_settled_sum as f64 / uni_settled_sum as f64
        } else {
            0.0
        },
        "uni_query_s_sum": uni_s_sum,
        "alt_query_s_sum": alt_s_sum,
        "bi_query_s_sum": bi_s_sum,
        "landmark_table_bytes_est": alt.landmarks.len() * n * 8,
        "rows": rows,
        "note": "In-process DE uni/bi/ALT research; preprocess excluded from query sums. Oneway::No expands both ways. landmark_table_bytes_est = L*N*8 (f64).",
    });
    println!("{out}");
    ExitCode::SUCCESS
}

fn cmd_bench_dijkstra(mut args: impl Iterator<Item = String>) -> ExitCode {
    let mut side: usize = 200;
    let mut mode = String::from("uni");
    let mut repeats: usize = 1;
    let mut landmarks: usize = 8;
    while let Some(a) = args.next() {
        match (a.as_str(), args.next()) {
            ("--side", Some(v)) => {
                side = match v.parse() {
                    Ok(v) if v >= 2 => v,
                    _ => {
                        eprintln!("bad --side");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--mode", Some(v)) => {
                mode = v;
            }
            ("--repeats", Some(v)) => {
                repeats = match v.parse() {
                    Ok(v) if v >= 1 => v,
                    _ => {
                        eprintln!("bad --repeats");
                        return ExitCode::from(2);
                    }
                };
            }
            ("--landmarks", Some(v)) => {
                landmarks = match v.parse() {
                    Ok(v) if v >= 1 => v,
                    _ => {
                        eprintln!("bad --landmarks");
                        return ExitCode::from(2);
                    }
                };
            }
            _ => {
                eprintln!(
                    "usage: bench-dijkstra --side N [--mode uni|bi|alt] [--repeats N] [--landmarks N]"
                );
                return ExitCode::from(2);
            }
        }
    }
    let nodes = side * side;
    let mut edges = Vec::new();
    let nid = |x: usize, y: usize| y * side + x;
    for y in 0..side {
        for x in 0..side {
            let u = nid(x, y);
            if x + 1 < side {
                let v = nid(x + 1, y);
                edges.push((u, v, 1.0));
                edges.push((v, u, 1.0));
            }
            if y + 1 < side {
                let v = nid(x, y + 1);
                edges.push((u, v, 1.0));
                edges.push((v, u, 1.0));
            }
        }
    }
    let g = Digraph::from_edges(nodes, &edges);
    let alt = if mode == "alt" {
        Some(meridian_geo::AltTable::build(&g, landmarks, 0))
    } else {
        None
    };
    // Warmup once
    let _ = match mode.as_str() {
        "bi" | "bidirectional" => g.shortest_path_bidirectional(0, nodes - 1),
        "alt" => meridian_geo::shortest_path_alt(&g, alt.as_ref().unwrap(), 0, nodes - 1),
        _ => g.shortest_path(0, nodes - 1),
    };
    let t0 = std::time::Instant::now();
    let mut last = None;
    for _ in 0..repeats {
        last = match mode.as_str() {
            "bi" | "bidirectional" => g.shortest_path_bidirectional(0, nodes - 1),
            "alt" => meridian_geo::shortest_path_alt(&g, alt.as_ref().unwrap(), 0, nodes - 1),
            _ => g.shortest_path(0, nodes - 1),
        };
    }
    let elapsed = t0.elapsed().as_secs_f64();
    let (cost, path_len) = match last {
        Some((c, p)) => (c, p.len()),
        None => {
            eprintln!("unreachable");
            return ExitCode::from(1);
        }
    };
    let out = serde_json::json!({
        "side": side,
        "nodes": nodes,
        "edges": edges.len(),
        "mode": mode,
        "repeats": repeats,
        "landmarks": if mode == "alt" { landmarks } else { 0 },
        "elapsed_s": elapsed,
        "mean_s": elapsed / repeats as f64,
        "cost": cost,
        "path_len": path_len,
        "preprocess_included": false,
    });
    println!("{out}");
    ExitCode::SUCCESS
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
    let mode = v.get("mode").and_then(|x| x.as_str()).unwrap_or("uni");
    let landmarks = v.get("landmarks").and_then(|x| x.as_u64()).unwrap_or(4) as usize;
    let seed = v.get("seed").and_then(|x| x.as_u64()).unwrap_or(0) as usize;
    let g = Digraph::from_edges(nodes, &edges);
    let t0 = std::time::Instant::now();
    let result = match mode {
        "bi" | "bidirectional" => g.shortest_path_bidirectional(source, target),
        "alt" => {
            let alt = meridian_geo::AltTable::build(&g, landmarks, seed);
            meridian_geo::shortest_path_alt(&g, &alt, source, target)
        }
        _ => g.shortest_path(source, target),
    };
    let elapsed_s = t0.elapsed().as_secs_f64();
    match result {
        Some((cost, path)) => {
            let out = serde_json::json!({
                "ok": true,
                "mode": mode,
                "cost": cost,
                "path": path,
                "elapsed_s": elapsed_s,
            });
            println!("{out}");
            ExitCode::SUCCESS
        }
        None => {
            let out = serde_json::json!({
                "ok": false,
                "mode": mode,
                "error": "unreachable",
                "elapsed_s": elapsed_s,
            });
            println!("{out}");
            ExitCode::SUCCESS
        }
    }
}
