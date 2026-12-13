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
}
