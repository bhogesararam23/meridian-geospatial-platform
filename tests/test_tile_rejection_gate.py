#!/usr/bin/env python3
"""Issue #55 — tileset activation gate on rejection ratios."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402
from meridian.gateway import catalogue  # noqa: E402
from meridian.tile.engine import TileBuildError, TileBuildService  # noqa: E402


def _reject_manifest(total: int, seen: int) -> dict:
    ratio = total / seen if seen else 1.0
    return {
        "features_seen": seen,
        "features_rejected": {
            "total": total,
            "ratio": round(ratio, 6),
            "reasons": {"fanout_exceeded": total},
            "by_zoom": {"10": {
                "features_seen": seen,
                "excluded": 0,
                "clipped": 0,
                "features_rejected": total,
                "reasons": {"fanout_exceeded": total},
            }},
        },
    }


@requires_pg
class TileRejectionGateTest(unittest.TestCase):
    def setUp(self):
        self._old_ratio = os.environ.get("MERIDIAN_TILE_MAX_REJECTION_RATIO")
        os.environ["MERIDIAN_TILE_MAX_REJECTION_RATIO"] = "0.30"
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        payload = b"tile-archive-bytes"
        p = Path(self.tmp.name) / "t.pmtiles"
        p.write_bytes(payload)
        self.sha = hashlib.sha256(payload).hexdigest()
        self.locator = "file:///" + str(p).replace("\\", "/")
        self.release_id = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO releases (release_id, release_key, version,"
            " status, manifest, manifest_sha256, licence_domains)"
            " VALUES (%s,%s,1,'built','{}',%s,'{open}')",
            (self.release_id, "rel-gate", "0" * 64))
        self.conn.commit()

    def tearDown(self):
        if self._old_ratio is None:
            os.environ.pop("MERIDIAN_TILE_MAX_REJECTION_RATIO", None)
        else:
            os.environ["MERIDIAN_TILE_MAX_REJECTION_RATIO"] = self._old_ratio
        self.conn.close()
        self.tmp.cleanup()

    def _insert_tileset(self, key: str, manifest: dict):
        self.conn.execute(
            "INSERT INTO tile_tilesets (tileset_id, tileset_key,"
            " release_id, matrix_id, min_zoom, max_zoom, status,"
            " pmtiles_locator, pmtiles_sha256, tile_count, manifest,"
            " created_by) VALUES (gen_random_uuid(),%s,%s,'webmerc',"
            " 0,10,'built',%s,%s,1,%s::jsonb,'test')",
            (key, self.release_id, self.locator, self.sha,
             json.dumps(manifest)))
        self.conn.commit()

    def test_gate_blocks_high_rejection_ratio(self):
        # Threshold is exclusive (`>`): 0.30 exactly is allowed.
        self._insert_tileset("ts-high", _reject_manifest(31, 100))
        svc = TileBuildService(self.conn, actor="test")
        with self.assertRaises(TileBuildError) as ctx:
            svc.activate_tileset("ts-high")
        self.assertIn("rejection ratio", str(ctx.exception).lower())

    def test_override_records_audit_and_activates(self):
        self._insert_tileset("ts-override", _reject_manifest(31, 100))
        svc = TileBuildService(self.conn, actor="test")
        res = svc.activate_tileset(
            "ts-override", rejection_override_reason="qa waiver")
        self.assertEqual(res["status"], "active")
        row = self.conn.execute(
            "SELECT manifest FROM tile_tilesets WHERE tileset_key=%s",
            ("ts-override",)).fetchone()[0]
        audit = row.get("activation_audit") or []
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["rejection_override"], "qa waiver")

    def test_coverage_exposes_features_rejected(self):
        man = _reject_manifest(2, 100)
        man["bounds"] = {"west": 0, "south": 0, "east": 1, "north": 1,
                         "zoom": 8}
        self.conn.execute(
            "INSERT INTO tile_tilesets (tileset_id, tileset_key,"
            " release_id, matrix_id, min_zoom, max_zoom, status,"
            " pmtiles_locator, pmtiles_sha256, tile_count, manifest,"
            " created_by) VALUES (gen_random_uuid(),%s,%s,'webmerc',"
            " 0,10,'active',%s,%s,1,%s::jsonb,'test')",
            ("ts-cov", self.release_id, self.locator, self.sha,
             json.dumps(man)))
        self.conn.commit()
        cov = catalogue.coverage(self.conn)
        self.assertEqual(len(cov["vector_tiles"]), 1)
        self.assertEqual(
            cov["vector_tiles"][0]["features_rejected"]["total"], 2)


if __name__ == "__main__":
    unittest.main()