"""Quality assessments persist in batches (GEO-0015)."""
from __future__ import annotations

import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.quality.engine import ASSESSMENT_BATCH, QualityEngine  # noqa: E402
from tests.db_util import fresh_conn, requires_pg, truncate_canonical  # noqa: E402


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Cursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def executemany(self, sql, seq):
        rows = list(seq)
        self.conn.batches.append(len(rows))
        self.conn.inserts += len(rows)


class _StubConn:
    def __init__(self, records):
        self.records = records
        self.batches = []
        self.inserts = 0
        self.single_inserts = 0

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        if "FROM source_records" in text:
            return _Result(self.records)
        if "FROM assertions" in text:
            return _Result([])
        if "INSERT INTO quality_assessments" in text:
            self.single_inserts += 1
            return _Result([])
        raise AssertionError(f"unexpected SQL: {text}")

    def cursor(self):
        return _Cursor(self)


def _record(native_id: str):
    return (
        str(uuid.uuid4()), "geonames", native_id, {"name": native_id},
        None, None, None, None, "open",
    )


class QualityBatchOfflineTest(unittest.TestCase):
    def test_assessments_flush_in_batches_not_one_insert_per_rule(self):
        records = [_record(f"p{i}") for i in range(90)]
        conn = _StubConn(records)
        summary = QualityEngine(conn, actor="test/quality-batch").assess_run(
            "run-1", entity_class="place")
        expected = 90 * 6 + 2
        self.assertEqual(summary["records"], 90)
        self.assertEqual(conn.inserts, expected)
        self.assertEqual(conn.single_inserts, 0)
        self.assertGreater(len(conn.batches), 1)
        self.assertTrue(all(n <= ASSESSMENT_BATCH for n in conn.batches))
        self.assertEqual(sum(conn.batches), expected)


@requires_pg
class QualityBatchDbTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.conn.execute(
            "INSERT INTO sources (source_id, record) VALUES ('test-prov', '{}')"
            " ON CONFLICT DO NOTHING")
        self.conn.execute(
            "INSERT INTO datasets (dataset_id, provider_id, record)"
            " VALUES ('geonames', 'test-prov', '{}')"
            " ON CONFLICT DO NOTHING")
        self.run_id = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO extraction_runs (run_id, snapshot_sha256, dataset_id,"
            " adapter, adapter_version, schema_map_version, status)"
            " VALUES (%s, %s, 'geonames', 'geonames', '1', '1', 'completed')",
            (self.run_id, "a" * 64))
        for i in range(3):
            self.conn.execute(
                "INSERT INTO source_records (run_id, dataset_id, snapshot_sha256,"
                " source_native_id, attributes, licence_domain, adapter,"
                " adapter_version)"
                " VALUES (%s, 'geonames', %s, %s, %s::jsonb, 'open',"
                " 'geonames', '1')",
                (self.run_id, "a" * 64, f"eg-{i}",
                 f'{{"name":"Place {i}"}}'))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def test_assess_run_persists_and_replay_is_idempotent(self):
        engine = QualityEngine(self.conn, actor="test/quality-batch-db")
        first = engine.assess_run(self.run_id, entity_class="place")
        self.conn.commit()
        n1 = self.conn.execute(
            "SELECT count(*) FROM quality_assessments").fetchone()[0]
        self.assertEqual(first["records"], 3)
        self.assertEqual(n1, 3 * 6 + 2)
        engine.assess_run(self.run_id, entity_class="place")
        self.conn.commit()
        n2 = self.conn.execute(
            "SELECT count(*) FROM quality_assessments").fetchone()[0]
        self.assertEqual(n2, n1)


if __name__ == "__main__":
    unittest.main()
