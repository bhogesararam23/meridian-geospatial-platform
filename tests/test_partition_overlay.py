"""Border-overlay artefact helpers (ADR-0018)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition_overlay import (  # noqa: E402
    overlay_document, overlay_sha256, publish_overlay_bytes,
)


class PartitionOverlayTest(unittest.TestCase):
    def test_deterministic_hash_on_chain(self):
        adj = [
            [(1, 10.0)],
            [(0, 10.0), (2, 5.0)],
            [(1, 5.0), (3, 7.0)],
            [(2, 7.0)],
        ]
        partitions = [0, 0, 1, 1]
        d1 = overlay_document(adj, partitions, mid_lon=0.0, mid_lat=0.0)
        d2 = overlay_document(adj, partitions, mid_lon=0.0, mid_lat=0.0)
        self.assertEqual(overlay_sha256(d1), overlay_sha256(d2))
        self.assertEqual(d1["format"], "MRGOVL01")
        self.assertGreater(d1["overlay_arc_count"], 0)
        self.assertEqual(len(d1["border_nodes"]), 2)

    def test_publish_uses_store(self):
        class FakeStore:
            def put_stream(self, stream):
                import hashlib
                data = stream.read()
                return {"sha256": hashlib.sha256(data).hexdigest(),
                        "bytes": len(data)}

        adj = [[(1, 1.0)], [(0, 1.0)]]
        partitions = [0, 1]
        doc = overlay_document(adj, partitions)
        pub = publish_overlay_bytes(FakeStore(), doc)
        self.assertTrue(pub["ok"])
        self.assertTrue(pub["key"].endswith(".mrgovl.json"))
        self.assertEqual(pub["sha256"], overlay_sha256(doc))


if __name__ == "__main__":
    unittest.main()
