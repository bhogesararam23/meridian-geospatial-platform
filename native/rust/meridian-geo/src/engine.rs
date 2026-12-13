//! Integrated spatial engine facade over existing kernels.
//!
//! Prefer calling this module from future FFI / batch workers instead of
//! spawning one CLI subcommand per kernel. Individual modules remain the
//! source of truth for algorithms; this facade only groups common workflows.

use crate::alt::{shortest_path_alt, AltTable};
use crate::ch::{
    contract_order_by_edge_difference, contract_with_witnesses, query_up_down,
};
use crate::clip::Aabb;
use crate::connectivity::{
    degree_stats, strongly_connected_components, undirected_components, ComponentStats,
    DegreeStats,
};
use crate::edge_route::{Edge, EdgeGraph, Objective, Oneway, RouteResult};
use crate::ring::{point_in_polygon_class, signed_area};
use crate::terrain::{
    aspect_deg as terrain_aspect_deg, hillshade as terrain_hillshade,
    slope_deg as terrain_slope_deg,
};
use crate::webmerc::{tile_bounds_deg as webmerc_tile_bounds_deg, tile_xy as webmerc_tile_xy};
use crate::{
    coords_aabb, corridor_aabb_geodesic, densify_geodesic, filter_points_in_aabb,
    filter_points_in_boxes, filter_points_in_radius_ex, haversine_m, overlaps_any,
    split_antimeridian_bbox, Digraph,
};

/// Batch haversine distances (metres) for `[lon1,lat1,lon2,lat2]` rows.
pub fn distances_m(pairs: &[[f64; 4]]) -> Vec<f64> {
    pairs
        .iter()
        .map(|p| haversine_m(p[0], p[1], p[2], p[3]))
        .collect()
}

/// Corridor AABB after geodesic densification (captures GC latitude bulge).
pub fn corridor_bbox(coords: &[[f64; 2]], max_step_m: f64) -> Option<Aabb> {
    corridor_aabb_geodesic(coords, max_step_m)
}

/// Densify then return both the densified polyline and its AABB.
pub fn densify_and_bbox(
    coords: &[[f64; 2]],
    max_step_m: f64,
) -> (Vec<[f64; 2]>, Option<Aabb>) {
    let dense = densify_geodesic(coords, max_step_m);
    let bb = coords_aabb(&dense);
    (dense, bb)
}

/// Point-in-radius with optional AABB prefilter (same semantics as CLI).
pub fn filter_radius(
    points: &[(f64, f64)],
    lon: f64,
    lat: f64,
    radius_m: f64,
    prefilter: bool,
) -> Vec<usize> {
    filter_points_in_radius_ex(points, lon, lat, radius_m, prefilter)
}

/// Inclusive AABB filter (non-wrapping box).
pub fn filter_aabb(points: &[(f64, f64)], bb: Aabb) -> Vec<usize> {
    filter_points_in_aabb(points, bb)
}

/// Multi-box filter (e.g. after antimeridian split).
pub fn filter_boxes(points: &[(f64, f64)], boxes: &[Aabb]) -> Vec<usize> {
    filter_points_in_boxes(points, boxes)
}

/// Doc bbox vs query boxes (search retrieve prefilter).
pub fn doc_overlaps(doc: Aabb, boxes: &[Aabb]) -> bool {
    overlaps_any(doc, boxes)
}

/// Split a possibly wrapping lon/lat bbox into non-wrapping AABBs.
pub fn split_query_bbox(min_lon: f64, min_lat: f64, max_lon: f64, max_lat: f64) -> Vec<Aabb> {
    split_antimeridian_bbox(min_lon, min_lat, max_lon, max_lat)
}

/// Node-to-node path using unidirectional Dijkstra (reference).
pub fn route_nodes(
    node_count: usize,
    edges: &[(usize, usize, f64)],
    source: usize,
    target: usize,
) -> Option<(f64, Vec<usize>)> {
    Digraph::from_edges(node_count, edges).shortest_path(source, target)
}

/// Node-to-node path using bidirectional Dijkstra (same cost, research path).
pub fn route_nodes_bidirectional(
    node_count: usize,
    edges: &[(usize, usize, f64)],
    source: usize,
    target: usize,
) -> Option<(f64, Vec<usize>)> {
    Digraph::from_edges(node_count, edges).shortest_path_bidirectional(source, target)
}

/// Node-to-node path using ALT A* after building ``landmark_count`` landmarks.
pub fn route_nodes_alt(
    node_count: usize,
    edges: &[(usize, usize, f64)],
    source: usize,
    target: usize,
    landmark_count: usize,
    seed: usize,
) -> Option<(f64, Vec<usize>)> {
    let g = Digraph::from_edges(node_count, edges);
    let alt = AltTable::build(&g, landmark_count, seed);
    shortest_path_alt(&g, &alt, source, target)
}

