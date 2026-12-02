"""Golden evaluation for the entity-resolution engine (GEO-0005 D).

Builds a deterministic synthetic world with known entity/source
correspondence, runs MatchEngine, and reports precision / recall /
false-merge / false-non-match metrics. Labels are ground truth — the
matcher never sees them.

Metrics:
  precision      = correct candidates / all candidates written
  recall         = positive records with >=1 correct candidate / positives
  false_merges   = candidates linking a record to a WRONG entity that
                   scored 'strong_candidate' (worst case)
  candidate_reduction = 1 - candidates_written / (records x entities)
"""
from __future__ import annotations

import json

from .engine import MatchEngine

# Deterministic golden world: (name, lon, lat) — spread so grid blocking
# separates them; two same-name pairs test false-positive resistance.
ENTITIES = [
    ("Springfield", -89.65, 39.78),
    ("Shelbyville", -89.10, 39.40),
    ("Capital City", 10.0, 50.0),
    ("Metropolis", -74.0, 40.7),
    ("Gotham", -74.1, 40.8),          # ~12km from Metropolis — near-dup trap
    ("Coastaltown", -122.4, 37.8),
    ("Portside", 4.9, 52.37),
    ("Berlin", 13.4, 52.52),
    ("Paris", 2.35, 48.85),
    ("Tokyo", 139.69, 35.68),
    ("Springfield", -93.29, 37.21),   # same name, different place
    ("Nowhereville", 0.0, 0.0),
]

# (source_native_id, name_or_None, lon, lat_or_None, expected_entity_index_or_None,
#  note) — expected index into ENTITIES; None = should produce no candidate.
RECORDS = [
    ("dup-springfield-il", "Springfield", -89.66, 39.79, 0, "near-dup"),
    ("dup-capital", "Capital City", 10.01, 50.01, 2, "near-dup"),
    ("dup-tokyo", "Tokyo", 139.70, 35.69, 9, "near-dup"),
    ("name-variant", "spring field", -89.64, 39.77, 0, "name variant"),
    ("typo-name", "Tokyoo", 139.69, 35.68, 9, "1-char typo"),
    ("same-name-wrong-place", "Springfield", -93.30, 37.22, 10,
     "same name different entity — must not match entity 0"),
    ("gotham-not-metropolis", "Gotham", -74.1, 40.8, 4,
     "12km from Metropolis — geometry must discriminate"),
    ("novel-place", "Brand New Town", 20.0, 20.0, None, "no match expected"),
    ("novel-ocean", "Mid Ocean", 0.0, -30.0, None, "no match expected"),
    ("noname-coords", None, 13.41, 52.53, 7, "geometry-only match Berlin"),
]


def build_golden(conn, svc, run_id: str, snapshot: str = "f" * 64):
    """Insert golden entities + source records. Returns
    {record_id: {"expected": eid|None, "native": str}}."""
    import uuid
    from meridian.canonical import ids
    from meridian.canonical.geometry import GeometryInput, geojson_to_wkb

    entity_ids = []
    for name, lon, lat in ENTITIES:
        eid = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id,"
            " licence_domains) VALUES (%s,'city',%s,'{open}')",
            (eid, ids.public_id(eid)))
        svc.record_assertion("entity", eid, "name", value=name,
                             licence_domains=["open"])
        svc.add_geometry_version(
            eid, GeometryInput(
                payload={"type": "Point", "coordinates": [lon, lat]},
                payload_format="geojson", source_crs="EPSG:4326",
                axis_order="lon_lat"), licence_domains=["open"])
        entity_ids.append(eid)

    labels = {}
    for native, name, lon, lat, exp_idx, note in RECORDS:
        attrs = {}
        if name is not None:
            attrs["name"] = name
        wkb = geojson_to_wkb({"type": "Point", "coordinates": [lon, lat]}) \
            if lat is not None else None
        srid, _ = svc.record_source_record(
            run_id, "ds1", snapshot, native, "geojson", "1.0", attrs, "open",
            geometry_wkb=wkb, geometry_format="geojson" if wkb else None,
            source_crs="EPSG:4326" if wkb else None,
            axis_order="lon_lat" if wkb else None)
        labels[str(srid)] = {
            "native": native, "note": note,
            "expected": entity_ids[exp_idx] if exp_idx is not None else None,
        }
    conn.commit()
    return labels, entity_ids


def evaluate(conn, run_id: str, labels: dict, config: dict | None = None
             ) -> dict:
    stats = MatchEngine(conn).match_run(run_id, config)
    rows = conn.execute(
        "SELECT source_record_id, entity_id, score, signals"
        " FROM candidate_matches WHERE superseded_at IS NULL"
    ).fetchall()
    by_sr: dict[str, list] = {}
    for srid, eid, score, sig in rows:
        by_sr.setdefault(str(srid), []).append(
            {"entity_id": str(eid), "score": float(score),
             "decision": (sig or {}).get("decision")})

    cand_tp = cand_fp = fn = 0
    strong_fp = 0
    detail = []
    for srid, lab in labels.items():
        cands = by_sr.get(srid, [])
        exp = lab["expected"]
        correct = [c for c in cands if c["entity_id"] == exp]
        wrong = [c for c in cands if c["entity_id"] != exp]
        cand_tp += len(correct)
        cand_fp += len(wrong)
        if exp is not None and not correct:
            fn += 1
        strong_fp += sum(1 for c in wrong
                         if c["decision"] == "strong_candidate")
        detail.append({"native": lab["native"], "note": lab["note"],
                       "expected": (exp or "")[:8],
                       "candidates": len(cands),
                       "correct": bool(correct),
                       "wrong_strong": sum(
                           1 for c in wrong
                           if c["decision"] == "strong_candidate")})

    positives = sum(1 for l in labels.values() if l["expected"])
    n_entities = conn.execute(
        "SELECT count(*) FROM entities").fetchone()[0]
    total_cands = len(rows)
    precision = cand_tp / (cand_tp + cand_fp) if (cand_tp + cand_fp) else 1.0
    records_with_correct = sum(
        1 for srid, lab in labels.items()
        if lab["expected"] and any(
            c["entity_id"] == lab["expected"] for c in by_sr.get(srid, [])))
    recall = records_with_correct / positives if positives else 1.0
    return {
        "matcher_version": "1.0",
        "records": len(labels), "entities": n_entities,
        "positives": positives, "negatives": len(labels) - positives,
        "candidates_written": total_cands,
        "candidate_true_positives": cand_tp,
        "candidate_false_positives": cand_fp,
        "false_negative_records": fn,
        "strong_false_positives": strong_fp,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "candidate_reduction": round(
            1 - total_cands / max(1, len(labels) * n_entities), 4),
        "run_stats": stats,
        "per_record": detail,
    }
