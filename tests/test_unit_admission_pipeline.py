"""GEO-0011 M9-B: a per-unit dataset flows through the governed pipeline
only via its own recorded admission (real Postgres, file:// fixture)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402
from tests.test_unit_admission import NZL, CHE  # noqa: E402

GJ = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates":
        [[[[174.0, -41.0], [175.0, -41.0], [175.0, -40.0], [174.0, -41.0]]]]},
     "properties": {"shapeName": "Testland Region", "shapeISO": "NZ-TST",
                    "shapeID": "T1", "shapeGroup": "NZL", "shapeType": "ADM1"}}]}


@requires_pg
class UnitPipelineTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.conn.commit()
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ds = root / "datasets"
        self.ds.mkdir()
        card = json.loads((ROOT / "source-manifests/datasets/geoboundaries.json").read_text())
        (self.ds / "geoboundaries.json").write_text(json.dumps(card))
        self.gj = root / "u.geojson"
        self.gj.write_text(json.dumps(GJ))
        from meridian.admission import units as U
        dec = [U.classify_geoboundary(r) for r in (NZL, CHE)]
        U.record_admissions(self.conn, "geoboundaries", dec,
                            index_url="https://x/ALL/ADM1/", index_sha256="b" * 64)
        self.conn.commit()
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _run(self, unit, key):
        from meridian.pipeline import build_engine
        from meridian.workflow.worker import Worker
        eng = build_engine(self.conn)
        sub = eng.submit("ingest_dataset", {
            "dataset_id": "geoboundaries", "unit_key": unit, "licence_domain": "open",
            "adapter": "geojson", "adapter_kwargs": {"id_keys": ["shapeID"]},
            "archive_root": str(self.root / "arc"), "datasets_dir": str(self.ds),
            "url": self.gj.as_uri(), "allow_file": True,
            "mapping_path": str(ROOT / "mappings/geoboundaries.mapping.json"),
            "entity_class": "first_order_admin", "quality_profile": "default",
            "match_config": {"entity_class": "first_order_admin"}}, key)
        self.conn.commit()
        Worker(eng, worker_id="w", lease_ttl=60).run_loop()
        self.conn.commit()
        return self.conn.execute("SELECT status, error FROM workflows WHERE workflow_id=%s",
                                 (sub["workflow_id"],)).fetchone()

    def test_admitted_unit_completes_with_its_own_licence_domain(self):
        st, err = self._run("NZL-ADM1", "unit-nzl-1")
        self.assertEqual(st, "completed", err)
        n, dom = self.conn.execute(
            "SELECT count(*), min(licence_domain) FROM source_records WHERE dataset_id='geoboundaries'").fetchone()
        self.assertEqual((n, dom), (1, "open"))

    def test_quarantined_unit_is_refused_before_any_download(self):
        st, err = self._run("CHE-ADM1", "unit-che-1")
        self.assertEqual(st, "failed")
        self.assertIn("not admitted", (err or {}).get("error", ""))
        self.assertEqual((err or {}).get("category"), "permanent")
        self.assertEqual(self.conn.execute("SELECT count(*) FROM source_records").fetchone()[0], 0)
        self.assertFalse((self.root / "arc").exists() and any((self.root / "arc").rglob("*.geojson")))

    def test_admitted_unit_cannot_be_used_for_another_units_file(self):
        # NZL is admitted, CHE is not: pairing NZL's admission with CHE's URL must fail
        # before any download (no allow_file, so the host/path binding applies)
        from meridian.pipeline import build_engine
        from meridian.workflow.worker import Worker
        eng = build_engine(self.conn)
        sub = eng.submit("ingest_dataset", {
            "dataset_id": "geoboundaries", "unit_key": "NZL-ADM1", "licence_domain": "open",
            "adapter": "geojson", "archive_root": str(self.root / "arc"), "datasets_dir": str(self.ds),
            "url": "https://www.geoboundaries.org/data/snapshots/x/gbOpen/CHE/ADM1/g.geojson",
            "mapping_path": str(ROOT / "mappings/geoboundaries.mapping.json"),
            "entity_class": "first_order_admin", "quality_profile": "default",
            "match_config": {"entity_class": "first_order_admin"}}, "unit-cross-1")
        self.conn.commit()
        Worker(eng, worker_id="w", lease_ttl=60).run_loop()
        self.conn.commit()
        st, err = self.conn.execute("SELECT status, error FROM workflows WHERE workflow_id=%s",
                                    (sub["workflow_id"],)).fetchone()
        self.assertEqual(st, "failed")
        self.assertIn("does not match the download URL recorded", err["error"])
        arc = self.root / "arc"
        files = [str(p) for p in arc.rglob("*") if p.is_file() and p.name != "ledger.jsonl"] if arc.exists() else []
        if arc.exists() and (arc / "ledger.jsonl").exists():
            self.assertEqual((arc / "ledger.jsonl").read_text().strip(), "", "no ledger entry")
        self.assertEqual(files, [], "nothing may be archived")

    def test_unit_pipeline_without_admission_row_is_refused(self):
        st, err = self._run("ZZZ-ADM1", "unit-zzz-1")
        self.assertEqual(st, "failed")


if __name__ == "__main__":
    unittest.main()
