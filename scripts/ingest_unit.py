#!/usr/bin/env python3
"""Run ONE admitted per-unit dataset through the governed ingest pipeline
(GEO-0011 M9-B). Refuses (workflow fails permanently in `acquire`) unless the
unit's latest recorded admission is `admitted`.

  python scripts/ingest_unit.py --unit NZL-ADM1 --url <simplified geojson URL>
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--dataset", default="geoboundaries")
    ap.add_argument("--run-tag", default="1")
    a = ap.parse_args()
    from meridian.db import connect
    from meridian.pipeline import build_engine
    from meridian.workflow.worker import Worker
    conn = connect()
    eng = build_engine(conn)
    sub = eng.submit("ingest_dataset", {
        "dataset_id": a.dataset, "unit_key": a.unit, "licence_domain": "open",
        "adapter": "geojson", "adapter_kwargs": {"id_keys": ["shapeID"]},
        "url": a.url, "mapping_path": "mappings/geoboundaries.mapping.json",
        "entity_class": "first_order_admin", "quality_profile": "default",
        "match_config": {"entity_class": "first_order_admin"}},
        f"unit-{a.dataset}-{a.unit}-{a.url[-40:]}-r{a.run_tag}")
    conn.commit()
    Worker(eng, worker_id="ingest-unit", lease_ttl=600).run_loop()
    conn.commit()
    wf = sub["workflow_id"]
    st, err = conn.execute("SELECT status, error FROM workflows WHERE workflow_id=%s", (wf,)).fetchone()
    stages = conn.execute("SELECT stage, status, output FROM workflow_stages"
                          " WHERE workflow_id=%s ORDER BY seq", (wf,)).fetchall()
    print(json.dumps({"unit": a.unit, "workflow": wf, "status": st, "error": err,
                      "stages": [(n, s) for n, s, _ in stages],
                      "decide": next((o for n, _, o in stages if n == "decide"), None)},
                     default=str, indent=1))
    return 0 if st == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
