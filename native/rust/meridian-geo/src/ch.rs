//! Contraction Hierarchies research helpers (toy scale only).
//!
//! Parity target: `meridian.routing.ch_research`. Undirected witness CH
//! suitable for tiny graphs. Not a production CH/CRP engine — no
//! customization, no stall-on-demand, no large-graph memory profile.

use std::cmp::Ordering;
use std::collections::{BinaryHeap, HashSet};

type Adj = Vec<Vec<(usize, f64)>>;

#[derive(Copy, Clone, PartialEq)]
struct State {
    dist: f64,
    node: usize,
}

impl Eq for State {}

impl Ord for State {
    fn cmp(&self, other: &Self) -> Ordering {
        other
            .dist
            .partial_cmp(&self.dist)
            .unwrap_or(Ordering::Equal)
            .then_with(|| self.node.cmp(&other.node))
    }
}

impl PartialOrd for State {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

/// Dijkstra on a directed adjacency list with optional forbidden nodes
/// and distance limit (for witness search).
pub fn dijkstra(
    adj: &[Vec<(usize, f64)>],
    source: usize,
    target: usize,
    forbidden: Option<&HashSet<usize>>,
    limit: Option<f64>,
) -> Option<f64> {
    let n = adj.len();
    if source >= n || target >= n {
        return None;
    }
    let empty = HashSet::new();
    let forbidden = forbidden.unwrap_or(&empty);
    let mut dist = vec![f64::INFINITY; n];
    dist[source] = 0.0;
    let mut heap = BinaryHeap::new();
    heap.push(State {
        dist: 0.0,
        node: source,
    });
    while let Some(State { dist: d, node: u }) = heap.pop() {
        if d > dist[u] {
            continue;
        }
        if u == target {
            return Some(d);
        }
        if limit.is_some_and(|lim| d > lim) {
            continue;
        }
        for &(v, w) in &adj[u] {
            if forbidden.contains(&v) {
                continue;
            }
            let nd = d + w;
            if nd < dist[v] {
                dist[v] = nd;
                heap.push(State { dist: nd, node: v });
            }
        }
    }
    if dist[target].is_finite() {
        Some(dist[target])
    } else {
        None
    }
}

fn undirected_set(adj: &mut Adj, u: usize, v: usize, w: f64) {
    fn set_one(adj: &mut Adj, a: usize, b: usize, w: f64) {
        for e in &mut adj[a] {
            if e.0 == b {
                if w < e.1 {
                    e.1 = w;
                }
                return;
            }
        }
        adj[a].push((b, w));
    }
    set_one(adj, u, v, w);
    set_one(adj, v, u, w);
}

fn remove_node_edges(adj: &mut Adj, node: usize) -> Vec<(usize, f64)> {
    let nbrs = adj[node].clone();
    adj[node].clear();
    for &(v, _) in &nbrs {
        adj[v].retain(|(x, _)| *x != node);
    }
    nbrs
}

/// Contract nodes in ``order``, adding witness-validated shortcuts.
///
/// Returns ``(up, down, order)``. Upward edges go from lower to higher
/// rank; downward are the reverse orientation of the same undirected
/// contracted graph.
pub fn contract_with_witnesses(
    base_adj: &[Vec<(usize, f64)>],
    order: &[usize],
) -> (Adj, Adj, Vec<usize>) {
    let n = base_adj.len();
    let mut work: Adj = base_adj.to_vec();
    let mut contracted_edges: Vec<(usize, usize, f64)> = Vec::new();
    let mut remaining: HashSet<usize> = (0..n).collect();

    for &node in order {
        if !remaining.contains(&node) {
            continue;
        }
        let nbrs = remove_node_edges(&mut work, node);
        remaining.remove(&node);
        for i in 0..nbrs.len() {
            for j in (i + 1)..nbrs.len() {
                let (u, wu) = nbrs[i];
                let (v, wv) = nbrs[j];
                if !remaining.contains(&u) || !remaining.contains(&v) {
                    continue;
                }
                let via = wu + wv;
                let mut forb = HashSet::new();
                forb.insert(node);
                let wit = dijkstra(&work, u, v, Some(&forb), Some(via));
                if let Some(w) = wit {
                    if w <= via + 1e-12 {
                        continue;
                    }
                }
                undirected_set(&mut work, u, v, via);
            }
        }
        for &(v, w) in &nbrs {
            contracted_edges.push((node, v, w));
        }
    }

    let mut seen = HashSet::new();
    for (u, edges) in work.iter().enumerate().take(n) {
        for &(v, w) in edges {
            let (a, b) = if u < v { (u, v) } else { (v, u) };
            if !seen.insert((a, b)) {
                continue;
            }
            contracted_edges.push((u, v, w));
        }
    }

    let mut rank = vec![0usize; n];
    for (i, &node) in order.iter().enumerate() {
        if node < n {
            rank[node] = i;
        }
    }
    let mut up: Adj = vec![Vec::new(); n];
    let mut down: Adj = vec![Vec::new(); n];
    for &(u, v, w) in &contracted_edges {
        if rank[u] < rank[v] {
            up[u].push((v, w));
            down[v].push((u, w));
        } else if rank[v] < rank[u] {
            up[v].push((u, w));
            down[u].push((v, w));
        }
    }
    (up, down, order.to_vec())
}

pub fn edge_difference(adj: &[Vec<(usize, f64)>], node: usize) -> i64 {
    let nbrs: Vec<(usize, f64)> = adj[node]
        .iter()
        .copied()
        .filter(|(v, _)| *v != node)
        .collect();
    let removed = nbrs.len() as i64;
    let mut added = 0i64;
    for i in 0..nbrs.len() {
        for j in (i + 1)..nbrs.len() {
            let a = nbrs[i].0;
            let b = nbrs[j].0;
            if adj[a].iter().any(|(v, _)| *v == b) {
                continue;
            }
            added += 1;
        }
    }
    added - removed
}

pub fn contract_order_by_edge_difference(adj: &[Vec<(usize, f64)>]) -> Vec<usize> {
    let mut scored: Vec<(i64, usize)> = (0..adj.len())
        .map(|i| (edge_difference(adj, i), i))
        .collect();
    scored.sort();
    scored.into_iter().map(|(_, i)| i).collect()
}

/// Bidirectional CH query: both searches climb toward higher rank.
///
/// ``down`` is retained for API parity; the query uses ``up`` from both
/// source and target (meeting at a local importance maximum).
pub fn query_up_down(
    up: &[Vec<(usize, f64)>],
    _down: &[Vec<(usize, f64)>],
    source: usize,
    target: usize,
) -> Option<f64> {
    let n = up.len();
    if source >= n || target >= n {
        return None;
    }
    let mut dist_f = vec![f64::INFINITY; n];
    let mut dist_b = vec![f64::INFINITY; n];
    dist_f[source] = 0.0;
    dist_b[target] = 0.0;
    let mut hf = BinaryHeap::new();
    let mut hb = BinaryHeap::new();
    hf.push(State {
        dist: 0.0,
        node: source,
    });
    hb.push(State {
        dist: 0.0,
        node: target,
    });
    let mut best = f64::INFINITY;
    let mut settled_f = HashSet::new();
    let mut settled_b = HashSet::new();
    while !hf.is_empty() || !hb.is_empty() {
        if let Some(State { dist: d, node: u }) = hf.pop() {
            if d <= dist_f[u] {
                settled_f.insert(u);
                if settled_b.contains(&u) {
                    best = best.min(dist_f[u] + dist_b[u]);
                }
                for &(v, w) in &up[u] {
                    let nd = d + w;
                    if nd < dist_f[v] {
                        dist_f[v] = nd;
                        hf.push(State { dist: nd, node: v });
                    }
                }
            }
        }
        if let Some(State { dist: d, node: u }) = hb.pop() {
            if d <= dist_b[u] {
                settled_b.insert(u);
                if settled_f.contains(&u) {
                    best = best.min(dist_f[u] + dist_b[u]);
                }
                for &(v, w) in &up[u] {
                    let nd = d + w;
                    if nd < dist_b[v] {
                        dist_b[v] = nd;
                        hb.push(State { dist: nd, node: v });
                    }
                }
            }
        }
    }
    if best.is_finite() {
        Some(best)
    } else {
        None
    }
}

/// Compare Dijkstra vs witness-CH up/down query on the same ODs.
pub fn parity_report(
    adj: &[Vec<(usize, f64)>],
    pairs: &[(usize, usize)],
    order: Option<&[usize]>,
) -> serde_json::Value {
    let owned_order;
    let order: &[usize] = match order {
        Some(o) => o,
        None => {
            owned_order = contract_order_by_edge_difference(adj);
            &owned_order
        }
    };
    let (up, down, order_vec) = contract_with_witnesses(adj, order);
    let mut rows = Vec::new();
    let mut equal = 0usize;
    let mut incomplete = 0usize;
    for &(s, t) in pairs {
        let full = dijkstra(adj, s, t, None, None);
        let ch = query_up_down(&up, &down, s, t);
        let ok = match (full, ch) {
            (Some(a), Some(b)) => (a - b).abs() < 1e-9,
            _ => false,
        };
        if ok {
            equal += 1;
        }
        if full.is_some() && ch.is_none() {
            incomplete += 1;
        }
        rows.push(serde_json::json!({
            "s": s,
            "t": t,
            "dijkstra": full,
            "ch_up_down": ch,
            "equal": ok,
        }));
    }
    serde_json::json!({
        "pairs": pairs.len(),
        "equal": equal,
        "incomplete_ch": incomplete,
        "order": order_vec,
        "rows": rows,
        "note": "Toy undirected CH with witness search — research only; not production CH/CRP and not wired into the router.",
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn path_graph_parity_with_witnesses() {
        let adj = vec![
            vec![(1, 1.0)],
            vec![(0, 1.0), (2, 1.0)],
            vec![(1, 1.0), (3, 1.0)],
            vec![(2, 1.0)],
        ];
        let pairs = [(0, 3), (0, 2), (1, 3), (3, 0)];
        let order = [1usize, 2, 0, 3];
        let rep = parity_report(&adj, &pairs, Some(&order));
        assert_eq!(rep["incomplete_ch"], 0);
        assert_eq!(rep["equal"], pairs.len());
        for row in rep["rows"].as_array().unwrap() {
            assert!(row["equal"].as_bool().unwrap(), "{row}");
        }
    }

    #[test]
    fn triangle_parity() {
        let adj = vec![
            vec![(1, 1.0), (2, 1.5)],
            vec![(0, 1.0), (2, 1.0)],
            vec![(0, 1.5), (1, 1.0)],
        ];
        let pairs = [(0, 2), (1, 0), (2, 1)];
        let rep = parity_report(&adj, &pairs, None);
        assert_eq!(rep["equal"], 3);
    }
}
