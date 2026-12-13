//! Meridian geospatial kernels (experimental).
//!
//! Surfaces:
//! - great-circle distance matching `meridian.search.rank._haversine_m`
//! - node-to-node Dijkstra on a directed weighted CSR graph
//! - edge-fraction shortest path (first slice; see `edge_route`)
//!
//! This crate is not yet wired into production services.

mod antimeridian;
mod bbox;
mod clip;
pub mod engine;
mod connectivity;
mod destination;
mod midpoint;
mod radius_bbox;
mod length;
mod track;
mod rhumb;
mod densify;
mod sphere_area;
mod stats;
mod geohash;
mod terrain;
mod edge_route;
pub mod mrgbin;
mod ndvi;
mod normalize;
mod resample;
mod ring;
mod simplify;
mod webmerc;

pub use antimeridian::{normalize_lon, split_bbox as split_antimeridian_bbox};
pub use bbox::{
    coords_aabb, filter_points_in_aabb, filter_points_in_boxes, filter_points_in_radius,
    filter_points_in_radius_ex, overlaps_any, point_in_aabb,
};
pub use clip::{clip_polyline, clip_segment, Aabb};
pub use destination::destination_point;
pub use midpoint::midpoint;
pub use radius_bbox::{expand_lonlat_bbox, radius_bbox};
pub use length::{polyline_length_m, polyline_length_m_r, polyline_length_routing_m};
pub use track::{
    along_track_m, closest_on_segment, cross_track_m, interpolate_geodesic,
};
pub use rhumb::{
    interpolate_rhumb, rhumb_bearing_deg, rhumb_destination, rhumb_distance_m,
};
pub use densify::{corridor_aabb_geodesic, densify_geodesic, densify_rhumb};
pub use sphere_area::spherical_ring_area_m2;
pub use stats::finite_minmax_mean;
pub use geohash::{decode as geohash_decode, encode as geohash_encode};
pub use terrain::{
    aspect_deg as terrain_aspect_deg, hillshade as terrain_hillshade,
    slope_deg as terrain_slope_deg, NODATA as TERRAIN_NODATA,
};
pub use connectivity::{
    degree_stats, strongly_connected_components, undirected_components, ComponentStats,
    DegreeStats,
};
pub use edge_route::{
    bearing_deg, bearing_delta_deg, car_speed_kmh, final_bearing_deg,
    parse_nodes_sidecar, parse_restriction_sidecar, turn_kind, Edge, EdgeGraph, Objective,
    Oneway, RouteResult, RouteSegment,
};
pub use ndvi::{normalised_difference as ndvi_normalised_difference, NODATA as NDVI_NODATA};
pub use normalize::normalize_name;
pub use resample::bilinear as resample_bilinear;
pub use ring::{
    flip_y, point_in_polygon, point_in_polygon_class, point_in_ring,
    point_in_ring_winding, point_on_ring_edge, signed_area,
};
pub use simplify::simplify_rdp;
pub use webmerc::{
    aggregate_cells as webmerc_aggregate_cells, coarsen_cells as webmerc_coarsen_cells,
    tile_bounds_deg as webmerc_tile_bounds_deg, tile_xy as webmerc_tile_xy,
    MAX_LAT as WEBMERC_MAX_LAT,
};

use std::cmp::Ordering;
use std::collections::BinaryHeap;

/// Mean Earth radius used by Meridian search ranking haversine (metres).
pub const EARTH_RADIUS_M: f64 = 6_371_000.0;

/// Earth radius used by `meridian.routing.network` (metres).
/// Distinct from [`EARTH_RADIUS_M`] — do not silently unify without an ADR.
pub const EARTH_RADIUS_ROUTING_M: f64 = 6_371_008.8;

/// Great-circle distance in metres (haversine).
///
/// Parity target: `meridian.search.rank._haversine_m`.
pub fn haversine_m(lon1: f64, lat1: f64, lon2: f64, lat2: f64) -> f64 {
    let p1 = lat1.to_radians();
    let p2 = lat2.to_radians();
    let dp = (lat2 - lat1).to_radians();
    let dl = (lon2 - lon1).to_radians();
    let a = (dp / 2.0).sin().powi(2)
        + p1.cos() * p2.cos() * (dl / 2.0).sin().powi(2);
    2.0 * EARTH_RADIUS_M * a.sqrt().asin()
}

