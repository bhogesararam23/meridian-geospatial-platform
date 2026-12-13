//! Edge-fraction shortest path (distance objective, bidirectional edges).
//!
//! Toward Python `RoutingGraph.route` parity. Turn restrictions: when
//! `node_lonlat` is absent, any non-empty restriction kind on a triple
//! is an absolute ban (conservative). When node lon/lat are present,
//! classify the turn with bearings (Python `turn_kind` / `_KIND_MAP`
//! parity) and only block matching kinds.

use std::cmp::Ordering;
use std::collections::{BinaryHeap, HashMap};

/// Oneway: `No` both ways, `Forward` from→to only, `Reverse` to→from only.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Oneway {
    No,
    Forward,
    Reverse,
}

/// Turn penalty seconds matching `meridian.routing.costing.TURN_PENALTY_S` car.
pub const TURN_PENALTY_CAR_S: f64 = 6.0;

/// Car class speeds (km/h) matching `meridian.routing.costing.CAR_SPEEDS`.
pub fn car_speed_kmh(road_class: &str, maxspeed_kmh: Option<f64>) -> f64 {
    let base: f64 = match road_class {
        "S1100" => 105.0,
        "S1200" => 90.0,
        "S1400" => 55.0,
        "S1500" => 45.0,
        "S1630" => 60.0,
        "S1640" => 40.0,
        "S1710" => 30.0,
        _ => 40.0,
    };
    let sp = match maxspeed_kmh {
        Some(m) if m > 0.0 => base.min(m),
        _ => base,
    };
    sp.max(1.0)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Objective {
    Shortest,
    Fastest,
}

#[derive(Clone, Debug)]
pub struct Edge {
    pub id: u64,
    pub from: usize,
    pub to: usize,
    pub length_m: f64,
    pub oneway: Oneway,
    pub road_class: String,
    pub maxspeed_kmh: Option<f64>,
}

impl Edge {
    pub fn bidirectional(id: u64, from: usize, to: usize, length_m: f64) -> Self {
        Self {
            id,
            from,
            to,
            length_m,
            oneway: Oneway::No,
            road_class: "S1400".into(),
            maxspeed_kmh: None,
        }
    }

    pub fn cost(&self, objective: Objective) -> f64 {
        match objective {
            Objective::Shortest => self.length_m,
            Objective::Fastest => {
                let kmh = car_speed_kmh(&self.road_class, self.maxspeed_kmh);
                self.length_m / (kmh / 3.6)
            }
        }
    }
}

#[derive(Clone, Debug)]
pub struct RouteSegment {
    pub edge_index: usize,
    pub edge_id: u64,
    pub f0: f64,
    pub f1: f64,
}

#[derive(Clone, Debug)]
pub struct RouteResult {
    pub cost: f64,
    pub path: Vec<u64>,
    pub segments: Vec<RouteSegment>,
}

#[derive(Clone, Debug)]
pub struct EdgeGraph {
    pub edges: Vec<Edge>,
    /// node -> list of (edge_index, to_node, forward?)
    pub adj: Vec<Vec<(usize, usize, bool)>>,
    /// Restriction kinds keyed by (via_node, in_edge_id, out_edge_id).
    pub restrictions: HashMap<(usize, u64, u64), Vec<String>>,
    /// Optional node lon/lat for bearing-aware restriction matching.
    /// Index = node id. When `None` or incomplete, restrictions are
    /// treated as absolute bans (conservative).
    pub node_lonlat: Option<Vec<(f64, f64)>>,
}

impl EdgeGraph {
    pub fn from_edges(node_count: usize, edges: Vec<Edge>) -> Self {
        let mut adj = vec![Vec::new(); node_count];
        for (i, e) in edges.iter().enumerate() {
            assert!(e.from < node_count && e.to < node_count);
            assert!(e.length_m.is_finite() && e.length_m >= 0.0);
            match e.oneway {
                Oneway::No => {
                    adj[e.from].push((i, e.to, true));
                    adj[e.to].push((i, e.from, false));
                }
                Oneway::Forward => adj[e.from].push((i, e.to, true)),
                Oneway::Reverse => adj[e.to].push((i, e.from, false)),
            }
        }
        Self {
            edges,
            adj,
            restrictions: HashMap::new(),
            node_lonlat: None,
        }
    }

    pub fn with_node_lonlat(mut self, coords: Vec<(f64, f64)>) -> Self {
        assert_eq!(coords.len(), self.adj.len());
        self.node_lonlat = Some(coords);
        self
    }

    pub fn with_restriction(
        mut self,
        via: usize,
        in_edge_id: u64,
        out_edge_id: u64,
        kind: impl Into<String>,
    ) -> Self {
        self.restrictions
            .entry((via, in_edge_id, out_edge_id))
            .or_default()
            .push(kind.into());
        self
    }

    fn turn_blocked(&self, via: usize, in_ei: usize, out_ei: usize) -> bool {
        let key = (
            via,
            self.edges[in_ei].id,
            self.edges[out_ei].id,
        );
        let Some(kinds) = self.restrictions.get(&key) else {
            return false;
        };
        if kinds.is_empty() {
            return false;
        }
        // Without coordinates: absolute ban (conservative).
        let Some(coords) = self.node_lonlat.as_ref() else {
            return true;
        };
        let Some(prev) = other_endpoint(&self.edges[in_ei], via) else {
            return true;
        };
        let Some(next) = other_endpoint(&self.edges[out_ei], via) else {
            return true;
        };
        if via >= coords.len() || prev >= coords.len() || next >= coords.len() {
            return true;
        }
        let (lon_p, lat_p) = coords[prev];
        let (lon_v, lat_v) = coords[via];
        let (lon_n, lat_n) = coords[next];
        let delta = bearing_delta_deg(lon_p, lat_p, lon_v, lat_v, lon_n, lat_n);
        let actual = turn_kind(delta);
        for k in kinds {
            if restriction_matches(k, actual) {
                return true;
            }
        }
        false
    }

    /// Apply package-style absolute bans:
    /// `[[via, in_edge_id, out_edge_id, kind], ...]` or
    /// `{"restrictions":[...]}`.
    pub fn apply_restriction_rows(
        &mut self,
        rows: &[(usize, u64, u64, String)],
    ) -> usize {
        let mut n = 0;
        for (via, ein, eout, kind) in rows {
            self.restrictions
                .entry((*via, *ein, *eout))
                .or_default()
                .push(kind.clone());
            n += 1;
        }
        n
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
        self.route_objective(
            start_edge,
            start_frac,
            goal_edge,
            goal_frac,
            Objective::Shortest,
        )
    }

    pub fn route_objective(
        &self,
        start_edge: usize,
        start_frac: f64,
        goal_edge: usize,
        goal_frac: f64,
        objective: Objective,
    ) -> Option<(f64, Vec<u64>)> {
        self.route_objective_detailed(start_edge, start_frac, goal_edge, goal_frac, objective)
            .map(|r| (r.cost, r.path))
    }

    pub fn route_objective_detailed(
        &self,
        start_edge: usize,
        start_frac: f64,
        goal_edge: usize,
        goal_frac: f64,
        objective: Objective,
    ) -> Option<RouteResult> {
        let sf = start_frac.clamp(0.0, 1.0);
        let gf = goal_frac.clamp(0.0, 1.0);
        if start_edge == goal_edge {
            let span = (gf - sf).abs();
            let cost = self.edges[start_edge].cost(objective) * span;
            return Some(RouteResult {
                cost,
                path: vec![self.edges[start_edge].id],
                segments: vec![RouteSegment {
                    edge_index: start_edge,
                    edge_id: self.edges[start_edge].id,
                    f0: sf,
                    f1: gf,
                }],
            });
        }

        // Dijkstra over nodes, seeded from start-edge exits.
        let n = self.adj.len();
        let mut dist = vec![f64::INFINITY; n];
        let mut prev_edge: Vec<Option<usize>> = vec![None; n];
        let mut prev_node: Vec<Option<usize>> = vec![None; n];
        let mut heap = BinaryHeap::new();

        let se = &self.edges[start_edge];
        // forward exit (to): remaining (1-sf)
        let se_full = se.cost(objective);
        if matches!(se.oneway, Oneway::No | Oneway::Forward) {
            let c_f = se_full * (1.0 - sf);
            if c_f >= 0.0 {
                dist[se.to] = c_f;
                prev_edge[se.to] = Some(start_edge);
                heap.push(State {
                    cost: c_f,
                    node: se.to,
                });
            }
        }
        // reverse exit (from): remaining sf
        if matches!(se.oneway, Oneway::No | Oneway::Reverse) {
            let c_b = se_full * sf;
            if c_b >= 0.0 && c_b < dist[se.from] {
                dist[se.from] = c_b;
                prev_edge[se.from] = Some(start_edge);
                heap.push(State {
                    cost: c_b,
                    node: se.from,
                });
            }
        }

        let ge = &self.edges[goal_edge];
        let mut best: Option<(f64, usize, bool)> = None; // cost, via_node, entered_forward

        while let Some(State { cost, node }) = heap.pop() {
            if cost > dist[node] {
                continue;
            }
            // Can we finish onto the goal edge from this node?
            // Match Python: turn_penalty_s when entering goal from a different edge.
            let ge_full = ge.cost(objective);
            let goal_turn_ok = match prev_edge[node] {
                Some(in_ei) if in_ei != goal_edge => !self.turn_blocked(node, in_ei, goal_edge),
                _ => true,
            };
            let turn_onto_goal = if objective == Objective::Fastest
                && prev_edge[node].is_some()
                && prev_edge[node] != Some(goal_edge)
            {
                TURN_PENALTY_CAR_S
            } else {
                0.0
            };
            if goal_turn_ok
                && node == ge.from
                && matches!(ge.oneway, Oneway::No | Oneway::Forward)
            {
                let finish = cost + ge_full * gf + turn_onto_goal;
                if best.map(|b| finish < b.0).unwrap_or(true) {
                    best = Some((finish, node, true));
                }
            }
            if goal_turn_ok
                && node == ge.to
                && matches!(ge.oneway, Oneway::No | Oneway::Reverse)
            {
                let finish = cost + ge_full * (1.0 - gf) + turn_onto_goal;
                if best.map(|b| finish < b.0).unwrap_or(true) {
                    best = Some((finish, node, false));
                }
            }
            for &(ei, nxt, _fwd) in &self.adj[node] {
                if ei == start_edge && (node == se.from || node == se.to) {
                    // do not immediately re-traverse start as expansion seed artifact
                }
                if let Some(in_ei) = prev_edge[node] {
                    if self.turn_blocked(node, in_ei, ei) {
                        continue;
                    }
                }
                let mut w = self.edges[ei].cost(objective);
                // Apply car turn penalty when leaving a previous edge
                // (not when expanding from the start seed).
                if objective == Objective::Fastest
                    && prev_edge[node].is_some()
                    && prev_edge[node] != Some(ei)
                {
                    w += TURN_PENALTY_CAR_S;
                }
                let nd = cost + w;
                if nd < dist[nxt] {
                    dist[nxt] = nd;
                    prev_edge[nxt] = Some(ei);
                    prev_node[nxt] = Some(node);
                    heap.push(State { cost: nd, node: nxt });
                }
            }
        }

        let (total, via, entered_forward) = best?;
        // Reconstruct edge index chain: start_edge ... via ... goal_edge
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
        // Append goal edge index for segment assembly.
        let mut edge_indices = chain;
        edge_indices.push(goal_edge);

        let mut segments = Vec::with_capacity(edge_indices.len());
        for (i, &ei) in edge_indices.iter().enumerate() {
            let e = &self.edges[ei];
            let (f0, f1) = if i == 0 && i == edge_indices.len() - 1 {
                (sf, gf)
            } else if i == 0 {
                // Leave start toward the next node in the chain.
                let next_node = if edge_indices.len() > 1 {
                    // After traversing start, we are at `via` only when
                    // start is the sole expansion; else follow adjacency.
                    let nxt_ei = edge_indices[1];
                    let ne = &self.edges[nxt_ei];
                    if e.to == ne.from || e.to == ne.to {
                        e.to
                    } else {
                        e.from
                    }
                } else {
                    via
                };
                if next_node == e.to {
                    (sf, 1.0)
                } else {
                    (sf, 0.0)
                }
            } else if i == edge_indices.len() - 1 {
                if entered_forward {
                    (0.0, gf)
                } else {
                    (1.0, gf)
                }
            } else {
                // Full traversal: infer direction from shared node with prev.
                let prev_e = &self.edges[edge_indices[i - 1]];
                let arrive = {
                    // endpoint of prev that matches one of this edge's ends
                    if prev_e.to == e.from || prev_e.from == e.from {
                        e.from
                    } else {
                        e.to
                    }
                };
                if arrive == e.from {
                    (0.0, 1.0)
                } else {
                    (1.0, 0.0)
                }
            };
            segments.push(RouteSegment {
                edge_index: ei,
                edge_id: e.id,
                f0,
                f1,
            });
        }
        let path: Vec<u64> = segments.iter().map(|s| s.edge_id).collect();
        Some(RouteResult {
            cost: total,
            path,
            segments,
        })
    }

    /// Edge-fraction shortest path using ALT node lower bounds (research).
    ///
    /// Same seeding/goal attachment as [`Self::route_objective_detailed`]
    /// for ``Objective::Shortest``. Heuristic
    /// ``h(n)=min_e (alt.lb(n,e)+residual(e))`` over allowed goal-edge
    /// entries is admissible when ``alt`` is. Turn penalties / fastest
    /// objective are not supported here — falls back to Dijkstra path.
    pub fn route_objective_alt(
        &self,
        start_edge: usize,
        start_frac: f64,
        goal_edge: usize,
        goal_frac: f64,
        alt: &crate::AltTable,
    ) -> Option<RouteResult> {
        self.route_objective_alt_stats(start_edge, start_frac, goal_edge, goal_frac, alt)
            .map(|(r, _)| r)
    }

    /// Like [`Self::route_objective_alt`] plus settled-node expansion count.
    pub fn route_objective_alt_stats(
        &self,
        start_edge: usize,
        start_frac: f64,
        goal_edge: usize,
        goal_frac: f64,
        alt: &crate::AltTable,
    ) -> Option<(RouteResult, u64)> {
        let objective = Objective::Shortest;
        let sf = start_frac.clamp(0.0, 1.0);
        let gf = goal_frac.clamp(0.0, 1.0);
        if start_edge == goal_edge {
            let r = self.route_objective_detailed(
                start_edge, start_frac, goal_edge, goal_frac, objective,
            )?;
            return Some((r, 0));
        }
        let n = self.adj.len();
        let mut dist = vec![f64::INFINITY; n];
        let mut prev_edge: Vec<Option<usize>> = vec![None; n];
        let mut prev_node: Vec<Option<usize>> = vec![None; n];
        let mut heap = BinaryHeap::new();

        let se = &self.edges[start_edge];
        let ge = &self.edges[goal_edge];
        let ge_full = ge.cost(objective);
        let res_from = if matches!(ge.oneway, Oneway::No | Oneway::Forward) {
            Some(ge_full * gf)
        } else {
            None
        };
        let res_to = if matches!(ge.oneway, Oneway::No | Oneway::Reverse) {
            Some(ge_full * (1.0 - gf))
        } else {
            None
        };
        let heuristic = |node: usize| -> f64 {
            let mut h = f64::INFINITY;
            if let Some(r) = res_from {
                h = h.min(alt.lower_bound(node, ge.from) + r);
            }
            if let Some(r) = res_to {
                h = h.min(alt.lower_bound(node, ge.to) + r);
            }
            if h.is_finite() {
                h
            } else {
                0.0
            }
        };

        let se_full = se.cost(objective);
        if matches!(se.oneway, Oneway::No | Oneway::Forward) {
            let c_f = se_full * (1.0 - sf);
            if c_f >= 0.0 {
                dist[se.to] = c_f;
                prev_edge[se.to] = Some(start_edge);
                heap.push(AStarState {
                    f: c_f + heuristic(se.to),
                    g: c_f,
                    node: se.to,
                });
            }
        }
        if matches!(se.oneway, Oneway::No | Oneway::Reverse) {
            let c_b = se_full * sf;
            if c_b >= 0.0 && c_b < dist[se.from] {
                dist[se.from] = c_b;
                prev_edge[se.from] = Some(start_edge);
                heap.push(AStarState {
                    f: c_b + heuristic(se.from),
                    g: c_b,
                    node: se.from,
                });
            }
        }

        let mut best: Option<(f64, usize, bool)> = None;
        let mut settled: u64 = 0;
        while let Some(AStarState { f, g: cost, node }) = heap.pop() {
            if cost > dist[node] {
                continue;
            }
            settled += 1;
            // Admissible f-prune: no open node can beat the incumbent.
            if let Some((b, _, _)) = best {
                if f >= b {
                    break;
                }
            }
            let goal_turn_ok = match prev_edge[node] {
                Some(in_ei) if in_ei != goal_edge => !self.turn_blocked(node, in_ei, goal_edge),
                _ => true,
            };
            if goal_turn_ok {
                if node == ge.from {
                    if let Some(r) = res_from {
                        let finish = cost + r;
                        if best.map(|b| finish < b.0).unwrap_or(true) {
                            best = Some((finish, node, true));
                        }
                    }
                }
                if node == ge.to {
                    if let Some(r) = res_to {
                        let finish = cost + r;
                        if best.map(|b| finish < b.0).unwrap_or(true) {
                            best = Some((finish, node, false));
                        }
                    }
                }
            }
            for &(ei, nxt, _fwd) in &self.adj[node] {
                if let Some(in_ei) = prev_edge[node] {
                    if self.turn_blocked(node, in_ei, ei) {
                        continue;
                    }
                }
                let w = self.edges[ei].cost(objective);
                let nd = cost + w;
                if nd < dist[nxt] {
                    dist[nxt] = nd;
                    prev_edge[nxt] = Some(ei);
                    prev_node[nxt] = Some(node);
                    heap.push(AStarState {
                        f: nd + heuristic(nxt),
                        g: nd,
                        node: nxt,
                    });
                }
            }
        }

        let (total, via, entered_forward) = best?;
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
        let mut edge_indices = chain;
        edge_indices.push(goal_edge);
        // Reuse segment assembly from Dijkstra path via a second call when
        // costs match — build segments inline (same as detailed).
        let mut segments = Vec::with_capacity(edge_indices.len());
        for (i, &ei) in edge_indices.iter().enumerate() {
            let e = &self.edges[ei];
            let (f0, f1) = if i == 0 && i == edge_indices.len() - 1 {
                (sf, gf)
            } else if i == 0 {
                let next_node = if edge_indices.len() > 1 {
                    let nxt_ei = edge_indices[1];
                    let ne = &self.edges[nxt_ei];
                    if e.to == ne.from || e.to == ne.to {
                        e.to
                    } else {
                        e.from
                    }
                } else {
                    via
                };
                if next_node == e.to {
                    (sf, 1.0)
                } else {
                    (sf, 0.0)
                }
            } else if i == edge_indices.len() - 1 {
                if entered_forward {
                    (0.0, gf)
                } else {
                    (1.0, gf)
                }
            } else {
                let prev_e = &self.edges[edge_indices[i - 1]];
                let arrive = if prev_e.to == e.from || prev_e.from == e.from {
                    e.from
                } else {
                    e.to
                };
                if arrive == e.from {
                    (0.0, 1.0)
                } else {
                    (1.0, 0.0)
                }
            };
            segments.push(RouteSegment {
                edge_index: ei,
                edge_id: e.id,
                f0,
                f1,
            });
        }
        let path: Vec<u64> = segments.iter().map(|s| s.edge_id).collect();
        Some((
            RouteResult {
                cost: total,
                path,
                segments,
            },
            settled,
        ))
    }
}

fn other_endpoint(e: &Edge, via: usize) -> Option<usize> {
    if e.from == via {
        Some(e.to)
    } else if e.to == via {
        Some(e.from)
    } else {
        None
    }
}

/// Final (arrival) bearing degrees 0..360 of the great-circle a→b,
/// measured at `b`. Equivalent to `(bearing_deg(b, a) + 180) % 360`.
pub fn final_bearing_deg(lon1: f64, lat1: f64, lon2: f64, lat2: f64) -> f64 {
    (bearing_deg(lon2, lat2, lon1, lat1) + 180.0) % 360.0
}

/// Initial bearing degrees 0..360 from a→b (lon,lat). Matches Python `_bearing`.
pub fn bearing_deg(lon1: f64, lat1: f64, lon2: f64, lat2: f64) -> f64 {
    let (lon1, lat1, lon2, lat2) = (
        lon1.to_radians(),
        lat1.to_radians(),
        lon2.to_radians(),
        lat2.to_radians(),
    );
    let dl = lon2 - lon1;
    let y = dl.sin() * lat2.cos();
    let x = lat1.cos() * lat2.sin() - lat1.sin() * lat2.cos() * dl.cos();
    (y.atan2(x).to_degrees() + 360.0) % 360.0
}

/// Signed turn angle at via, degrees -180..180 (Python `_bearing_in_out`).
/// Note: Python `turn_kind` maps **positive** delta → `"right"` and
/// negative → `"left"` (clockwise-from-N bearing convention).
pub fn bearing_delta_deg(
    lon_prev: f64,
    lat_prev: f64,
    lon_via: f64,
    lat_via: f64,
    lon_next: f64,
    lat_next: f64,
) -> f64 {
    let b_in = bearing_deg(lon_prev, lat_prev, lon_via, lat_via);
    let b_out = bearing_deg(lon_via, lat_via, lon_next, lat_next);
    (b_out - b_in + 180.0).rem_euclid(360.0) - 180.0
}

/// Classify signed turn delta into Python `turn_kind` tokens.
pub fn turn_kind(delta_deg: f64) -> &'static str {
    let a = delta_deg.abs();
    if a > 150.0 {
        return "uturn";
    }
    // Match Python: side = "right" if delta_deg > 0 else "left"
    let side = if delta_deg > 0.0 { "right" } else { "left" };
    if a <= 30.0 {
        "straight"
    } else if a <= 75.0 {
        if side == "left" {
            "slight_left"
        } else {
            "slight_right"
        }
    } else if a <= 150.0 {
        if side == "left" {
            "turn_left"
        } else {
            "turn_right"
        }
    } else if side == "left" {
        "sharp_left"
    } else {
        "sharp_right"
    }
}

