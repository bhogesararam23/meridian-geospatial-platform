"""Extraction stages records in batches and isolates database-level failures."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.canonical.service import CanonicalService  # noqa: E402
from meridian.extract import runner  # noqa: E402
from tests.db_util import fresh_conn, requires_pg, truncate_canonical  # noqa: E402

DATASET = "extract-batch-ds"


def _collection(names: list[str]) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": f"rec-{i}", "properties": {"name": name},
         "geometry": {"type": "Point", "coordinates": [10 + i / 100, 50]}}
        for i, name in enumerate(names)
    ]}).encode()


@requires_pg
class ExtractBatchTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        svc = CanonicalService(self.conn, actor="test/extract-batch")
        svc.upsert_source("extract-batch-src", {})
        svc.upsert_dataset(DATASET, "extract-batch-src", {})
        self.conn.commit()

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def _run(self, data: bytes) -> dict:
        return runner.run_extraction(
            self.conn, data, dataset_id=DATASET, adapter="geojson",
            licence_domain="open")

    def _stored(self) -> list[tuple[str, str]]:
        return self.conn.execute(
            "SELECT source_native_id, attributes->>'name' FROM source_records"
            " WHERE dataset_id=%s ORDER BY source_native_id", (DATASET,)
        ).fetchall()

    def test_database_error_rejects_only_the_bad_record(self):
        # jsonb cannot store U+0000: only the server can detect this
        out = self._run(_collection(["a", "bad\u0000name", "c", "d"]))
        self.assertEqual(out["records_accepted"], 3)
        self.assertEqual(out["records_rejected"], 1)
        self.assertEqual([n for _, n in self._stored()], ["a", "c", "d"])
        self.assertTrue(any("rec-1" in w for w in out["warnings"]))
        status = self.conn.execute(
            "SELECT status, records_accepted, records_rejected"
            " FROM extraction_runs WHERE run_id=%s", (out["run_id"],)).fetchone()
        self.assertEqual(status, ("completed", 3, 1))

    def test_counts_and_replay_across_batch_boundaries(self):
        data = _collection([f"n{i}" for i in range(7)])
        with patch.object(runner, "STAGE_BATCH", 3):
            first, again = self._run(data), self._run(data)
        self.assertEqual(first["records_accepted"], 7)
        self.assertEqual(again["records_accepted"], 0)
        self.assertEqual(again["records_seen"], 7)
        self.assertEqual(len(self._stored()), 7)
        geoms = self.conn.execute(
            "SELECT count(*) FROM source_records WHERE geometry_wkb IS NOT NULL"
            " AND geometry_format='geojson'").fetchone()[0]
        self.assertEqual(geoms, 7)

    def test_batch_uses_one_insert_statement(self):
        real, inserts = self.conn.execute, []

        def counted(sql, params=None, **kw):
            if "INSERT INTO source_records" in str(sql):
                inserts.append(sql)
            return real(sql, params, **kw)

        self.conn.execute = counted  # type: ignore[method-assign]
        try:
            out = self._run(_collection([f"n{i}" for i in range(20)]))
        finally:
            self.conn.execute = real  # type: ignore[method-assign]
        self.assertEqual(out["records_accepted"], 20)
        self.assertEqual(len(inserts), 1)


if __name__ == "__main__":
    unittest.main()
