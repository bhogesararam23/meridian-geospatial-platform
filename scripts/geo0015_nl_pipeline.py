#!/usr/bin/env python3
"""GEO-0015 Netherlands administrative pipeline on a scratch database.

Runs the governed path:
  OGC acquire (PDOK BRK) -> ingest_dataset -> canonical release ->
  tiles -> search generation -> .mrregion package + verify.

Refuses the operator pilot (port 55432 / database ``meridian``) and any
database whose name contains ``test`` (pytest truncates those). The
operator E2E database name must contain ``e2e``.
Does not write bulk snapshots into Git.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

COLLECTIONS = (
    ("landgebied", "mappings/pdok-brk-land.mapping.json", "country"),
    ("provinciegebied", "mappings/pdok-brk-provincie.mapping.json",
     "first_order_admin"),
    ("gemeentegebied", "mappings/pdok-brk-gemeente.mapping.json", "boundary"),
)

NL_BBOX = (3.31, 50.75, 7.23, 53.56)


def _refuse_pilot() -> None:
    db = os.environ.get("MERIDIAN_PG_DB", "")
    port = os.environ.get("MERIDIAN_PG_PORT", "")
    name = db.lower()
    if port == "55432" or name in ("", "meridian"):
        raise SystemExit(
            "refusing NL pipeline: pilot database/port is forbidden")
    if "test" in name:
        raise SystemExit(
            f"refusing NL pipeline: MERIDIAN_PG_DB={db!r} contains 'test'; "
            "pytest truncates those databases. Use a name containing 'e2e'.")
    if "e2e" not in name:
        raise SystemExit(
            f"refusing NL pipeline: MERIDIAN_PG_DB={db!r} must contain 'e2e'")


def _drain(engine) -> int:
    from meridian.workflow.worker import Worker
    n = Worker(engine, worker_id="geo0015-nl", lease_ttl=120).run_loop(
        max_wait_s=900.0)
    engine.conn.commit()
    return n


def _workflow_status(conn, workflow_id: str) -> tuple[str, dict | None]:
    return conn.execute(
        "SELECT status, error FROM workflows WHERE workflow_id=%s",
        (workflow_id,)).fetchone()


def main() -> int:
    _refuse_pilot()
    os.environ.setdefault("MERIDIAN_STORE", "local://data/artifacts")
    archive_root = os.environ.get("MERIDIAN_ARCHIVE_ROOT", "data/archive")
    out_dir = Path(os.environ.get(
        "MERIDIAN_NL_EVIDENCE_DIR", "data/local/geo0015-nl"))
    out_dir.mkdir(parents=True, exist_ok=True)

    from meridian.db import connect, migrate
    from meridian.pipeline import build_engine
    from meridian.release.engine import ReleaseService
    from meridian.region import registry as rg
    from meridian.region.package import verify_package
    from meridian.storage import open_store

    conn = connect()
    evidence: dict = {
        "started_at": datetime.now(UTC).isoformat(),
        "database": os.environ.get("MERIDIAN_PG_DB"),
        "port": os.environ.get("MERIDIAN_PG_PORT"),
        "collections": {},
    }
    try:
        evidence["migrations"] = migrate(conn)
        conn.commit()
        engine = build_engine(conn)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

        for collection, mapping, entity_class in COLLECTIONS:
            key = f"geo0015-nl-{collection}-{stamp}"
            sub = engine.submit("ingest_dataset", {
                "dataset_id": "pdok-bestuurlijke-gebieden",
                "ogc_collection": collection,
                "licence_domain": "open",
                "adapter": "geojson",
                "adapter_kwargs": {"id_keys": ["identificatie"]},
                "archive_root": archive_root,
                "mapping_path": str(ROOT / mapping),
                "entity_class": entity_class,
                "quality_profile": "default",
                "match_config": {"entity_class": entity_class},
            }, key)
            conn.commit()
            _drain(engine)
            status, err = _workflow_status(conn, sub["workflow_id"])
            evidence["collections"][collection] = {
                "workflow_id": sub["workflow_id"],
                "status": status,
                "error": err,
            }
            if status != "completed":
                evidence["ok"] = False
                (out_dir / "evidence.json").write_text(
                    json.dumps(evidence, indent=2, default=str),
                    encoding="utf-8")
                print(json.dumps(evidence, indent=2, default=str))
                return 1

        counts = dict(conn.execute(
            "SELECT entity_class, count(*) FROM entities"
            " WHERE lifecycle_status='active' GROUP BY entity_class"
        ).fetchall())
        evidence["entity_counts"] = {k: int(v) for k, v in counts.items()}

        store = open_store()
        rel = ReleaseService(conn, actor="geo0015-nl", store=store).build(
            {}, formats=["geojson"], release_key=f"rel-nl-admin-{stamp}")
        ReleaseService(conn, actor="geo0015-nl", store=store).activate(
            rel["release_id"], reason="GEO-0015 NL admin scratch release")
        conn.commit()
        evidence["release"] = {
            "release_id": rel["release_id"],
            "release_key": rel["release_key"],
            "manifest_sha256": rel.get("manifest_sha256"),
        }

        tile_sub = engine.submit("tile_build", {
            "release_key": rel["release_key"],
            "matrix_ids": ["webmerc"],
            "zooms": [0, 1, 2, 3, 4, 5, 6],
            "store_spec": os.environ["MERIDIAN_STORE"],
        }, f"geo0015-nl-tiles-{stamp}")
        conn.commit()
        _drain(engine)
        tstatus, terr = _workflow_status(conn, tile_sub["workflow_id"])
        evidence["tiles"] = {"workflow_id": tile_sub["workflow_id"],
                             "status": tstatus, "error": terr}
        if tstatus != "completed":
            evidence["ok"] = False
            (out_dir / "evidence.json").write_text(
                json.dumps(evidence, indent=2, default=str), encoding="utf-8")
            print(json.dumps(evidence, indent=2, default=str))
            return 1
        tileset = conn.execute(
            "SELECT tileset_key, status, tile_count, pmtiles_sha256"
            " FROM tile_tilesets ORDER BY tileset_key").fetchall()
        evidence["tiles"]["tilesets"] = [
            {"tileset_key": r[0], "status": r[1], "tile_count": int(r[2]),
             "pmtiles_sha256": r[3]} for r in tileset
        ]

        search_sub = engine.submit("search_index", {
            "release_key": rel["release_key"],
            "scope": "nl",
            "countries": ["NL"],
        }, f"geo0015-nl-search-{stamp}")
        conn.commit()
        _drain(engine)
        sstatus, serr = _workflow_status(conn, search_sub["workflow_id"])
        evidence["search"] = {"workflow_id": search_sub["workflow_id"],
                              "status": sstatus, "error": serr}
        if sstatus != "completed":
            evidence["ok"] = False
            (out_dir / "evidence.json").write_text(
                json.dumps(evidence, indent=2, default=str), encoding="utf-8")
            print(json.dumps(evidence, indent=2, default=str))
            return 1
        gen = conn.execute(
            "SELECT generation_id::text, status, doc_count FROM"
            " search_index_generations WHERE status='active'"
            " ORDER BY created_at DESC LIMIT 1").fetchone()
        evidence["search"]["active"] = {
            "generation_id": gen[0], "status": gen[1],
            "doc_count": int(gen[2] or 0),
        } if gen else None

        rg.define_region(
            conn, "nl", "Netherlands",
            {"west": NL_BBOX[0], "south": NL_BBOX[1],
             "east": NL_BBOX[2], "north": NL_BBOX[3]},
            countries=["NL"],
            description="GEO-0015 Netherlands administrative region")
        built = rg.build_release(conn, "nl", store=store, include=("vector",))
        activated = rg.activate_release(
            conn, built["release_id"], reason="GEO-0015 NL scratch")
        pkg_path = out_dir / "nl.mrregion"
        from meridian.storage import read_ref
        pkg_path.write_bytes(read_ref(built["locator"]))
        verified = verify_package(pkg_path, deep=True)
        evidence["region"] = {
            "release": built,
            "activated": activated,
            "package_path": str(pkg_path),
            "verify": verified,
        }
        evidence["ok"] = bool(verified.get("ok"))
        evidence["finished_at"] = datetime.now(UTC).isoformat()
        (out_dir / "evidence.json").write_text(
            json.dumps(evidence, indent=2, default=str), encoding="utf-8")
        print(json.dumps(evidence, indent=2, default=str))
        return 0 if evidence["ok"] else 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
