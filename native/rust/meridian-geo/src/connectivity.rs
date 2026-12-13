//! Undirected connected-component analysis for road graphs.
//!
//! Treats each edge as bidirectional for connectivity (ignores oneway).
//! Useful for spotting islands after ingestion / remapping.

use crate::edge_route::EdgeGraph;
use std::cmp::Reverse;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ComponentStats {
    pub component_count: usize,
    pub largest_nodes: usize,
    pub largest_fraction: u32, // parts per million of node_count
    pub isolated_nodes: usize,
    pub top_sizes: Vec<usize>,
}

/// Union-find connectivity ignoring oneway (physical undirected graph).
pub fn undirected_components(g: &EdgeGraph) -> ComponentStats {
    let n = g.adj.len();
    let mut parent: Vec<usize> = (0..n).collect();
    let mut rank = vec![0u8; n];

    fn find(parent: &mut [usize], mut x: usize) -> usize {
        while parent[x] != x {
            parent[x] = parent[parent[x]];
            x = parent[x];
        }
        x
    }
    fn unite(parent: &mut [usize], rank: &mut [u8], a: usize, b: usize) {
        let mut ra = find(parent, a);
        let mut rb = find(parent, b);
        if ra == rb {
            return;
        }
        if rank[ra] < rank[rb] {
            std::mem::swap(&mut ra, &mut rb);
        }
        parent[rb] = ra;
        if rank[ra] == rank[rb] {
            rank[ra] = rank[ra].saturating_add(1);
        }
    }

    for e in &g.edges {
        if e.from < n && e.to < n {
            unite(&mut parent, &mut rank, e.from, e.to);
        }
    }

    let mut sizes = vec![0usize; n];
    for i in 0..n {
        let r = find(&mut parent, i);
        sizes[r] += 1;
    }
    let mut top: Vec<usize> = sizes.into_iter().filter(|&s| s > 0).collect();
    top.sort_by_key(|&s| Reverse(s));
    let component_count = top.len();
    let largest = top.first().copied().unwrap_or(0);
    let isolated_nodes = top.iter().filter(|&&s| s == 1).count();
    let largest_fraction = if n == 0 {
        0
    } else {
        ((largest as u128 * 1_000_000) / n as u128) as u32
    };
    ComponentStats {
        component_count,
        largest_nodes: largest,
        largest_fraction,
        isolated_nodes,
        top_sizes: top.into_iter().take(16).collect(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::edge_route::{Edge, EdgeGraph};

    #[test]
    fn two_islands() {
        // 0-1 and 2-3
        let g = EdgeGraph::from_edges(
            4,
            vec![
                Edge::bidirectional(1, 0, 1, 10.0),
                Edge::bidirectional(2, 2, 3, 10.0),
            ],
        );
        let s = undirected_components(&g);
        assert_eq!(s.component_count, 2);
        assert_eq!(s.largest_nodes, 2);
        assert_eq!(s.isolated_nodes, 0);
        assert_eq!(s.top_sizes, vec![2, 2]);
    }

    #[test]
    fn isolated_node_counts() {
        let g = EdgeGraph::from_edges(
            3,
            vec![Edge::bidirectional(1, 0, 1, 5.0)],
        );
        let s = undirected_components(&g);
        assert_eq!(s.component_count, 2); // {0,1} and {2}
        assert_eq!(s.isolated_nodes, 1);
        assert_eq!(s.largest_nodes, 2);
    }
}