fn kind_map(actual: &str) -> Option<&'static str> {
    match actual {
        "straight" => Some("no_straight_on"),
        "uturn" => Some("no_u_turn"),
        "slight_left" | "turn_left" | "sharp_left" => Some("no_left_turn"),
        "slight_right" | "turn_right" | "sharp_right" => Some("no_right_turn"),
        _ => None,
    }
}

fn only_map(actual: &str) -> Option<&'static str> {
    match actual {
        "straight" => Some("only_straight_on"),
        "slight_left" | "turn_left" | "sharp_left" => Some("only_left_turn"),
        "slight_right" | "turn_right" | "sharp_right" => Some("only_right_turn"),
        _ => None,
    }
}

fn restriction_matches(kind: &str, actual: &str) -> bool {
    match kind {
        "no_u_turn" => actual == "uturn",
        "no_straight_on" => actual == "straight",
        "no_left_turn" | "no_right_turn" => kind_map(actual) == Some(kind),
        "only_straight_on" | "only_left_turn" | "only_right_turn" => {
            only_map(actual) != Some(kind)
        }
        // Unknown / absolute-style kinds remain blocking when coords exist.
        _ => true,
    }
}

/// Parse node lon/lat sidecar: `[[lon,lat], ...]` or `{"nodes":[...]}`.
/// Length must match the graph node count when applied.
pub fn parse_nodes_sidecar(v: &serde_json::Value) -> Result<Vec<(f64, f64)>, String> {
    let arr = if let Some(a) = v.as_array() {
        a
    } else if let Some(a) = v.get("nodes").and_then(|x| x.as_array()) {
        a
    } else {
        return Err("expected array or {nodes:[[lon,lat],...]}".into());
    };
    let mut out = Vec::with_capacity(arr.len());
    for row in arr {
        let lon = row
            .get(0)
            .and_then(|x| x.as_f64())
            .ok_or_else(|| "bad lon".to_string())?;
        let lat = row
            .get(1)
            .and_then(|x| x.as_f64())
            .ok_or_else(|| "bad lat".to_string())?;
        out.push((lon, lat));
    }
    Ok(out)
}

