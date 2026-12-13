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

/// Directed degree summary for road-graph QC.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct DegreeStats {
    pub nodes: usize,
    pub directed_arcs: usize,
    pub max_out: usize,
    pub max_in: usize,
    /// Nodes with out-degree 0 (cannot leave).
    pub sinks: usize,
    /// Nodes with in-degree 0 (cannot enter).
    pub sources: usize,
    /// Nodes with in=0 and out=0.
    pub isolates: usize,
    /// Nodes with out-degree 1 and in-degree 1 (simple through-nodes).
    pub through_nodes: usize,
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

/// Strongly connected components via iterative Tarjan, respecting oneway arcs.
///
/// Uses `EdgeGraph::adj` (already directed). Detects one-way islands that
/// undirected union-find cannot see. Isolated / unreachable nodes each form
/// their own SCC of size 1.
///
/// Iterative (explicit stack) so large state graphs (e.g. DE ~168k nodes) do
/// not overflow the native call stack.
pub fn strongly_connected_components(g: &EdgeGraph) -> ComponentStats {
    let n = g.adj.len();
    let mut index = 0usize;
    let mut scc_stack: Vec<usize> = Vec::new();
    let mut on_stack = vec![false; n];
    let mut indices = vec![usize::MAX; n];
    let mut lowlink = vec![0usize; n];
    let mut sizes: Vec<usize> = Vec::new();

    // DFS frame: (node, next child index to process)
    enum Frame {
        Enter(usize),
        Resume { v: usize, child_i: usize },
    }

    for start in 0..n {
        if indices[start] != usize::MAX {
            continue;
        }
        let mut dfs: Vec<Frame> = vec![Frame::Enter(start)];
        while let Some(frame) = dfs.pop() {
            match frame {
                Frame::Enter(v) => {
                    if indices[v] != usize::MAX {
                        continue;
                    }
                    indices[v] = index;
                    lowlink[v] = index;
                    index += 1;
                    scc_stack.push(v);
                    on_stack[v] = true;
                    dfs.push(Frame::Resume { v, child_i: 0 });
                }
                Frame::Resume { v, child_i } => {
                    let neighbours = &g.adj[v];
                    if child_i > 0 {
                        // Returned from child at child_i-1
                        let (_ei, w, _) = neighbours[child_i - 1];
                        lowlink[v] = lowlink[v].min(lowlink[w]);
                    }
                    let mut i = child_i;
                    let mut pushed = false;
                    while i < neighbours.len() {
                        let (_ei, w, _) = neighbours[i];
                        i += 1;
                        if indices[w] == usize::MAX {
                            dfs.push(Frame::Resume { v, child_i: i });
                            dfs.push(Frame::Enter(w));
                            pushed = true;
                            break;
                        } else if on_stack[w] {
                            lowlink[v] = lowlink[v].min(indices[w]);
                        }
                    }
                    if pushed {
                        continue;
                    }
                    if lowlink[v] == indices[v] {
                        let mut size = 0usize;
                        loop {
                            let w = scc_stack.pop().expect("tarjan stack");
                            on_stack[w] = false;
                            size += 1;
                            if w == v {
                                break;
                            }
                        }
                        sizes.push(size);
                    }
                }
            }
        }
    }

    sizes.sort_by_key(|&s| Reverse(s));
    let component_count = sizes.len();
    let largest = sizes.first().copied().unwrap_or(0);
    let isolated_nodes = sizes.iter().filter(|&&s| s == 1).count();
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
        top_sizes: sizes.into_iter().take(16).collect(),
    }
}

/// Directed in/out degree histogram summary (respects oneway via `adj`).
pub fn degree_stats(g: &EdgeGraph) -> DegreeStats {
    let n = g.adj.len();
    let mut out_deg = vec![0usize; n];
    let mut in_deg = vec![0usize; n];
    let mut arcs = 0usize;
    for (u, nbrs) in g.adj.iter().enumerate() {
        out_deg[u] = nbrs.len();
        arcs += nbrs.len();
        for &(_ei, v, _) in nbrs {
            if v < n {
                in_deg[v] += 1;
            }
        }
    }
    let mut sinks = 0usize;
    let mut sources = 0usize;
    let mut isolates = 0usize;
    let mut through_nodes = 0usize;
    let mut max_out = 0usize;
    let mut max_in = 0usize;
    for i in 0..n {
        max_out = max_out.max(out_deg[i]);
        max_in = max_in.max(in_deg[i]);
        match (in_deg[i], out_deg[i]) {
            (0, 0) => isolates += 1,
            (0, _) => sources += 1,
            (_, 0) => sinks += 1,
            (1, 1) => through_nodes += 1,
            _ => {}
        }
    }
    DegreeStats {
        nodes: n,
        directed_arcs: arcs,
        max_out,
        max_in,
        sinks,
        sources,
        isolates,
        through_nodes,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::edge_route::{Edge, EdgeGraph, Oneway};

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

    #[test]
    fn scc_oneway_chain_not_strong() {
        // 0 → 1 → 2  (directed); undirected would be one component of 3
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge {
                    id: 1,
                    from: 0,
                    to: 1,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
                Edge {
                    id: 2,
                    from: 1,
                    to: 2,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
            ],
        );
        let u = undirected_components(&g);
        assert_eq!(u.component_count, 1);
        assert_eq!(u.largest_nodes, 3);
        let s = strongly_connected_components(&g);
        assert_eq!(s.component_count, 3);
        assert_eq!(s.largest_nodes, 1);
        assert_eq!(s.isolated_nodes, 3);
    }

    #[test]
    fn scc_cycle_is_one() {
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge {
                    id: 1,
                    from: 0,
                    to: 1,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
                Edge {
                    id: 2,
                    from: 1,
                    to: 2,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
                Edge {
                    id: 3,
                    from: 2,
                    to: 0,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
            ],
        );
        let s = strongly_connected_components(&g);
        assert_eq!(s.component_count, 1);
        assert_eq!(s.largest_nodes, 3);
    }

    #[test]
    fn degree_oneway_chain() {
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge {
                    id: 1,
                    from: 0,
                    to: 1,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
                Edge {
                    id: 2,
                    from: 1,
                    to: 2,
                    length_m: 10.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
            ],
        );
        let d = degree_stats(&g);
        assert_eq!(d.directed_arcs, 2);
        assert_eq!(d.sources, 1); // node 0
        assert_eq!(d.sinks, 1); // node 2
        assert_eq!(d.through_nodes, 1); // node 1
        assert_eq!(d.isolates, 0);
        assert_eq!(d.max_out, 1);
        assert_eq!(d.max_in, 1);
    }
}
