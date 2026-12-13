#!/usr/bin/env python3
"""serve_path selector: default postgis; package when env + stats.package."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, fresh_conn, assert_scratch_db  # noqa: E402
from meridian.routing import package, serve  # noqa: E402
from meridian.storage import LocalStore  # noqa: E402


@requires_pg
class ServePathTest(unittest.TestCase):
    def setUp(self):
        from test_routing_db import _insert_graph, GID
        self.GID = GID
        self.conn = fresh_conn()
        assert_scratch_db(self.conn)
        self.conn.execute(
            "TRUNCATE routing_turn_restrictions, routing_edges,"
            " routing_nodes, routing_graph_generations CASCADE")
        self.conn.commit()
        _insert_graph(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LocalStore(Path(self.tmp.name) / "art")
        os.environ.pop("MERIDIAN_ROUTING_FROM_PACKAGE", None)

    def tearDown(self):
        os.environ.pop("MERIDIAN_ROUTING_FROM_PACKAGE", None)
        self.conn.close()
        self.tmp.cleanup()

    def test_default_postgis(self):
        r = serve.route(self.conn,
                        [[-75.5000, 39.7005], [-75.4980, 39.7005]],
                        profile="car", generation_id=self.GID)
        self.assertNotIn("error", r)
        self.assertEqual(r.get("serve_path"), "postgis")

    def test_package_path_when_enabled(self):
        package.publish(self.conn, self.GID, store=self.store,
                        actor="test")
        self.conn.commit()
        os.environ["MERIDIAN_ROUTING_FROM_PACKAGE"] = "1"
        r = serve.route(self.conn,
                        [[-75.5000, 39.7005], [-75.4980, 39.7005]],
                        profile="car", generation_id=self.GID,
                        store=self.store)
        self.assertNotIn("error", r)
        self.assertEqual(r.get("serve_path"), "package")
        self.assertTrue(r.get("offline"))


if __name__ == "__main__":
    unittest.main()
