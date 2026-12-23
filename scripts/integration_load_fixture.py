#!/usr/bin/env python3
"""Load Campaign 04 integration fixtures into the test database (GEO-0014).

Seeds canonical entities from ``fixtures/integration/places.geojson``,
builds a release, then builds + activates a search index generation so
the live gateway can answer search queries.

Refuses pilot DB (``meridian`` / port 55432) — same guards as bootstrap.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURE_DIR = ROOT / "fixtures" / "integration"
PLACES = FIXTURE_DIR / "places.geojson"
MANIFEST = FIXTURE_DIR / "manifest.json"


def _refuse_pilot() -> None:
    db = os.environ.get("MERIDIAN_PG_DB", "")
    port = os.environ.get("MERIDIAN_PG_PORT", "")
    host = os.environ.get("MERIDIAN_PG_HOST", "127.0.0.1")
    if "test" not in db.lower():
        raise SystemExit(
            f"refusing fixture load: MERIDIAN_PG_DB={db!r} must contain 'test'")
    if port == "55432" or (
            host in ("127.0.0.1", "localhost") and port == "55432"):
        raise SystemExit("refusing fixture load: pilot port 55432 is forbidden")


def _seed_source_record(conn) -> str:
    """Minimal provenance chain matching release-gate expectations."""
    conn.execute(
        "INSERT INTO sources (source_id, record) VALUES ('c04-integration','{}')"
        " ON CONFLICT DO NOTHING")
    conn.execute(
        "INSERT INTO datasets (dataset_id, provider_id, record)"
        " VALUES ('c04-integration','c04-integration','{}')"
        " ON CONFLICT DO NOTHING")
    run_id = conn.execute(
        "INSERT INTO extraction_runs (snapshot_sha256, dataset_id, adapter,"
        " adapter_version, schema_map_version, status)"
        " VALUES ('c04-fixture-snap','c04-integration','geojson','1.0','1.0',"
        " 'completed') RETURNING run_id").fetchone()[0]
    srid = conn.execute(
        "INSERT INTO source_records (run_id, dataset_id, snapshot_sha256,"
        " source_native_id, licence_domain, adapter, adapter_version)"
        " VALUES (%s,'c04-integration','c04-fixture-snap',%s,'open',"
        " 'geojson','1.0') RETURNING source_record_id",
        (run_id, f"fixture-{uuid.uuid4()}")).fetchone()[0]
    return str(srid)


# GeoNames-style placetypes -> canonical entity_class vocabulary
# (meridian/canonical/ids.py VALID_ENTITY_CLASSES; the DB check
# constraint entities_class_check rejects anything else, e.g. the
# GeoNames "locality" code). Unknown placetypes fall back to "place".
_PLACE_CLASS = {
    "locality": "city", "city": "city", "town": "town",
    "village": "village", "hamlet": "village",
    "neighbourhood": "neighbourhood", "suburb": "neighbourhood",
}


def _seed_place(conn, svc, *, name: str, placetype: str, lon: float, lat: float):
    from meridian.canonical import ids
    from meridian.canonical.geometry import GeometryInput

    cls = _PLACE_CLASS.get(placetype, "place")
    eid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO entities (entity_id, entity_class, public_id,"
        " licence_domains) VALUES (%s,%s,%s,%s)",
        (eid, cls, ids.public_id(eid), ["open"]))
    svc.record_assertion("entity", eid, "name", value=name,
                         licence_domains=["open"])
    svc.record_assertion("entity", eid, "country_code", value="USA",
                         licence_domains=["open"])
    svc.record_assertion("entity", eid, "feature_class", value="P",
                         licence_domains=["open"])
    svc.record_assertion("entity", eid, "feature_code", value="PPL",
                         licence_domains=["open"])
    srid = _seed_source_record(conn)
    conn.execute(
        "INSERT INTO provenance_links (from_type, from_id, to_type, to_id,"
        " relation) VALUES ('source_record', %s, 'entity', %s,"
        " 'derived_from') ON CONFLICT DO NOTHING", (srid, eid))
    svc.add_geometry_version(
        eid, GeometryInput(
            payload={"type": "Point", "coordinates": [lon, lat]},
            payload_format="geojson", source_crs="EPSG:4326",
            axis_order="lon_lat"),
        licence_domains=["open"])
    return eid


def main() -> int:
    _refuse_pilot()
    if not PLACES.is_file():
        raise SystemExit(f"missing fixture: {PLACES}")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    fc = json.loads(PLACES.read_text(encoding="utf-8"))
    features = fc.get("features") or []
    expected = int(manifest.get("expected_place_count") or len(features))
    if len(features) != expected:
        raise SystemExit(
            f"fixture count mismatch: got {len(features)}, "
            f"manifest expects {expected}")

    from meridian.canonical.service import CanonicalService
    from meridian.db import connect, migrate
    from meridian.release.engine import ReleaseService
    from meridian.search.service import SearchService

    conn = connect()
    try:
        migrate(conn)
        svc = CanonicalService(conn, actor="integration-fixture")
        svc.trusted = True
        eids = []
        for feat in features:
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if geom.get("type") != "Point" or len(coords) < 2:
                raise SystemExit(f"expected Point features, got {geom!r}")
            eids.append(_seed_place(
                conn, svc,
                name=str(props.get("name") or "unnamed"),
                placetype=str(props.get("placetype") or "locality"),
                lon=float(coords[0]), lat=float(coords[1])))
        conn.commit()

        with tempfile.TemporaryDirectory(prefix="c04-rel-") as tmp:
            rel = ReleaseService(conn, actor="integration-fixture").build(
                {}, Path(tmp) / "rel", formats=["geojson"])
            conn.commit()

        search = SearchService(conn)
        gid = search.start_generation(rel["release_id"])
        conn.commit()
        stats = search.build_generation(gid)
        checks = search.validate_generation(gid)
        if not checks.get("ok"):
            raise SystemExit(f"search validate failed: {checks}")
        search.activate_generation(gid)
        conn.commit()

        out = {
            "ok": True,
            "fixture_id": manifest.get("fixture_id"),
            "entities": len(eids),
            "release_id": rel.get("release_id"),
            "generation_id": gid,
            "search_docs": stats.get("docs"),
            "search_names": stats.get("names"),
            "validate": checks,
        }
        print(json.dumps(out, indent=2, default=str))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
