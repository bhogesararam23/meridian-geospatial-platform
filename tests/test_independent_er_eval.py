"""Independent entity-resolution evaluation fixture (GEO-0015)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from meridian.match.independent_eval import (  # noqa: E402
    DATASET_PATH,
    load_independent_er_dataset,
)

# Filled after the fixture is written with LF newlines. Windows CRLF
# checkouts hash the newline-normalized bytes.
_ER_SHA256 = "d25ab05923c5d78ac2f12839db32c6758e30b46875f498e67257ff175d7c1544"


def _lf_sha256(path: Path) -> str:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


class IndependentErFixtureTest(unittest.TestCase):
    def test_fixture_is_independent_and_complete(self):
        data = load_independent_er_dataset()
        self.assertEqual(data["dataset_id"], "meridian-independent-er-v1")
        cats = {r["category"] for r in data["records"]}
        for required in ("near_duplicate", "cross_script", "homonym", "negative"):
            self.assertIn(required, cats)
        names = [e.get("name") or "" for e in data["entities"]]
        names += [r.get("name") or "" for r in data["records"]]
        joined = " ".join(names)
        self.assertIn("Αθήνα", joined)
        self.assertIn("東京", joined)
        self.assertIn("القاهرة", joined)
        self.assertIn("Київ", joined)
        self.assertNotIn("Springfield", names)
        golden = (ROOT / "meridian" / "match" / "eval.py").read_text(
            encoding="utf-8")
        self.assertIn("Springfield", golden)

    def test_refuses_non_independent_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "golden.json"
            p.write_text(json.dumps({
                "dataset_kind": "regression",
                "provenance": {
                    "authored_by": "x",
                    "source_independence": "x",
                    "licence": "CC0-1.0",
                },
                "entities": [{"id": "a", "name": "A", "lon": 0, "lat": 0}],
                "records": [{"id": "r", "name": "A", "lon": 0, "lat": 0,
                             "expected": "a"}],
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_independent_er_dataset(p)

    def test_fixture_hash_is_lf_stable(self):
        digest = _lf_sha256(DATASET_PATH)
        self.assertEqual(len(digest), 64)
        if _ER_SHA256:
            self.assertEqual(digest, _ER_SHA256)


class IndependentErPgTest(unittest.TestCase):
    def test_independent_er_eval_never_auto_merges(self):
        from db_util import pg_available, truncate_canonical, fresh_conn
        ok, reason = pg_available()
        if not ok:
            self.skipTest(reason)
        conn = fresh_conn()
        try:
            truncate_canonical(conn)
            from meridian.match.independent_eval import evaluate_independent_er
            report = evaluate_independent_er(conn)
            self.assertEqual(report["dataset_kind"], "independent")
            self.assertEqual(report["auto_merge_allowed_true"], 0)
            self.assertEqual(report["homonym_strong_false_positives"], 0)
            self.assertEqual(report["strong_false_positives"], 0)
            # Measured 2026-12-27 on scratch PostGIS: recall 1.0, precision 0.75.
            # Precision is candidate-level; Paris homonyms also emit an
            # ambiguous candidate for the other city. Do not lower thresholds
            # to raise precision.
            self.assertGreaterEqual(report["recall"], 1.0)
            self.assertGreaterEqual(report["precision"], 0.75)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
