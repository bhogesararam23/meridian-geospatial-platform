"""Large-scope release builds must not take the in-memory table path.

These tests stub the database. They do not connect to Postgres.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.release.engine import ReleaseError, ReleaseService  # noqa: E402


def _entities(n):
    return [{"entity_id": f"00000000-0000-0000-0000-{i:012d}",
             "entity_class": "place", "licence_domains": ["open"],
             "public_id": None} for i in range(n)]


class BoundedReleaseTest(unittest.TestCase):
    def setUp(self):
        self._prev = os.environ.get("MERIDIAN_RELEASE_FULL_STATE_MAX")
        os.environ["MERIDIAN_RELEASE_FULL_STATE_MAX"] = "2"

    def tearDown(self):
        if self._prev is None:
            os.environ.pop("MERIDIAN_RELEASE_FULL_STATE_MAX", None)
        else:
            os.environ["MERIDIAN_RELEASE_FULL_STATE_MAX"] = self._prev

    def _svc(self):
        svc = ReleaseService(conn=None)
        svc._scope_entities = lambda scope: _entities(3)
        svc._check_gates_sql = lambda ids, allow: []
        return svc

    def test_parquet_refused_when_scope_exceeds_full_state_limit(self):
        svc = self._svc()
        with self.assertRaises(ReleaseError) as ctx:
            svc.build({}, formats=["geoparquet"], release_key="k",
                      store=object())
        self.assertIn("geoparquet", str(ctx.exception))

    def test_geojson_uses_bounded_builder(self):
        svc = self._svc()
        seen = {}

        def bounded(entities, scope, formats, rkey, store):
            seen["n"] = len(entities)
            seen["formats"] = formats
            return {"release_key": rkey, "feature_count": len(entities)}

        svc._build_bounded = bounded
        out = svc.build({}, release_key="k", store=object())
        self.assertEqual(seen["n"], 3)
        self.assertEqual(seen["formats"], ["geojson"])
        self.assertEqual(out["release_key"], "k")

    def test_gate_sql_covers_lineage_quarantine_and_domains(self):
        import inspect
        src = inspect.getsource(ReleaseService._check_gates_sql)
        for needle in ("derived_from", "invalid_quarantined",
                       "unknown licence_domain",
                       "ADR-0008 isolation",
                       "'fail','quarantined'",
                       "subject_id = ANY(%s::text[])"):
            self.assertIn(needle, src)


if __name__ == "__main__":
    unittest.main()
