"""M2 canonical benchmarks — real PostGIS, synthetic data.

Measures: source_record insert, assertion insert, proposal submit+decide,
bitemporal query latency, spatial query latency, external-id lookup,
provenance traversal. Run:

    MERIDIAN_PG_PASSWORD=... MERIDIAN_PG_PORT=55432 python benchmarks/bench_canonical.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from meridian.db import connect, migrate
from meridian.canonical.service import CanonicalService
from meridian.canonical.proposals import ProposalService
from meridian.canonical.geometry import GeometryInput
from meridian.extract.runner import run_extraction

RESULTS = Path(__file__).parent / "RESULTS_M2.md"


def timeit(fn, n=1):
    t0 = time.perf_counter()
    for _ in range(n):
        fn()
    return (time.perf_counter() - t0) / n


def main() -> int:
    conn = connect()
    migrate(conn)
    conn.commit()
    svc = CanonicalService(conn, actor="bench")
    ps = ProposalService(conn, actor="bench")

    # clean slate
    conn.execute("TRUNCATE entities, assertions, source_records, extraction_runs,"
                 " proposals, proposal_verdicts, policy_decisions, change_events,"
                 " representations, geometry_versions, relationships,"
                 " external_identifier_mappings, provenance_links CASCADE")
    svc.upsert_source("bench", {"provider_id": "bench"})
    svc.upsert_dataset("bench-ds", "bench", {"dataset_id": "bench-ds"})
    conn.commit()

    out = {"environment": {
        "python": sys.version.split()[0],
        "postgres": conn.execute("SHOW server_version").fetchone()[0],
        "postgis": conn.execute("SELECT postgis_version()").fetchone()[0].split()[0],
        "host": "local docker postgis/postgis:16-3.4",
    }, "measurements": {}}
    m = out["measurements"]

    # ---- source_records via extraction ----
    gj = json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": f"f{i}", "properties": {"i": i},
         "geometry": {"type": "Point", "coordinates": [i % 360 - 180, i % 170 - 85]}}
        for i in range(2000)]}).encode()
    t = time.perf_counter()
    run_extraction(conn, gj, dataset_id="bench-ds", licence_domain="open", actor="bench")
    conn.commit()
    dt = time.perf_counter() - t
    m["extraction_2000_records_s"] = round(2000 / dt, 1)
    m["extraction_2000_records_total_s"] = round(dt, 3)

    # ---- assertion insert throughput ----
    srid = conn.execute("SELECT source_record_id FROM source_records LIMIT 1").fetchone()[0]
    N = 2000
    t0 = time.perf_counter()
    for i in range(N):
        svc.record_assertion("source_record", srid, f"attr_{i % 50}",
                             value=i, licence_domains=["open"])
    conn.commit()
    m["assertion_insert_per_s"] = round(N / (time.perf_counter() - t0), 1)

    # ---- proposal submit+decide throughput ----
    PN = 200
    t0 = time.perf_counter()
    for i in range(PN):
        r = ps.submit("assertion_add",
                      {"subject_type": "source_record", "subject_id": srid,
                       "predicate": f"bench_{i}", "value": i},
                      ["open"], agent_id="bench", idempotency_key=f"bench-p-{i:05d}")
        ps.record_verdict(r["proposal_id"], "bench-validator", "1", "pass")
        ps.decide(r["proposal_id"])
    conn.commit()
    m["proposal_submit_verdict_decide_per_s"] = round(PN / (time.perf_counter() - t0), 2)

    # ---- bitemporal query latency ----
    eid = str(conn.execute("SELECT entity_id FROM entities LIMIT 1").fetchone()[0]) \
        if conn.execute("SELECT count(*) FROM entities").fetchone()[0] else None
    if not eid:
        r = ps.submit("entity_create",
                      {"entity_class": "city", "attributes": {"name": "b"}},
                      ["open"], agent_id="bench", idempotency_key="bench-ent-0001")
        ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        ps.decide(r["proposal_id"])
        conn.commit()
        eid = conn.execute(
            "SELECT affected_ids->>0 FROM change_events WHERE event_type='entity_created'"
            " ORDER BY occurred_at DESC LIMIT 1").fetchone()[0]
    # add assertions with varied valid time
    for i in range(500):
        svc.record_assertion("entity", eid, "hist_attr", value=i,
                             valid_from=f"20{10 + i % 15}-01-01",
                             licence_domains=["open"])
    conn.commit()
    lat = []
    for i in range(100):
        t = time.perf_counter()
        svc.assertions_for("entity", eid, as_of_world=f"202{i % 10}-06-01")
        lat.append((time.perf_counter() - t) * 1000)
    lat.sort()
    m["bitemporal_query_ms_p50"] = round(lat[50], 2)
    m["bitemporal_query_ms_p95"] = round(lat[95], 2)

    # ---- spatial query latency ----
    gvid_rows = conn.execute("SELECT count(*) FROM geometry_versions").fetchone()[0]
    if gvid_rows == 0:
        for i in range(500):
            svc.add_geometry_version(
                eid, GeometryInput(
                    payload={"type": "Point",
                             "coordinates": [(i * 37) % 360 - 180, (i * 53) % 170 - 85]},
                    payload_format="geojson", source_crs="OGC:CRS84",
                    axis_order="lon_lat"), licence_domains=["open"])
        conn.commit()
    lat = []
    for i in range(100):
        t = time.perf_counter()
        conn.execute(
            "SELECT count(*) FROM geometry_versions WHERE geom && "
            "ST_MakeEnvelope(%s,%s,%s,%s,4326)",
            ((i * 10) % 300 - 180, (i * 7) % 100 - 50,
             (i * 10) % 300 - 170, (i * 7) % 100 - 40)).fetchone()
        lat.append((time.perf_counter() - t) * 1000)
    lat.sort()
    m["spatial_bbox_query_ms_p50"] = round(lat[50], 2)
    m["spatial_bbox_query_ms_p95"] = round(lat[95], 2)
    m["geometry_versions_count"] = conn.execute(
        "SELECT count(*) FROM geometry_versions").fetchone()[0]

    # ---- external id lookup ----
    for i in range(500):
        svc.map_external_id("bench", f"ext-{i:05d}", entity_id=eid,
                            status="candidate")
    conn.commit()
    lat = []
    for i in range(200):
        t = time.perf_counter()
        svc.resolve_external_id("bench", f"ext-{i % 500:05d}")
        lat.append((time.perf_counter() - t) * 1000)
    lat.sort()
    m["external_id_lookup_ms_p50"] = round(lat[100], 2)
    m["external_id_lookup_ms_p95"] = round(lat[190], 2)

    # ---- provenance traversal ----
    for i in range(200):
        a = svc.record_assertion("entity", eid, "prov_attr", value=i,
                                 origin_type="process", origin_id=None,
                                 licence_domains=["open"])
        svc.link("assertion", a, "entity", eid, "supports")
    conn.commit()
    t = time.perf_counter()
    links = svc.provenance_for("entity", eid, direction="in", depth=3)
    m["provenance_traversal_200_links_s"] = round(200 / (time.perf_counter() - t), 1)
    m["provenance_links_returned"] = len(links)

    # ---- table sizes ----
    for tname in ("entities", "assertions", "source_records", "geometry_versions",
                  "proposals", "change_events"):
        m[f"rows_{tname}"] = conn.execute(
            f"SELECT count(*) FROM {tname}").fetchone()[0]  # noqa: S608 — tname from fixed literal tuple above
    m["db_size_mb"] = conn.execute(
        "SELECT pg_database_size(current_database())").fetchone()[0] / 1e6

    conn.close()
    RESULTS.write_text(
        "# M2 Canonical Benchmarks\n\n```json\n" + json.dumps(out, indent=2) + "\n```\n",
        encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
