//! Meridian geospatial kernels (experimental).
//!
//! Surfaces:
//! - great-circle distance matching `meridian.search.rank._haversine_m`
//! - node-to-node Dijkstra on a directed weighted CSR graph
//! - edge-fraction shortest path (first slice; see `edge_route`)
//!
//! This crate is not yet wired into production services.

mod alt;
mod antimeridian;
mod bbox;
mod ch;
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
pub use alt::{shortest_path_alt, shortest_path_alt_stats, AltTable};
pub use ch::{
    contract_order_by_edge_difference, contract_with_witnesses, dijkstra as ch_dijkstra,
    edge_difference, parity_report as ch_parity_report, query_up_down,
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

    /// Build a distance Digraph from an [`EdgeGraph`] (MRGBIN / edge-route).
    ///
    /// ``Oneway::No`` expands to both directed arcs (TIGER unknown→both
    /// research convention). Does not invent directionality metadata.
    pub fn from_edge_graph(g: &EdgeGraph) -> Self {
        let n = g.adj.len();
        let mut edges = Vec::with_capacity(g.edges.len() * 2);
        for e in &g.edges {
            match e.oneway {
                Oneway::No => {
                    edges.push((e.from, e.to, e.length_m));
                    edges.push((e.to, e.from, e.length_m));
                }
                Oneway::Forward => edges.push((e.from, e.to, e.length_m)),
                Oneway::Reverse => edges.push((e.to, e.from, e.length_m)),
            }
        }
        Self::from_edges(n, &edges)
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
        self.shortest_path_stats(source, target)
            .map(|(c, p, _)| (c, p))
    }

    /// Point-to-point Dijkstra with early exit; `settled` counts first pops.
    pub fn shortest_path_stats(
        &self,
        source: usize,
        target: usize,
    ) -> Option<(f64, Vec<usize>, u64)> {
        let n = self.adj.len();
        assert!(source < n && target < n);
        if source == target {
            return Some((0.0, vec![source], 0));
        }
        let mut dist = vec![f64::INFINITY; n];
        let mut prev = vec![None; n];
        dist[source] = 0.0;
        let mut heap = BinaryHeap::new();
        heap.push(State {
            cost: 0.0,
            node: source,
        });
        let mut settled: u64 = 0;
        while let Some(State { cost, node }) = heap.pop() {
            if cost > dist[node] {
                continue;
            }
            settled += 1;
            if node == target {
                let mut path = vec![target];
                let mut cur = target;
                while cur != source {
                    cur = prev[cur]?;
                    path.push(cur);
                }
                path.reverse();
                return Some((dist[target], path, settled));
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
        None
    }

    /// Reverse adjacency: `(from_node, weight)` for each inbound arc.
    pub fn reverse_adj(&self) -> Vec<Vec<(usize, f64)>> {
        let n = self.adj.len();
        let mut rev = vec![Vec::new(); n];
        for (u, outs) in self.adj.iter().enumerate() {
            for &(v, w) in outs {
                rev[v].push((u, w));
            }
        }
        rev
    }

    /// Bidirectional Dijkstra. Same cost as [`Self::shortest_path`]; often
    /// expands fewer nodes on long undirected-like corridors. Path is
    /// reconstructed through the meeting node.
    ///
    /// Meeting criterion: expand the side with the smaller frontier min;
    /// stop when the best meeting cost cannot improve (classic µ prune).
    pub fn shortest_path_bidirectional(
        &self,
        source: usize,
        target: usize,
    ) -> Option<(f64, Vec<usize>)> {
        self.shortest_path_bidirectional_stats(source, target)
            .map(|(c, p, _)| (c, p))
    }

    /// Bidirectional Dijkstra with settled-node count (fwd+rev first pops).
    pub fn shortest_path_bidirectional_stats(
        &self,
        source: usize,
        target: usize,
    ) -> Option<(f64, Vec<usize>, u64)> {
        let n = self.adj.len();
        assert!(source < n && target < n);
        if source == target {
            return Some((0.0, vec![source], 0));
        }
        let rev = self.reverse_adj();

        let mut dist_f = vec![f64::INFINITY; n];
        let mut dist_b = vec![f64::INFINITY; n];
        let mut prev_f = vec![None; n];
        let mut prev_b = vec![None; n];
        dist_f[source] = 0.0;
        dist_b[target] = 0.0;

        let mut heap_f = BinaryHeap::new();
        let mut heap_b = BinaryHeap::new();
        heap_f.push(State {
            cost: 0.0,
            node: source,
        });
        heap_b.push(State {
            cost: 0.0,
            node: target,
        });

        let mut best = f64::INFINITY;
        let mut meet: Option<usize> = None;
        let mut settled: u64 = 0;

        while !heap_f.is_empty() || !heap_b.is_empty() {
            let expand_fwd = match (heap_f.peek(), heap_b.peek()) {
                (Some(a), Some(b)) => a.cost <= b.cost,
                (Some(_), None) => true,
                (None, Some(_)) => false,
                (None, None) => break,
            };

            if expand_fwd {
                let Some(State { cost, node }) = heap_f.pop() else {
                    break;
                };
                if cost > dist_f[node] {
                    continue;
                }
                settled += 1;
                if dist_b[node].is_finite() {
                    let cand = cost + dist_b[node];
                    if cand < best {
                        best = cand;
                        meet = Some(node);
                    }
                }
                for &(nxt, w) in &self.adj[node] {
                    let nd = cost + w;
                    if nd < dist_f[nxt] {
                        dist_f[nxt] = nd;
                        prev_f[nxt] = Some(node);
                        heap_f.push(State {
                            cost: nd,
                            node: nxt,
                        });
                    }
                }
            } else {
                let Some(State { cost, node }) = heap_b.pop() else {
                    break;
                };
                if cost > dist_b[node] {
                    continue;
                }
                settled += 1;
                if dist_f[node].is_finite() {
                    let cand = cost + dist_f[node];
                    if cand < best {
                        best = cand;
                        meet = Some(node);
                    }
                }
                for &(prv, w) in &rev[node] {
                    let nd = cost + w;
                    if nd < dist_b[prv] {
                        dist_b[prv] = nd;
                        prev_b[prv] = Some(node);
                        heap_b.push(State {
                            cost: nd,
                            node: prv,
                        });
                    }
                }
            }

            let front_f = heap_f.peek().map(|s| s.cost).unwrap_or(f64::INFINITY);
            let front_b = heap_b.peek().map(|s| s.cost).unwrap_or(f64::INFINITY);
            if front_f + front_b >= best && meet.is_some() {
                break;
            }
        }

        let meet = meet?;
        if !best.is_finite() {
            return None;
        }
        let mut left = vec![meet];
        let mut cur = meet;
        while cur != source {
            cur = prev_f[cur]?;
            left.push(cur);
        }
        left.reverse();
        let mut right = Vec::new();
        cur = meet;
        while cur != target {
            cur = prev_b[cur]?;
            right.push(cur);
        }
        left.extend(right);
        Some((best, left, settled))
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

    #[test]
    fn bidirectional_matches_unidirectional() {
        let g = Digraph::from_edges(
            5,
            &[
                (0, 1, 10.0),
                (1, 2, 10.0),
                (2, 3, 10.0),
                (3, 4, 10.0),
                (0, 4, 100.0),
                (1, 3, 50.0),
            ],
        );
        for s in 0..5 {
            for t in 0..5 {
                let a = g.shortest_path(s, t);
                let b = g.shortest_path_bidirectional(s, t);
                match (a, b) {
                    (None, None) => {}
                    (Some((ca, _)), Some((cb, pb))) => {
                        assert!(
                            (ca - cb).abs() < 1e-9,
                            "cost mismatch {s}->{t}: uni={ca} bi={cb}"
                        );
                        // Path cost must reconstruct
                        let mut walk = 0.0;
                        for w in pb.windows(2) {
                            let edge = g.adj[w[0]]
                                .iter()
                                .find(|(v, _)| *v == w[1])
                                .map(|(_, wt)| *wt)
                                .expect("edge");
                            walk += edge;
                        }
                        assert!((walk - cb).abs() < 1e-9);
                    }
                    (x, y) => panic!("reachability mismatch {s}->{t}: {x:?} vs {y:?}"),
                }
            }
        }
    }

    #[test]
    fn bidirectional_directed_oneway() {
        // 0→1→2 only; reverse unreachable
        let g = Digraph::from_edges(3, &[(0, 1, 5.0), (1, 2, 7.0)]);
        let (c, p) = g.shortest_path_bidirectional(0, 2).unwrap();
        assert!((c - 12.0).abs() < 1e-9);
        assert_eq!(p, vec![0, 1, 2]);
        assert!(g.shortest_path_bidirectional(2, 0).is_none());
    }
}
