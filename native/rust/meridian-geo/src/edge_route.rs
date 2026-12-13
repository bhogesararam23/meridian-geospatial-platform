//! Edge-fraction shortest path (distance objective, bidirectional edges).
//!
//! First slice toward Python `RoutingGraph.route` parity. No turn
//! restrictions, no oneway tri-state, no speed costs yet.

use std::cmp::Ordering;
use std::collections::BinaryHeap;

#[derive(Clone, Debug)]
pub struct Edge {
    pub id: u64,
    pub from: usize,
    pub to: usize,
    pub length_m: f64,
}

#[derive(Clone, Debug)]
pub struct EdgeGraph {
    pub edges: Vec<Edge>,
    /// node -> list of (edge_index, to_node, forward?)
    pub adj: Vec<Vec<(usize, usize, bool)>>,
}

impl EdgeGraph {
    pub fn from_edges(node_count: usize, edges: Vec<Edge>) -> Self {
        let mut adj = vec![Vec::new(); node_count];
        for (i, e) in edges.iter().enumerate() {
            assert!(e.from < node_count && e.to < node_count);
            assert!(e.length_m.is_finite() && e.length_m >= 0.0);
            adj[e.from].push((i, e.to, true));
            adj[e.to].push((i, e.from, false));
        }
        Self { edges, adj }
    }

    /// Shortest path by length between mid-edge snaps.
    /// `fraction` is along canonical from→to geometry in [0,1].
    pub fn route(
        &self,
        start_edge: usize,
        start_frac: f64,
        goal_edge: usize,
        goal_frac: f64,
    ) -> Option<(f64, Vec<u64>)> {
        let sf = start_frac.clamp(0.0, 1.0);
        let gf = goal_frac.clamp(0.0, 1.0);
        if start_edge == goal_edge {
            let span = (gf - sf).abs();
            let cost = self.edges[start_edge].length_m * span;
            return Some((cost, vec![self.edges[start_edge].id]));
        }

        // Dijkstra over nodes, seeded from start-edge exits.
        let n = self.adj.len();
        let mut dist = vec![f64::INFINITY; n];
        let mut prev_edge: Vec<Option<usize>> = vec![None; n];
        let mut prev_node: Vec<Option<usize>> = vec![None; n];
        let mut heap = BinaryHeap::new();

        let se = &self.edges[start_edge];
        // forward exit (to): remaining (1-sf)
        let c_f = se.length_m * (1.0 - sf);
        if c_f >= 0.0 {
            dist[se.to] = c_f;
            prev_edge[se.to] = Some(start_edge);
            heap.push(State {
                cost: c_f,
                node: se.to,
            });
        }
        // reverse exit (from): remaining sf
        let c_b = se.length_m * sf;
        if c_b >= 0.0 && c_b < dist[se.from] {
            dist[se.from] = c_b;
            prev_edge[se.from] = Some(start_edge);
            heap.push(State {
                cost: c_b,
                node: se.from,
            });
        }

        let ge = &self.edges[goal_edge];
        let mut best: Option<(f64, usize, bool)> = None; // cost, via_node, entered_forward

        while let Some(State { cost, node }) = heap.pop() {
            if cost > dist[node] {
                continue;
            }
            // Can we finish onto the goal edge from this node?
            if node == ge.from {
                let finish = cost + ge.length_m * gf;
                if best.map(|b| finish < b.0).unwrap_or(true) {
                    best = Some((finish, node, true));
                }
            }
            if node == ge.to {
                let finish = cost + ge.length_m * (1.0 - gf);
                if best.map(|b| finish < b.0).unwrap_or(true) {
                    best = Some((finish, node, false));
                }
            }
            for &(ei, nxt, _fwd) in &self.adj[node] {
                if ei == start_edge && (node == se.from || node == se.to) {
                    // do not immediately re-traverse start as expansion seed artifact
                }
                let w = self.edges[ei].length_m;
                let nd = cost + w;
                if nd < dist[nxt] {
                    dist[nxt] = nd;
                    prev_edge[nxt] = Some(ei);
                    prev_node[nxt] = Some(node);
                    heap.push(State { cost: nd, node: nxt });
                }
            }
        }

        let (total, via, _) = best?;
        // Reconstruct edge id path: start_edge ... via ... goal_edge
        let mut edge_ids = Vec::new();
        let mut cur = via;
        let mut chain = Vec::new();
        while let Some(ei) = prev_edge[cur] {
            chain.push(ei);
            if ei == start_edge {
                break;
            }
            cur = prev_node[cur]?;
        }
        chain.reverse();
        for ei in chain {
            edge_ids.push(self.edges[ei].id);
        }
        edge_ids.push(ge.id);
        Some((total, edge_ids))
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

    fn line_graph() -> EdgeGraph {
        // 0 --e0-- 1 --e1-- 2
        EdgeGraph::from_edges(
            3,
            vec![
                Edge {
                    id: 10,
                    from: 0,
                    to: 1,
                    length_m: 100.0,
                },
                Edge {
                    id: 11,
                    from: 1,
                    to: 2,
                    length_m: 100.0,
                },
            ],
        )
    }

    #[test]
    fn same_edge_mid() {
        let g = line_graph();
        let (c, path) = g.route(0, 0.2, 0, 0.7).unwrap();
        assert!((c - 50.0).abs() < 1e-9);
        assert_eq!(path, vec![10]);
    }

    #[test]
    fn across_two_edges() {
        let g = line_graph();
        // start mid e0 toward node1, goal mid e1
        let (c, path) = g.route(0, 0.5, 1, 0.5).unwrap();
        // 50 + 50 = 100
        assert!((c - 100.0).abs() < 1e-6, "cost={c}");
        assert_eq!(path, vec![10, 11]);
    }
}
