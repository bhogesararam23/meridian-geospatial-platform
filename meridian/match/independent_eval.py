"""Independent entity-resolution evaluation (GEO-0015).

Scores MatchEngine against a frozen public-place fixture that is not the
GEO-0005 Springfield golden world and is not sampled from Meridian
candidate_matches or source_records. Thresholds are not tuned here.
The matcher never sees the expected labels.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .engine import MatchEngine

DATASET_PATH = (
    Path(__file__).resolve().parents[2]
    / "fixtures" / "eval" / "independent_er_v1.json"
)


def load_independent_er_dataset(path: str | Path = DATASET_PATH) -> dict:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("dataset_kind") != "independent":
        raise ValueError(
            f"{p}: dataset_kind={data.get('dataset_kind')!r} is not "
            "'independent'; refusing to report a regression fixture as "
            "independent entity-resolution evaluation"
        )
    prov = data.get("provenance") or {}
    for req in ("authored_by", "source_independence", "licence"):
        if not prov.get(req):
            raise ValueError(f"{p}: missing provenance.{req}")
    if not isinstance(data.get("entities"), list) or not data["entities"]:
        raise ValueError(f"{p}: entities must be a non-empty list")
    if not isinstance(data.get("records"), list) or not data["records"]:
        raise ValueError(f"{p}: records must be a non-empty list")
    entity_ids = {e["id"] for e in data["entities"]}
    for rec in data["records"]:
        exp = rec.get("expected")
        if exp is not None and exp not in entity_ids:
            raise ValueError(f"{p}: record {rec.get('id')!r} expected unknown entity {exp!r}")
    return data


def _seed(conn, svc, data: dict, snapshot: str) -> tuple[str, dict, dict]:
    from meridian.canonical import ids
    from meridian.canonical.geometry import GeometryInput, geojson_to_wkb

    svc.upsert_dataset("independent-er-eval", "independent-er",
                       {"title": "independent ER eval"})
    run_id = svc.begin_extraction(
        snapshot, "independent-er-eval", "geojson", "1.0", "1.0")
    entity_ids: dict[str, str] = {}
    for ent in data["entities"]:
        eid_uuid = uuid.uuid4()
        eid = str(eid_uuid)
        conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id,"
            " licence_domains) VALUES (%s,'place',%s,'{open}')",
            (eid, ids.public_id(eid_uuid)))
        svc.record_assertion("entity", eid, "name", value=ent["name"],
                             licence_domains=["open"])
        svc.add_geometry_version(
            eid, GeometryInput(
                payload={"type": "Point",
                         "coordinates": [ent["lon"], ent["lat"]]},
                payload_format="geojson", source_crs="EPSG:4326",
                axis_order="lon_lat"), licence_domains=["open"])
        entity_ids[ent["id"]] = eid

    labels: dict[str, dict] = {}
    for rec in data["records"]:
        attrs = {"name": rec["name"]} if rec.get("name") is not None else {}
        wkb = geojson_to_wkb({
            "type": "Point", "coordinates": [rec["lon"], rec["lat"]],
        })
        srid, _ = svc.record_source_record(
            run_id, "independent-er-eval", snapshot, rec["id"],
            "geojson", "1.0", attrs, "open",
            geometry_wkb=wkb, geometry_format="geojson",
            source_crs="EPSG:4326", axis_order="lon_lat")
        expected = rec.get("expected")
        labels[str(srid)] = {
            "id": rec["id"],
            "category": rec.get("category"),
            "expected": entity_ids[expected] if expected else None,
            "expected_key": expected,
        }
    conn.commit()
    return run_id, labels, entity_ids


def evaluate_independent_er(conn, *, path: str | Path = DATASET_PATH,
                            config: dict | None = None) -> dict:
    """Seed the independent world, run the matcher, and score candidates."""
    from meridian.canonical.service import CanonicalService

    data = load_independent_er_dataset(path)
    svc = CanonicalService(conn, actor="independent-er-eval")
    svc.trusted = True
    snapshot = "e" * 64
    run_id, labels, _entity_ids = _seed(conn, svc, data, snapshot)
    cfg = {"entity_class": "place"}
    if config:
        cfg.update(config)
    stats = MatchEngine(conn, actor="independent-er-eval").match_run(
        run_id, cfg)
    rows = conn.execute(
        "SELECT source_record_id, entity_id, score, signals, status"
        " FROM candidate_matches WHERE superseded_at IS NULL"
    ).fetchall()
    by_sr: dict[str, list] = {}
    auto_merge_true = 0
    for srid, eid, score, sig, status in rows:
        payload = sig or {}
        if payload.get("auto_merge_allowed") is True:
            auto_merge_true += 1
        by_sr.setdefault(str(srid), []).append({
            "entity_id": str(eid),
            "score": float(score),
            "decision": payload.get("decision") or status,
            "tier": payload.get("tier"),
        })

    positives = 0
    recalled = 0
    cand_tp = cand_fp = 0
    strong_fp = 0
    homonym_strong_fp = 0
    details = []
    for srid, lab in labels.items():
        cands = by_sr.get(srid, [])
        exp = lab["expected"]
        correct = [c for c in cands if exp and c["entity_id"] == exp]
        wrong = [c for c in cands if c["entity_id"] != exp]
        strong_wrong = [c for c in wrong if c["decision"] == "strong"]
        cand_tp += len(correct)
        cand_fp += len(wrong)
        strong_fp += len(strong_wrong)
        if lab.get("category") == "homonym":
            homonym_strong_fp += len(strong_wrong)
        if exp:
            positives += 1
            if correct:
                recalled += 1
        details.append({
            "id": lab["id"],
            "category": lab["category"],
            "expected": lab["expected_key"],
            "candidates": len(cands),
            "correct": bool(correct) if exp else not strong_wrong,
            "strong_false_positives": len(strong_wrong),
            "tiers": [c["tier"] for c in cands],
        })

    precision = cand_tp / (cand_tp + cand_fp) if (cand_tp + cand_fp) else 1.0
    recall = recalled / positives if positives else 1.0
    return {
        "dataset_id": data["dataset_id"],
        "dataset_kind": "independent",
        "records": len(labels),
        "entities": len(data["entities"]),
        "positives": positives,
        "negatives": len(labels) - positives,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "strong_false_positives": strong_fp,
        "homonym_strong_false_positives": homonym_strong_fp,
        "auto_merge_allowed_true": auto_merge_true,
        "run_stats": stats,
        "details": details,
        "note": (
            "Independent ER seed score. Not a global accuracy claim. "
            "The GEO-0005 Springfield golden world is a separate regression fixture."
        ),
    }
