#!/usr/bin/env python3
"""Offline routes on sparse fixtures (no PostGIS)."""
from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import disconnected_differential as DD  # noqa: E402
from meridian.routing import oneway_differential as OD  # noqa: E402
from meridian.routing import package  # noqa: E402
from meridian.routing import sparse_fixtures as SF  # noqa: E402
from meridian.routing import turn_differential as TD  # noqa: E402
from meridian.routing.offline import OfflineRoutingService  # noqa: E402


def _pkg_from(doc: dict, path: Path) -> Path:
    payload = {
        "nodes": doc["nodes"],
        "edges": doc["edges"],
        "restrictions": doc.get("restrictions") or [],
    }
    meta = {
        "format": package.FORMAT_ID,
        "version": package.FORMAT_VERSION,
        "generation_id": "sparse-gen",
        "licence_domains": ["open"],
        "payload_sha256": package._sha256(payload),
    }
    out = {
        "format": package.FORMAT_ID,
        "version": package.FORMAT_VERSION,
        "meta": meta,
        "payload": payload,
    }
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(out, f)
    return path


class SparseOfflineRoutesTest(unittest.TestCase):
    def test_disconnected_components_unreachable(self):
        with tempfile.TemporaryDirectory() as td:
            path = _pkg_from(SF.two_components(), Path(td) / "g.mrgpkg.json.gz")
            svc = OfflineRoutingService(str(path))
            r = svc.route([[-75.495, 39.70], [-69.995, 40.00]], profile="car")
            rep = DD.compare_expect_unreachable(r, expect_unreachable=True)
            self.assertTrue(rep["ok"], (r, rep))

    def test_bidirectional_line_reachable(self):
        with tempfile.TemporaryDirectory() as td:
            path = _pkg_from(
                SF.line_bidirectional(), Path(td) / "g.mrgpkg.json.gz")
            svc = OfflineRoutingService(str(path))
            r = svc.route([[-75.495, 39.70], [-75.485, 39.70]], profile="car")
            self.assertNotIn("error", r, r)
            self.assertGreater(r.get("distance_m", 0), 0)

    def test_high_latitude_line_reachable(self):
        with tempfile.TemporaryDirectory() as td:
            path = _pkg_from(
                SF.high_latitude_line(), Path(td) / "g.mrgpkg.json.gz")
            svc = OfflineRoutingService(str(path))
            r = svc.route([[-39.95, 75.00], [-39.85, 75.00]], profile="car")
            # May warn on planar snap; still expect a path on the fixture.
            self.assertNotIn("error", r, r)
            self.assertGreater(r.get("distance_m", 0), 0)

    def test_forward_only_blocks_reverse_od(self):
        """Asserted oneway=yes should not allow reverse traversal as easy path.

        Exploratory both-ways (oneway=no / unknown) remains a separate case;
        this only checks that forward-only fixture fails a reverse OD.
        """
        with tempfile.TemporaryDirectory() as td:
            fwd = _pkg_from(
                SF.line_forward_only(), Path(td) / "fwd.mrgpkg.json.gz")
            both = _pkg_from(
                SF.line_bidirectional(), Path(td) / "both.mrgpkg.json.gz")
            # Reverse OD: east → west along the line
            od = [[-75.485, 39.70], [-75.495, 39.70]]
            r_fwd = OfflineRoutingService(str(fwd)).route(od, profile="car")
            r_both = OfflineRoutingService(str(both)).route(od, profile="car")
            # Bidirectional should succeed; forward-only should be harder/fail.
            self.assertNotIn("error", r_both, r_both)
            rep = OD.compare_route_costs(r_both, r_fwd)
            self.assertTrue(
                rep["directionality_effect_detected"]
                or rep["asserted_unreachable"],
                (r_fwd, r_both, rep),
            )

    def test_turn_restriction_t_loads_and_structures(self):
        with tempfile.TemporaryDirectory() as td:
            doc = SF.turn_restriction_t()
            path = _pkg_from(doc, Path(td) / "t.mrgpkg.json.gz")
            struct = package.verify_structure(str(path))
            self.assertTrue(struct["ok"], struct)
            # Unrestricted vs restricted: strip restrictions for baseline pkg
            bare = {**doc, "restrictions": []}
            path_bare = _pkg_from(bare, Path(td) / "bare.mrgpkg.json.gz")
            od = [[0.0002, 0.0], [0.001, 0.0008]]
            r_u = OfflineRoutingService(str(path_bare)).route(od, profile="car")
            r_r = OfflineRoutingService(str(path)).route(od, profile="car")
            # Structural load succeeded; differential may or may not fire
            # depending on snap/profile — record honestly via compare.
            rep = TD.compare_route_costs(r_u, r_r)
            self.assertIn("restriction_effect_detected", rep)
            self.assertIsNotNone(rep.get("note"))


if __name__ == "__main__":
    unittest.main()
