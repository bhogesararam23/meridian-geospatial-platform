#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.idempotency_store import (  # noqa: E402
    load_completed_keys,
    plan_append_completed,
    plan_idempotency_filter,
)


class AcquireIdempotencyStoreTest(unittest.TestCase):
    def test_load_filter_append(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "done.json"
            p.write_text(json.dumps(["k1", "k2"]), encoding="utf-8")
            loaded = load_completed_keys(p)
            self.assertTrue(loaded["ok"])
            self.assertEqual(loaded["key_count"], 2)
            filt = plan_idempotency_filter(
                [
                    {"job_id": "j1", "idempotency_key": "k1", "kind": "extract"},
                    {"job_id": "j2", "idempotency_key": "k3", "kind": "hash"},
                ],
                loaded["keys"],
            )
            self.assertEqual(filt["skip_count"], 1)
            self.assertEqual(filt["accept_count"], 1)
            self.assertFalse(filt["executed"])
            ap = plan_append_completed(p, ["k3", "k1"], existing=loaded["keys"])
            self.assertEqual(ap["added_count"], 1)
            self.assertEqual(ap["added"], ["k3"])


if __name__ == "__main__":
    unittest.main()