/// Parse JSON restriction sidecar (package-compatible rows).
/// Accepts `[[via, in_edge_id, out_edge_id, kind], ...]` or
/// `{"restrictions":[...]}`.
pub fn parse_restriction_sidecar(
    v: &serde_json::Value,
) -> Result<Vec<(usize, u64, u64, String)>, String> {
    let arr = if let Some(a) = v.as_array() {
        a
    } else if let Some(a) = v.get("restrictions").and_then(|x| x.as_array()) {
        a
    } else {
        return Err("expected array or {restrictions:[...]}".into());
    };
    let mut out = Vec::with_capacity(arr.len());
    for row in arr {
        let via = row
            .get(0)
            .and_then(|x| x.as_u64())
            .ok_or_else(|| "bad via".to_string())? as usize;
        let ein = row
            .get(1)
            .and_then(|x| x.as_u64())
            .ok_or_else(|| "bad in_edge".to_string())?;
        let eout = row
            .get(2)
            .and_then(|x| x.as_u64())
            .ok_or_else(|| "bad out_edge".to_string())?;
        let kind = row
            .get(3)
            .and_then(|x| x.as_str())
            .unwrap_or("no_entry")
            .to_string();
        out.push((via, ein, eout, kind));
    }
    Ok(out)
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

#[derive(Copy, Clone)]
struct AStarState {
    f: f64,
    g: f64,
    node: usize,
}

impl Eq for AStarState {}
impl PartialEq for AStarState {
    fn eq(&self, other: &Self) -> bool {
        self.f == other.f && self.g == other.g && self.node == other.node
    }
}
impl Ord for AStarState {
    fn cmp(&self, other: &Self) -> Ordering {
        other
            .f
            .partial_cmp(&self.f)
            .unwrap_or(Ordering::Equal)
            .then_with(|| other.g.partial_cmp(&self.g).unwrap_or(Ordering::Equal))
            .then_with(|| self.node.cmp(&other.node))
    }
}
impl PartialOrd for AStarState {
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
                Edge::bidirectional(10, 0, 1, 100.0),
                Edge::bidirectional(11, 1, 2, 100.0),
            ],
        )
    }

    #[test]
    fn alt_edge_fraction_matches_dijkstra_on_line() {
        let g = line_graph();
        let dig = crate::Digraph::from_edge_graph(&g);
        let alt = crate::AltTable::build(&dig, 2, 0);
        let dijk = g
            .route_objective_detailed(0, 0.25, 1, 0.75, Objective::Shortest)
            .unwrap();
        let (a, settled) = g
            .route_objective_alt_stats(0, 0.25, 1, 0.75, &alt)
            .unwrap();
        assert!(
            (dijk.cost - a.cost).abs() < 1e-9,
            "dijk={} alt={}",
            dijk.cost,
            a.cost
        );
        assert_eq!(dijk.path, a.path);
        assert!(settled > 0);
    }

    #[test]
    fn oneway_blocks_reverse_seed() {
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge {
                    id: 10,
                    from: 0,
                    to: 1,
                    length_m: 100.0,
                    oneway: Oneway::Forward,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
                Edge::bidirectional(11, 1, 2, 100.0),
            ],
        );
        // start near from-node on forward-only edge: must go forward
        let (c, _) = g.route(0, 0.1, 1, 0.5).unwrap();
        assert!((c - (90.0 + 50.0)).abs() < 1e-6, "cost={c}");
    }

    #[test]
    fn fastest_uses_time_not_length() {
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge {
                    id: 1,
                    from: 0,
                    to: 2,
                    length_m: 1000.0,
                    oneway: Oneway::No,
                    road_class: "S1400".into(),
                    maxspeed_kmh: None,
                },
                Edge {
                    id: 2,
                    from: 0,
                    to: 1,
                    length_m: 500.0,
                    oneway: Oneway::No,
                    road_class: "S1100".into(),
                    maxspeed_kmh: None,
                },
                Edge {
                    id: 3,
                    from: 1,
                    to: 2,
                    length_m: 500.0,
                    oneway: Oneway::No,
                    road_class: "S1100".into(),
                    maxspeed_kmh: None,
                },
            ],
        );
        let (short_len, path_len) = g
            .route_objective(0, 0.0, 0, 1.0, Objective::Shortest)
            .unwrap();
        assert_eq!(path_len, vec![1]);
        assert!((short_len - 1000.0).abs() < 1e-6);
        let (fast_cost, path_fast) = g
            .route_objective(1, 0.0, 2, 1.0, Objective::Fastest)
            .unwrap();
        assert_eq!(path_fast, vec![2, 3]);
        let direct_cost = 1000.0 / (car_speed_kmh("S1400", None) / 3.6);
        assert!(fast_cost < direct_cost);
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
        let det = g
            .route_objective_detailed(0, 0.5, 1, 0.5, Objective::Shortest)
            .unwrap();
        assert_eq!(det.segments.len(), 2);
        assert_eq!(det.segments[0].edge_id, 10);
        assert!((det.segments[0].f0 - 0.5).abs() < 1e-9);
        assert!((det.segments[0].f1 - 1.0).abs() < 1e-9);
        assert_eq!(det.segments[1].edge_id, 11);
        assert!((det.segments[1].f0 - 0.0).abs() < 1e-9);
        assert!((det.segments[1].f1 - 0.5).abs() < 1e-9);
    }

    #[test]
    fn restriction_sidecar_json_applies() {
        let mut g = line_graph();
        let v = serde_json::json!({"restrictions": [[1, 10, 11, "no_straight_on"]]});
        let rows = parse_restriction_sidecar(&v).unwrap();
        assert_eq!(g.apply_restriction_rows(&rows), 1);
        assert!(g.route(0, 0.5, 1, 0.5).is_none());
    }

    #[test]
    fn nodes_sidecar_json_parses() {
        let v = serde_json::json!({"nodes": [[-75.0, 39.0], [-74.9, 39.0]]});
        let coords = parse_nodes_sidecar(&v).unwrap();
        assert_eq!(coords.len(), 2);
        assert!((coords[0].0 - -75.0).abs() < 1e-12);
    }

    #[test]
    fn absolute_restriction_blocks_transition() {
        // 0 --10-- 1 --11-- 2 with ban on (1, 10, 11) → no path
        // (no node coords → absolute ban)
        let g = line_graph().with_restriction(1, 10, 11, "no_straight_on");
        assert!(g.route(0, 0.5, 1, 0.5).is_none());
    }

    #[test]
    fn final_bearing_equator_east() {
        let b = final_bearing_deg(0.0, 0.0, 1.0, 0.0);
        assert!((b - 90.0).abs() < 1e-9, "b={b}");
    }

    #[test]
    fn bearing_aware_no_left_allows_straight() {
        // Eastbound then eastbound again: straight. no_left_turn must not block.
        // Nodes: 0=(-75.0,39.0) 1=(-74.9,39.0) 2=(-74.8,39.0)
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge::bidirectional(10, 0, 1, 100.0),
                Edge::bidirectional(11, 1, 2, 100.0),
            ],
        )
        .with_node_lonlat(vec![(-75.0, 39.0), (-74.9, 39.0), (-74.8, 39.0)])
        .with_restriction(1, 10, 11, "no_left_turn");
        let (c, path) = g.route(0, 0.5, 1, 0.5).unwrap();
        assert_eq!(path, vec![10, 11]);
        assert!((c - 100.0).abs() < 1e-6, "cost={c}");
    }

    #[test]
    fn turn_kind_matches_python_side_convention() {
        // East then north → negative delta → left (Python turn_kind).
        let d = bearing_delta_deg(-75.0, 39.0, -74.9, 39.0, -74.9, 39.1);
        assert!(d < 0.0, "delta={d}");
        assert_eq!(turn_kind(d), "turn_left");
        // East then south → positive delta → right.
        let d2 = bearing_delta_deg(-75.0, 39.0, -74.9, 39.0, -74.9, 38.9);
        assert!(d2 > 0.0, "delta={d2}");
        assert_eq!(turn_kind(d2), "turn_right");
    }

    #[test]
    fn bearing_aware_no_straight_blocks_eastbound() {
        let g = EdgeGraph::from_edges(
            3,
            vec![
                Edge::bidirectional(10, 0, 1, 100.0),
                Edge::bidirectional(11, 1, 2, 100.0),
            ],
        )
        .with_node_lonlat(vec![(-75.0, 39.0), (-74.9, 39.0), (-74.8, 39.0)])
        .with_restriction(1, 10, 11, "no_straight_on");
        assert!(g.route(0, 0.5, 1, 0.5).is_none());
    }

    #[test]
    fn absolute_restriction_forces_detour() {
        // Diamond: 0-1-3 direct vs 0-2-3; ban 0→1→3 forces detour via 2.
        // edges: 10:0-1, 11:1-3, 12:0-2, 13:2-3
        let g = EdgeGraph::from_edges(
            4,
            vec![
                Edge::bidirectional(10, 0, 1, 100.0),
                Edge::bidirectional(11, 1, 3, 100.0),
                Edge::bidirectional(12, 0, 2, 150.0),
                Edge::bidirectional(13, 2, 3, 150.0),
            ],
        )
        .with_restriction(1, 10, 11, "no_straight_on");
        let (c, path) = g.route(0, 0.0, 1, 1.0).unwrap();
        // Must not take the banned 10→11 transition; detour uses 12+13.
        assert!(path.windows(2).all(|w| w != [10, 11]), "path={path:?}");
        assert!(path.contains(&12) && path.contains(&13));
        assert!((c - 300.0).abs() < 1e-6, "cost={c}");
    }

    #[test]
    fn fastest_adds_turn_penalty_onto_goal() {
        let g = line_graph();
        let (c, path) = g
            .route_objective(0, 0.5, 1, 0.5, Objective::Fastest)
            .unwrap();
        assert_eq!(path, vec![10, 11]);
        // S1400 @ 55 km/h → 100 m = 100 / (55/3.6) s; half+half + turn 6.
        let half = 50.0 / (car_speed_kmh("S1400", None) / 3.6);
        let expect = half + half + TURN_PENALTY_CAR_S;
        assert!((c - expect).abs() < 1e-6, "cost={c} expect={expect}");
    }
}