/// Toy undirected CH query (research only — not production-wired).
///
/// Builds an undirected adjacency from ``edges`` (both directions),
/// contracts with edge-difference order, and runs up/down CH query.
pub fn route_nodes_ch_research(
    node_count: usize,
    edges: &[(usize, usize, f64)],
    source: usize,
    target: usize,
) -> Option<f64> {
    let mut adj: Vec<Vec<(usize, f64)>> = vec![Vec::new(); node_count];
    for &(u, v, w) in edges {
        if u >= node_count || v >= node_count || !w.is_finite() {
            continue;
        }
        adj[u].push((v, w));
        adj[v].push((u, w));
    }
    let order = contract_order_by_edge_difference(&adj);
    let (up, down, _) = contract_with_witnesses(&adj, &order);
    query_up_down(&up, &down, source, target)
}

/// Build an [`EdgeGraph`] from ``(id, from, to, length_m, oneway)`` rows.
///
/// ``oneway``: 0 = both, 1 = forward-only, 2 = reverse-only. Unknown
/// directionality is not invented here — callers must map source semantics
/// before encoding.
pub fn edge_graph_from_rows(
    node_count: usize,
    rows: &[(u64, usize, usize, f64, u8)],
) -> EdgeGraph {
    let edges: Vec<Edge> = rows
        .iter()
        .map(|&(id, from, to, length_m, ow)| Edge {
            id,
            from,
            to,
            length_m,
            oneway: match ow {
                1 => Oneway::Forward,
                2 => Oneway::Reverse,
                _ => Oneway::No,
            },
            road_class: "S1400".into(),
            maxspeed_kmh: None,
        })
        .collect();
    EdgeGraph::from_edges(node_count, edges)
}

/// Edge-fraction shortest path (distance objective) via the integrated engine.
pub fn route_edge_fraction(
    g: &EdgeGraph,
    start_edge: usize,
    start_frac: f64,
    goal_edge: usize,
    goal_frac: f64,
) -> Option<(f64, Vec<u64>)> {
    g.route(start_edge, start_frac, goal_edge, goal_frac)
}

/// Edge-fraction path with objective and optional turn detail.
pub fn route_edge_fraction_detailed(
    g: &EdgeGraph,
    start_edge: usize,
    start_frac: f64,
    goal_edge: usize,
    goal_frac: f64,
    objective: Objective,
) -> Option<RouteResult> {
    g.route_objective_detailed(start_edge, start_frac, goal_edge, goal_frac, objective)
}

/// Ring geometry validation (finite coords, ≥3 distinct vertices).
///
/// Returns `(ok, codes)` where codes may include `too_few_vertices`,
/// `non_finite`, `zero_area`. Does not invent topology repairs.
pub fn validate_ring(ring: &[[f64; 2]]) -> (bool, Vec<&'static str>) {
    let mut codes = Vec::new();
    let n = if ring.first() == ring.last() && ring.len() > 1 {
        ring.len() - 1
    } else {
        ring.len()
    };
    if n < 3 {
        codes.push("too_few_vertices");
    }
    for p in ring.iter().take(n) {
        if !p[0].is_finite() || !p[1].is_finite() {
            codes.push("non_finite");
            break;
        }
    }
    if n >= 3 && signed_area(&ring[..n.min(ring.len())]).abs() == 0.0 {
        // Use full ring for shoelace (handles closed rings).
        if signed_area(ring).abs() == 0.0 {
            codes.push("zero_area");
        }
    }
    (codes.is_empty(), codes)
}

/// PIP class facade: `"boundary"` | `"inside"` | `"outside"`.
pub fn point_in_polygon(
    x: f64,
    y: f64,
    exterior: &[[f64; 2]],
    holes: &[&[[f64; 2]]],
    eps: f64,
) -> &'static str {
    point_in_polygon_class(x, y, exterior, holes, eps)
}

/// Web Mercator tile containing ``(lon, lat)`` at zoom ``z``.
pub fn tile_xy(lon: f64, lat: f64, z: u32) -> (u32, u32) {
    webmerc_tile_xy(lon, lat, z)
}

/// Lon/lat bounds ``(west, south, east, north)`` for XYZ tile ``(z, x, y)``.
pub fn tile_bounds(z: u32, x: u32, y: u32) -> Option<(f64, f64, f64, f64)> {
    webmerc_tile_bounds_deg(z, x, y).map(|b| (b[0], b[1], b[2], b[3]))
}

/// Undirected connected-component stats (ignores oneway).
pub fn graph_undirected_components(g: &EdgeGraph) -> ComponentStats {
    undirected_components(g)
}

/// Strongly connected component stats (respects oneway arcs).
pub fn graph_strongly_connected(g: &EdgeGraph) -> ComponentStats {
    strongly_connected_components(g)
}

/// In/out degree stats over directed arcs.
pub fn graph_degree_stats(g: &EdgeGraph) -> DegreeStats {
    degree_stats(g)
}