/// Batch haversine: each input is `[lon1, lat1, lon2, lat2]`.
pub fn haversine_batch_m(pairs: &[[f64; 4]]) -> Vec<f64> {
    pairs
        .iter()
        .map(|p| haversine_m(p[0], p[1], p[2], p[3]))
        .collect()
}

/// Directed adjacency: for each node, list of `(to_node, weight)`.
#[derive(Clone, Debug)]
pub struct Digraph {
    pub adj: Vec<Vec<(usize, f64)>>,
}

impl Digraph {
    pub fn from_edges(node_count: usize, edges: &[(usize, usize, f64)]) -> Self {
        let mut adj = vec![Vec::new(); node_count];
        for &(u, v, w) in edges {
            assert!(u < node_count && v < node_count, "node out of range");
            assert!(w.is_finite() && w >= 0.0, "weight must be finite >= 0");
            adj[u].push((v, w));
        }
        Self { adj }
    }

    /// Dijkstra shortest-path distances and predecessors from `source`.
    /// Unreachable nodes keep `f64::INFINITY` / `None`.
    pub fn dijkstra(&self, source: usize) -> (Vec<f64>, Vec<Option<usize>>) {
        let n = self.adj.len();
        assert!(source < n);
        let mut dist = vec![f64::INFINITY; n];
        let mut prev = vec![None; n];
        dist[source] = 0.0;
        let mut heap = BinaryHeap::new();
        heap.push(State {
            cost: 0.0,
            node: source,
        });
        while let Some(State { cost, node }) = heap.pop() {
            if cost > dist[node] {
                continue;
            }
            for &(nxt, w) in &self.adj[node] {
                let nd = cost + w;
                if nd < dist[nxt] {
                    dist[nxt] = nd;
                    prev[nxt] = Some(node);
                    heap.push(State {
                        cost: nd,
                        node: nxt,
                    });
                }
            }
        }
        (dist, prev)
    }

    pub fn shortest_path(&self, source: usize, target: usize) -> Option<(f64, Vec<usize>)> {
        let (dist, prev) = self.dijkstra(source);
        if !dist[target].is_finite() {
            return None;
        }
        let mut path = vec![target];
        let mut cur = target;
        while cur != source {
            cur = prev[cur]?;
            path.push(cur);
        }
        path.reverse();
        Some((dist[target], path))
    }
}

#[derive(Copy, Clone)]
struct State {
    cost: f64,
    node: usize,
}

impl Eq for State {}
impl PartialEq for State {
    fn eq(&self, other: &Self) -> bool {
        self.cost == other.cost && self.node == other.node
    }
}
impl Ord for State {
    fn cmp(&self, other: &Self) -> Ordering {
        // min-heap via reverse order on cost
        other
            .cost
            .partial_cmp(&self.cost)
            .unwrap_or(Ordering::Equal)
            .then_with(|| self.node.cmp(&other.node))
    }
}
impl PartialOrd for State {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wilmington_dover_order_of_magnitude() {
        // Rough Wilmington → Dover, DE
        let d = haversine_m(-75.55, 39.75, -75.52, 39.16);
        assert!(d > 60_000.0 && d < 70_000.0, "got {d}");
    }

    #[test]
    fn zero_distance() {
        assert!((haversine_m(-75.5, 39.7, -75.5, 39.7)).abs() < 1e-9);
    }

    #[test]
    fn batch_matches_scalar() {
        let pairs = [[-75.5_f64, 39.7, -75.4, 39.8], [0.0, 0.0, 1.0, 0.0]];
        let out = haversine_batch_m(&pairs);
        assert_eq!(out.len(), 2);
        assert!((out[0] - haversine_m(-75.5, 39.7, -75.4, 39.8)).abs() < 1e-9);
    }

    #[test]
    fn dijkstra_line() {
        let g = Digraph::from_edges(3, &[(0, 1, 85.0), (1, 2, 85.0)]);
        let (cost, path) = g.shortest_path(0, 2).expect("path");
        assert!((cost - 170.0).abs() < 1e-9);
        assert_eq!(path, vec![0, 1, 2]);
    }

    #[test]
    fn dijkstra_prefers_shorter() {
        let g = Digraph::from_edges(
            3,
            &[(0, 1, 100.0), (1, 2, 100.0), (0, 2, 50.0)],
        );
        let (cost, path) = g.shortest_path(0, 2).unwrap();
        assert!((cost - 50.0).abs() < 1e-9);
        assert_eq!(path, vec![0, 2]);
    }
}
