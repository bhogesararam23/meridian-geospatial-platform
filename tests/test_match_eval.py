#!/usr/bin/env python3
"""GEO-0005 D: golden evaluation test — matcher precision/recall on a
known-label synthetic world. Thresholds are sanity floors, not tuned
targets; the raw metrics are the deliverable."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402


@requires_pg
class MatchEvalTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.svc = CanonicalService(self.conn, actor="eval")
        self.svc.trusted = True
        self.svc.upsert_dataset("ds1", "prov1", {"title": "golden"})
        self.run_id = self.svc.begin_extraction(
            "f" * 64, "ds1", "geojson", "1.0", "1.0")

    def tearDown(self):
        self.conn.close()

    def test_golden_eval_metrics(self):
        from meridian.match import eval as meval
        labels, _ = meval.build_golden(self.conn, self.svc, self.run_id)
        res = meval.evaluate(self.conn, self.run_id, labels)
        print("\nMATCH EVAL:", {k: res[k] for k in
              ("records", "candidates_written", "precision", "recall",
               "candidate_reduction", "strong_false_positives")})
        # sanity floors — honest, not tuned to look good
        self.assertGreaterEqual(res["recall"], 0.7,
                                f"recall too low: {res['per_record']}")
        self.assertGreaterEqual(res["precision"], 0.5,
                                f"precision too low: {res['per_record']}")
        # the near-duplicate trap must not produce a STRONG wrong match
        gotham = [d for d in res["per_record"]
                  if d["native"] == "gotham-not-metropolis"][0]
        self.assertEqual(gotham["wrong_strong"], 0,
                         f"false strong match on near-dup: {gotham}")
        # negatives should produce few candidates at all
        negs = [d for d in res["per_record"]
                if d["expected"] == ""]
        for d in negs:
            self.assertLessEqual(d["candidates"], 2,
                                 f"negative over-matched: {d}")


if __name__ == "__main__":
    unittest.main()