/// Horn slope degrees for a dense `h×w` elevation grid (edges NODATA).
pub fn terrain_slope(
    elev: &[f64],
    h: usize,
    w: usize,
    csx: f64,
    csy: f64,
) -> Vec<f32> {
    terrain_slope_deg(elev, h, w, csx, csy)
}

/// Horn aspect degrees (clockwise from north) for a dense elevation grid.
pub fn terrain_aspect(
    elev: &[f64],
    h: usize,
    w: usize,
    csx: f64,
    csy: f64,
) -> Vec<f32> {
    terrain_aspect_deg(elev, h, w, csx, csy)
}

/// Hillshade 0..1 for a dense elevation grid (azimuth/altitude degrees).
pub fn terrain_hillshade_grid(
    elev: &[f64],
    h: usize,
    w: usize,
    csx: f64,
    csy: f64,
    azimuth_deg: f64,
    altitude_deg: f64,
) -> Vec<f32> {
    terrain_hillshade(elev, h, w, csx, csy, azimuth_deg, altitude_deg)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn distances_batch() {
        let d = distances_m(&[[0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0]]);
        assert_eq!(d[0], 0.0);
        assert!(d[1] > 100_000.0);
    }

    #[test]
    fn densify_and_bbox_poleward() {
        let (_pts, bb) = densify_and_bbox(&[[-10.0, 60.0], [10.0, 60.0]], 5_000.0);
        let bb = bb.expect("bbox");
        assert!(bb.max_y > 60.0 + 1e-4);
    }

    #[test]
    fn route_nodes_uni_bi_alt_agree() {
        let edges = [(0usize, 1, 1.0), (1, 2, 1.0), (2, 3, 1.0), (0, 3, 10.0)];
        let a = route_nodes(4, &edges, 0, 3).unwrap();
        let b = route_nodes_bidirectional(4, &edges, 0, 3).unwrap();
        let c = route_nodes_alt(4, &edges, 0, 3, 2, 0).unwrap();
        assert!((a.0 - 3.0).abs() < 1e-9);
        assert!((b.0 - a.0).abs() < 1e-9);
        assert!((c.0 - a.0).abs() < 1e-9);
    }

    #[test]
    fn route_nodes_ch_research_matches_dijkstra() {
        let edges = [(0usize, 1, 1.0), (1, 2, 1.0), (2, 3, 1.0)];
        let a = route_nodes(4, &edges, 0, 3).unwrap();
        let ch = route_nodes_ch_research(4, &edges, 0, 3).unwrap();
        assert!((a.0 - ch).abs() < 1e-9);
    }

    #[test]
    fn route_edge_fraction_line() {
        let g = edge_graph_from_rows(
            3,
            &[(1, 0, 1, 100.0, 0), (2, 1, 2, 100.0, 0)],
        );
        let (cost, path) = route_edge_fraction(&g, 0, 0.0, 1, 1.0).unwrap();
        assert!((cost - 200.0).abs() < 1e-6);
        assert_eq!(path, vec![1, 2]);
        let detailed = route_edge_fraction_detailed(
            &g, 0, 0.5, 1, 0.5, Objective::Shortest,
        )
        .unwrap();
        assert!((detailed.cost - 100.0).abs() < 1e-6);
    }

    #[test]
    fn route_edge_fraction_respects_forward_oneway() {
        let g = edge_graph_from_rows(
            2,
            &[(1, 0, 1, 50.0, 1)], // forward-only
        );
        // Start/goal mid-edge traveling with the oneway should succeed.
        assert!(route_edge_fraction(&g, 0, 0.0, 0, 1.0).is_some());
    }

    #[test]
    fn validate_ring_and_pip() {
        let square = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]];
        let (ok, codes) = validate_ring(&square);
        assert!(ok, "{codes:?}");
        assert_eq!(point_in_polygon(0.5, 0.5, &square, &[], 1e-9), "inside");
        assert_eq!(point_in_polygon(0.0, 0.0, &square, &[], 1e-9), "boundary");
        let bad = [[0.0, 0.0], [1.0, f64::NAN]];
        let (ok2, c2) = validate_ring(&bad);
        assert!(!ok2);
        assert!(c2.contains(&"too_few_vertices") || c2.contains(&"non_finite"));
    }

    #[test]
    fn tile_xy_and_graph_components() {
        let (x, y) = tile_xy(0.0, 0.0, 1);
        assert_eq!((x, y), (1, 1));
        let (w, s, e, n) = tile_bounds(1, 1, 1).expect("in-range tile");
        assert!(w < e && s < n);
        assert!(w >= -180.0 && e <= 180.0);
        let g = edge_graph_from_rows(
            4,
            &[(1, 0, 1, 1.0, 0), (2, 1, 2, 1.0, 0)],
        );
        let u = graph_undirected_components(&g);
        assert_eq!(u.component_count, 2); // {0,1,2} and {3}
    }
}
