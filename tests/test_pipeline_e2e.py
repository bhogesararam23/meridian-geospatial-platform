#!/usr/bin/env python3
"""GEO-0005: full ingest pipeline E2E — acquire -> extract -> map ->
match -> quality -> propose -> verify -> decide, real Postgres.

Uses a local file:// GeoJSON fixture and a temp registry card; exercises
the real archive, extraction runner, mapping, matcher, quality engine,
proposal service and policy engine through the durable workflow engine.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402

GEOJSON = {
    "type": "FeatureCollection",
    "features": [
        {"type": "Feature", "id": "p1",
         "geometry": {"type": "Point", "coordinates": [10.0, 50.0]},
         "properties": {"name": "Testville", "population": "1200"}},
        {"type": "Feature", "id": "p2",
         "geometry": {"type": "Point", "coordinates": [2.35, 48.85]},
         "properties": {"name": "Pariville", "population": "2.1"}},
        {"type": "Feature", "id": "p3",
         "geometry": None,
         "properties": {"name": "Attributetown"}},
    ],
}

MAPPING = {
    "mapping_version": "1.0",
    "entity_class": "city",
    "attributes": {
        "name": "name",
        "population": {"field": "population", "type": "number"},
    },
}


def _card(dataset_id: str, file_url: str) -> dict:
    return {
        "schema_version": "1.0",
        "dataset_id": dataset_id,
        "provider_id": "test-prov",
        "title": "E2E fixture",
        "category": "places",
        "coverage": {"type": "global"},
        "access": {
            "landing_page": "https://example.com/ds",
            "download_urls": [{"url": file_url, "format": "geojson",
                               "access": "direct"}],
            "formats": ["geojson"],
            "access_mechanism": "direct_download",
            "auth_required": "none",
            "availability": "available",
        },
        "licence": {
            "name": "CC0", "spdx_id": "CC0-1.0",
            "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "scope": "dataset",
            "permissions": {"redistribution": "yes", "modification": "yes",
                            "commercial_use": "yes", "share_alike": "no"},
            "database_rights": "none_identified",
            "restrictions": [],
            "verification": {"status": "verified", "method": "t",
                             "evaluated_at": "2026-12-02"},
        },
        "licence_domain": "open",
        "evaluation_status": "verified",
        "admission_status": "accepted",
        "evidence": [{"url": "https://example.com/lic", "supports": ["licence"],
                      "checked_at": "2026-12-02", "result": "ok"}],
    }


@requires_pg
class PipelineE2ETest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.archive_root = root / "arc"
        self.datasets_dir = root / "datasets"
        self.datasets_dir.mkdir()
        gj = root / "places.geojson"
        gj.write_text(json.dumps(GEOJSON), encoding="utf-8")
        card = _card("e2e-places", gj.as_uri())
        (self.datasets_dir / "e2e-places.json").write_text(
            json.dumps(card), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def test_full_ingest_pipeline(self):
        from meridian.pipeline import build_engine
        from meridian.workflow.worker import Worker
        engine = build_engine(self.conn)
        worker = Worker(engine, worker_id="e2e-w1", lease_ttl=60)
        wf = engine.submit("ingest_dataset", {
            "dataset_id": "e2e-places",
            "licence_domain": "open",
            "adapter": "geojson",
            "archive_root": str(self.archive_root),
            "datasets_dir": str(self.datasets_dir),
            "allow_file": True,
            "entity_class": "city",
            "quality_profile": "city",
            "mapping": MAPPING,
            "match_config": {"entity_class": "city"},
        }, "e2e-ingest-0001")
        n = worker.run_loop()
        self.assertEqual(n, 8, f"expected 8 stages, ran {n}")

        wf_id = wf["workflow_id"]
        # workflow completed
        w = engine.get_workflow(wf_id)
        self.assertEqual(w["status"], "completed", w.get("error"))
        # canonical effects: 3 entities (p3 has no geometry -> entity w/o geom)
        ents = self.conn.execute(
            "SELECT e.entity_id, e.entity_class FROM entities e"
            " ORDER BY e.created_at").fetchall()
        self.assertEqual(len(ents), 3)
        # names became assertions
        names = self.conn.execute(
            "SELECT a.value #>> '{}' FROM assertions a"
            " WHERE a.predicate='name' ORDER BY 1").fetchall()
        self.assertEqual(sorted(n[0] for n in names),
                         ["Attributetown", "Pariville", "Testville"])
        # geometry only for the two with coords
        geoms = self.conn.execute(
            "SELECT count(*) FROM geometry_versions WHERE superseded_at IS NULL"
        ).fetchone()[0]
        self.assertEqual(geoms, 2)
        # proposals all decided accepted
        props = self.conn.execute(
            "SELECT status, count(*) FROM proposals GROUP BY status"
        ).fetchall()
        self.assertTrue(all(s == "accepted" for s, _ in props), props)
        # quality assessments persisted
        qa = self.conn.execute(
            "SELECT count(*) FROM quality_assessments").fetchone()[0]
        self.assertGreater(qa, 10)
        # workflow stages all succeeded
        stages = self.conn.execute(
            "SELECT stage, status FROM workflow_stages"
            " WHERE workflow_id=%s ORDER BY seq",
            (wf_id,)).fetchall()
        self.assertEqual(len(stages), 8)
        self.assertTrue(all(s[1] == "completed" for s in stages), stages)


if __name__ == "__main__":
    unittest.main()
