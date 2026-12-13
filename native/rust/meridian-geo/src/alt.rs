//! ALT (A*, Landmarks, Triangle inequality) preprocessing research slice.
//!
//! Selects landmarks with a greedy maximin heuristic on node-to-node
//! Dijkstra distances, then stores forward distances from each landmark.
//! Query lower bound: max over landmarks of `|d(L,t) - d(L,s)|` using the
//! triangle inequality (Goldberg & Harrelson; Bast et al. survey).
//!
//! Not wired into production routing. Opt-in research / future CH/CRP
//! comparison baseline. Bidirectional landmark tables (to-landmark) are
//! a follow-on when reverse Digraph Dijkstra is measured on DE-scale.

use crate::Digraph;

/// Landmark distance tables: `dist[landmark_index][node]`.
#[derive(Clone, Debug)]
pub struct AltTable {
    pub landmarks: Vec<usize>,
    pub dist_from: Vec<Vec<f64>>,
}

impl AltTable {
    /// Greedy maximin landmark selection from `candidates` (or all nodes).
    pub fn build(graph: &Digraph, landmark_count: usize, seed: usize) -> Self {
        let n = graph.adj.len();
        assert!(n > 0 && seed < n);
        let k = landmark_count.min(n).max(1);
        let mut landmarks = vec![seed];
        let mut dist_from = vec![graph.dijkstra(seed).0];

        while landmarks.len() < k {
            let mut best_node = 0usize;
            let mut best_score = -1.0_f64;
            for v in 0..n {
                if landmarks.contains(&v) {
                    continue;
                }
                let mut nearest = f64::INFINITY;
                for drow in &dist_from {
                    if drow[v].is_finite() {
                        nearest = nearest.min(drow[v]);
                    }
                }
                if nearest.is_finite() && nearest > best_score {
                    best_score = nearest;
                    best_node = v;
                }
            }
            if best_score < 0.0 {
                break;
            }
            landmarks.push(best_node);
            dist_from.push(graph.dijkstra(best_node).0);
        }
        Self {
            landmarks,
            dist_from,
        }
    }

    /// Admissible lower bound on distance from `s` to `t`.
    pub fn lower_bound(&self, s: usize, t: usize) -> f64 {
        let mut lb = 0.0_f64;
        for row in &self.dist_from {
            let ds = row[s];
            let dt = row[t];
            if ds.is_finite() && dt.is_finite() {
                lb = lb.max((ds - dt).abs());
            }
        }
        lb
    }
}

/// A* using ALT lower bounds. Falls back to Dijkstra when bound is 0.
pub fn shortest_path_alt(
    graph: &Digraph,
    alt: &AltTable,
    source: usize,
    target: usize,
) -> Option<(f64, Vec<usize>)> {
    shortest_path_alt_stats(graph, alt, source, target).map(|(c, p, _)| (c, p))
}

/// ALT A* with settled-node expansion count (first pops).
pub fn shortest_path_alt_stats(
    graph: &Digraph,
    alt: &AltTable,
    source: usize,
    target: usize,
) -> Option<(f64, Vec<usize>, u64)> {
    use std::cmp::Ordering;
    use std::collections::BinaryHeap;

    let n = graph.adj.len();
    assert!(source < n && target < n);
    if source == target {
        return Some((0.0, vec![source], 0));
    }

    #[derive(Copy, Clone)]
    struct State {
        f: f64,
        g: f64,
        node: usize,
    }
    impl Eq for State {}
    impl PartialEq for State {
        fn eq(&self, other: &Self) -> bool {
            self.f == other.f && self.g == other.g && self.node == other.node
        }
    }
    impl Ord for State {
        fn cmp(&self, other: &Self) -> Ordering {
            other
                .f
                .partial_cmp(&self.f)
                .unwrap_or(Ordering::Equal)
                .then_with(|| other.g.partial_cmp(&self.g).unwrap_or(Ordering::Equal))
                .then_with(|| self.node.cmp(&other.node))
        }
    }
    impl PartialOrd for State {
        fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
            Some(self.cmp(other))
        }
    }

    let mut gscore = vec![f64::INFINITY; n];
    let mut prev = vec![None; n];
    gscore[source] = 0.0;
    let mut heap = BinaryHeap::new();
    heap.push(State {
        f: alt.lower_bound(source, target),
        g: 0.0,
        node: source,
    });
    let mut settled: u64 = 0;

    while let Some(State { f: _, g, node }) = heap.pop() {
        if g > gscore[node] {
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
            return Some((gscore[target], path, settled));
        }
        for &(nxt, w) in &graph.adj[node] {
            let ng = g + w;
            if ng < gscore[nxt] {
                gscore[nxt] = ng;
                prev[nxt] = Some(node);
                let h = alt.lower_bound(nxt, target);
                heap.push(State {
                    f: ng + h,
                    g: ng,
                    node: nxt,
                });
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Digraph;

    #[test]
    fn alt_bound_admissible_on_line() {
        let g = Digraph::from_edges(5, &[(0, 1, 1.0), (1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0)]);
        let alt = AltTable::build(&g, 2, 0);
        let true_cost = g.shortest_path(0, 4).unwrap().0;
        let lb = alt.lower_bound(0, 4);
        assert!(lb <= true_cost + 1e-9, "lb={lb} true={true_cost}");
        let (c, _) = shortest_path_alt(&g, &alt, 0, 4).unwrap();
        assert!((c - true_cost).abs() < 1e-9);
    }

    #[test]
    fn alt_settled_not_greater_than_uni_on_line() {
        let g = Digraph::from_edges(5, &[(0, 1, 1.0), (1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0)]);
        let alt = AltTable::build(&g, 2, 0);
        let (_, _, uni_s) = g.shortest_path_stats(0, 4).unwrap();
        let (c, _, alt_s) = shortest_path_alt_stats(&g, &alt, 0, 4).unwrap();
        assert!((c - 4.0).abs() < 1e-9);
        assert!(alt_s <= uni_s, "alt_settled={alt_s} uni_settled={uni_s}");
    }

    #[test]
    fn alt_matches_dijkstra_grid() {
        // Small directed grid
        let mut edges = Vec::new();
        let w = 4usize;
        for y in 0..w {
            for x in 0..w {
                let u = y * w + x;
                if x + 1 < w {
                    edges.push((u, u + 1, 1.0));
                }
                if y + 1 < w {
                    edges.push((u, u + w, 1.0));
                }
            }
        }
        let g = Digraph::from_edges(w * w, &edges);
        let alt = AltTable::build(&g, 3, 0);
        for s in 0..(w * w) {
            for t in 0..(w * w) {
                let a = g.shortest_path(s, t);
                let b = shortest_path_alt(&g, &alt, s, t);
                match (a, b) {
                    (None, None) => {}
                    (Some((ca, _)), Some((cb, _))) => {
                        assert!((ca - cb).abs() < 1e-9, "{s}->{t} {ca} vs {cb}");
                        assert!(alt.lower_bound(s, t) <= ca + 1e-9);
                    }
                    (x, y) => panic!("mismatch {s}->{t}: {x:?} {y:?}"),
                }
            }
        }
    }
}
