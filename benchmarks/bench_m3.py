#!/usr/bin/env python3
"""GEO-0005 (M3) benchmarks — extraction, mapping, matching, quality,
proposal processing and release build throughput on the dev Postgres DB.

Requires MERIDIAN_PG_* env vars (see .env.example). Uses a dedicated
bench dataset id; does NOT truncate canonical tables. Writes raw JSON to
benchmarks/results/m3_pipeline.json.

Usage: python benchmarks/bench_m3.py [--records 3000] [--propose 500]
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DS = "bench-m3-pipeline"
MAPPING = {
    "mapping_version": "1.0",
    "entity_class": "poi",
    "attributes": {
        "name": "name",
        "kind": {"field": "kind", "type": "string"},
    },
    "geometry": {"required": False},
    "external_ids": [{"namespace": "bench", "field": "fid"}],
}


def make_geojson(n: int) -> bytes:
    """Deterministic synthetic features: grid of points + some polygons."""
    feats = []
    for i in range(n):
        lon = -180.0 + (i % 100) * 3.6
        lat = -60.0 + (i // 100) * 4.0
        if i % 10 == 0:
            geom = {"type": "Polygon", "coordinates": [[
                [lon, lat], [lon + 0.5, lat], [lon + 0.5, lat + 0.5],
                [lon, lat + 0.5], [lon, lat]]]}
        else:
            geom = {"type": "Point", "coordinates": [lon, lat]}
        feats.append({
            "type": "Feature", "id": f"b{i}",
            "geometry": geom,
            "properties": {"name": f"BenchFeature{i:05d}",
                           "kind": "bench", "fid": f"b{i}"}})
    return json.dumps({"type": "FeatureCollection",
                       "features": feats}).encode()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", type=int, default=3000)
    ap.add_argument("--propose", type=int, default=500)
    ap.add_argument("--tag", default="r1",
                    help="dataset suffix — extraction dedups on snapshot "
                         "sha256, so reruns need a fresh tag")
    args = ap.parse_args()
    ds = f"{DS}-{args.tag}"

    from meridian.db import connect
    from meridian.canonical.service import CanonicalService
    from meridian.extract.runner import run_extraction
    from meridian.extract.mapping import apply_mapping, load_mapping
    from meridian.match.engine import MatchEngine
    from meridian.quality.engine import QualityEngine
    from meridian.canonical.proposals import ProposalService

    conn = connect()
    res: dict = {"records": args.records, "propose": args.propose,
                 "dataset_id": ds}
    try:
        data = make_geojson(args.records)
        sha = hashlib.sha256(data).hexdigest()

        # ---- extraction ----
        svc = CanonicalService(conn, actor="bench/m3")
        svc.upsert_dataset(ds, "bench-prov", {"title": "M3 bench"})
        conn.commit()
        t0 = time.perf_counter()
        ext = run_extraction(conn, data, dataset_id=ds, adapter="geojson",
                             licence_domain="open", snapshot_sha256=sha)
        conn.commit()
        t_ext = time.perf_counter() - t0
        res["extraction"] = {
            "records": ext["records_accepted"],
            "rejected": ext["records_rejected"],
            "total_s": round(t_ext, 3),
            "records_per_s": round(ext["records_accepted"] / t_ext, 1)}
        run_id = ext["run_id"]

        # ---- mapping (in-memory apply over staged records) ----
        spec = load_mapping(MAPPING)
        rows = conn.execute(
            "SELECT source_record_id, dataset_id, source_native_id,"
            " attributes, geometry_wkb, source_crs, axis_order,"
            " licence_domain FROM source_records WHERE run_id=%s",
            (run_id,)).fetchall()
        t0 = time.perf_counter()
        mapped = 0
        for r in rows:
            rec = {"source_record_id": str(r[0]), "dataset_id": r[1],
                   "source_native_id": r[2], "attributes": r[3] or {},
                   "licence_domain": r[7], "geometry": None}
            if r[4] is not None:
                rec["geometry"] = {"payload": bytes(r[4]).hex(),
                                   "payload_format": "wkb",
                                   "source_crs": r[5],
                                   "axis_order": r[6],
                                   "height_type": "unknown"}
            try:
                apply_mapping(rec, spec)
                mapped += 1
            except ValueError:
                pass
        t_map = time.perf_counter() - t0
        res["mapping"] = {"mapped": mapped,
                          "total_s": round(t_map, 3),
                          "records_per_s": round(mapped / t_map, 1)}

        # ---- matching ----
        t0 = time.perf_counter()
        mstats = MatchEngine(conn, actor="bench/m3").match_run(
            run_id, {"entity_class": "poi"})
        conn.commit()
        t_match = time.perf_counter() - t0
        res["matching"] = {"total_s": round(t_match, 3), **mstats}

        # ---- quality ----
        t0 = time.perf_counter()
        q = QualityEngine(conn, actor="bench/m3").assess_run(
            run_id, profile_name="default", entity_class="poi")
        conn.commit()
        t_q = time.perf_counter() - t0
        res["quality"] = {
            "total_s": round(t_q, 3), "records": q.get("records"),
            "outcomes": q.get("outcomes"),
            "assessments_written": sum(q.get("outcomes", {}).values())
            if isinstance(q.get("outcomes"), dict) else None,
            "records_per_s": round(q.get("records", 0) / t_q, 1)}

        # ---- proposals (bounded subset) ----
        ps = ProposalService(conn)
        from meridian.extract.mapping import proposals_for_record
        t0 = time.perf_counter()
        submitted = 0
        for r in rows[: args.propose]:
            rec = {"source_record_id": str(r[0]), "dataset_id": r[1],
                   "source_native_id": r[2], "attributes": r[3] or {},
                   "licence_domain": r[7], "geometry": None}
            if r[4] is not None:
                rec["geometry"] = {"payload": bytes(r[4]).hex(),
                                   "payload_format": "wkb",
                                   "source_crs": r[5],
                                   "axis_order": r[6],
                                   "height_type": "unknown"}
            try:
                mapped_rec = apply_mapping(rec, spec)
            except ValueError:
                continue
            for pspec in proposals_for_record(rec, mapped_rec, spec):
                pspec["agent_id"] = "bench/m3"
                try:
                    ps.submit(**pspec)
                    submitted += 1
                except Exception:  # noqa: S110 — duplicate/invalid proposals are skipped in benchmarks
                    pass
        conn.commit()
        t_prop = time.perf_counter() - t0
        res["proposals"] = {"submitted": submitted,
                            "total_s": round(t_prop, 3),
                            "per_s": round(submitted / t_prop, 1)}

        out = ROOT / "benchmarks" / "results" / "m3_pipeline.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=2), encoding="utf-8")
        print(json.dumps(res, indent=2))
        print(f"wrote {out}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
