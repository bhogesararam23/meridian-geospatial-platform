"""GEO-0011 M9-H: alternative routes (penalty method) on synthetic networks."""
import unittest

from meridian.routing import alternatives as alt, engine, network, service
from tests.test_routing import D, feat, snap


def bypass_net():
    """Direct road 3 edges long, plus a 3x longer bypass from the same
    end nodes."""
    # the topology builder splits only at shared END points, so each leg
    # is its own feature
    feats = [feat([(i * D, 0), ((i + 1) * D, 0)], "Direct") for i in range(3)] + [
        feat([(0, 0), (0, 3 * D)], "Bypass"),
        feat([(0, 3 * D), (3 * D, 3 * D)], "Bypass"),
        feat([(3 * D, 3 * D), (3 * D, 0)], "Bypass"),
    ]
    topo = network.build_topology(feats)
    return engine.RoutingGraph.from_topology(topo, "car")


def mid(g, name_idx_pred, frac=0.5):
    for i, e in enumerate(g.edges):
        if name_idx_pred(e):
            return snap(g, i, frac)


def bypass_endpoints(g):
    # first and last segment of the direct road
    direct = [i for i, e in enumerate(g.edges) if e["name"] == "Direct"]
    first = min(direct, key=lambda i: g.edges[i]["coords"][0][0])
    last = max(direct, key=lambda i: g.edges[i]["coords"][0][0])
    return snap(g, first, 0.5), snap(g, last, 0.5)


def grid4x3():
    feats = []
    for j in range(3):                                   # rows
        feats.append(feat([(i * D, j * D) for i in range(5)], f"Row{j}"))
    for i in range(5):                                   # columns
        feats.append(feat([(i * D, j * D) for j in range(3)], f"Col{i}"))
    return engine.RoutingGraph.from_topology(network.build_topology(feats), "car")


def corners(g):
    def nearest(x, y):
        best = min(range(len(g.edges)), key=lambda i: min(
            abs(c[0] - x) + abs(c[1] - y) for c in g.edges[i]["coords"]))
        return snap(g, best, 0.0)
    return nearest(0, 0), nearest(4 * D, 2 * D)


class StretchAndOverlap(unittest.TestCase):
    def test_bypass_is_rejected_by_default_stretch_and_accepted_when_allowed(self):
        g = bypass_net()
        a, b = bypass_endpoints(g)
        strict = alt.find_alternatives(g, a, b, 2)
        self.assertEqual(strict["alternatives"], [],
                         "a ~3x longer bypass must not be offered at max_stretch 1.5")
        loose = alt.find_alternatives(g, a, b, 2, max_stretch=6.0)
        self.assertEqual(len(loose["alternatives"]), 1)
        x = loose["alternatives"][0]
        self.assertGreater(x["stretch"], 1.5)
        self.assertLess(x["shared_fraction"], 0.7)

    def test_grid_alternatives_are_valid_and_distinct(self):
        g = grid4x3()
        a, b = corners(g)
        res = alt.find_alternatives(g, a, b, 2)
        self.assertGreaterEqual(len(res["alternatives"]), 1)
        sigs = {tuple(sg["edge_index"] for sg in res["best"]["segments"])}
        for x in res["alternatives"]:
            self.assertLessEqual(x["stretch"], 1.5 + 1e-9)
            self.assertLessEqual(x["shared_fraction"], 0.7 + 1e-9)
            self.assertFalse(alt._repeats_edge(x["path"]))
            sig = tuple(sg["edge_index"] for sg in x["path"]["segments"])
            self.assertNotIn(sig, sigs)
            sigs.add(sig)
            # true cost, recomputed independently of the search's accounting
            self.assertAlmostEqual(g.path_cost(x["path"]), x["cost"], places=6)
            self.assertGreaterEqual(x["cost"], res["best_cost"] - 1e-9)

    def test_high_overlap_is_rejected(self):
        g = grid4x3()
        a, b = corners(g)
        res = alt.find_alternatives(g, a, b, 3, max_share=0.0)
        self.assertEqual(res["alternatives"], [],
                         "start/goal edges are always shared, so share 0 admits nothing")


class GraphIsNeverMutated(unittest.TestCase):
    def test_penalties_are_per_call(self):
        g = grid4x3()
        a, b = corners(g)
        before = g.route(a, b)
        alt.find_alternatives(g, a, b, 3)
        after = g.route(a, b)
        self.assertEqual(before["segments"], after["segments"])
        self.assertAlmostEqual(before["cost"], after["cost"], places=9)

    def test_penalty_never_lowers_cost_and_empty_penalty_is_identity(self):
        g = grid4x3()
        a, b = corners(g)
        base = g.route(a, b)
        self.assertEqual(g.route(a, b, edge_penalty={})["segments"], base["segments"])
        pen = {sg["edge_index"]: 3.0 for sg in base["segments"]}
        pr = g.route(a, b, edge_penalty=pen)
        self.assertGreaterEqual(pr["cost"], base["cost"] - 1e-9)
        # and the penalised route's TRUE cost is no better than the optimum
        self.assertGreaterEqual(g.path_cost(pr), g.path_cost(base) - 1e-9)


class EdgeCases(unittest.TestCase):
    def test_n_zero_and_unreachable(self):
        g = grid4x3()
        a, b = corners(g)
        self.assertEqual(alt.find_alternatives(g, a, b, 0)["alternatives"], [])
        isl = engine.RoutingGraph.from_topology(network.build_topology([
            feat([(0, 0), (D, 0)], "A"), feat([(9 * D, 9 * D), (10 * D, 9 * D)], "B")]), "car")
        r = alt.find_alternatives(isl, snap(isl, 0, 0.5), snap(isl, 1, 0.5), 2)
        self.assertIsNone(r["best"])
        self.assertEqual(r["alternatives"], [])

    def test_same_edge_request_yields_no_duplicate_alternative(self):
        g = grid4x3()
        r = alt.find_alternatives(g, snap(g, 0, 0.2), snap(g, 0, 0.8), 2)
        self.assertEqual(r["alternatives"], [])


class ServiceShape(unittest.TestCase):
    def test_two_waypoint_response_shape_and_warnings(self):
        g = grid4x3()
        a, b = corners(g)
        for s in (a, b):
            s.setdefault("snap_m", 0.0)
        out, warns = service.alternatives_for(g, [a, b], 2)
        self.assertGreaterEqual(len(out), 1)
        for x in out:
            self.assertEqual(set(x), {"distance_m", "duration_s", "legs", "stretch", "shared_fraction"})
            self.assertEqual(x["legs"][0]["geometry"]["type"], "LineString")
        self.assertTrue(any("penalty-method" in w for w in warns))

    def test_multiwaypoint_is_disclosed_not_silently_dropped(self):
        g = grid4x3()
        a, b = corners(g)
        out, warns = service.alternatives_for(g, [a, b, a], 2)
        self.assertEqual(out, [])
        self.assertTrue(any("two-waypoint" in w for w in warns))

    def test_zero_requested_returns_nothing_and_no_warning(self):
        self.assertEqual(service.alternatives_for(grid4x3(), [], 0), ([], []))


if __name__ == "__main__":
    unittest.main()
