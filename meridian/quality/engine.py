"""Deterministic geographic quality engine (M3/GEO-0005, Workstream F).

Runs versioned, deterministic rules over staged SourceRecords (and, where
relevant, canonical entities) and persists results to
quality_assessments. Validation is separated from heuristics: every
assessment records rule id, rule version, measured values, outcome
(pass|warning|reject|quarantine), method and assessor.

No positional-accuracy claims are made from coordinate precision; no
source data is silently repaired — failures are recorded, not fixed.
"""
from __future__ import annotations

import json
import uuid

from psycopg.types.json import Jsonb

RULES_VERSION = "1.1"  # 1.1 adds spatial_outlier
ASSESSMENT_BATCH = 500

OUTCOMES = ("pass", "warning", "reject", "quarantine")

_LICENCE_DOMAINS = {"open", "sharealike", "osm", "restricted",
                    "original", "unclassified"}
_KNOWN_CRS = {"EPSG:4326", "OGC:CRS84", "urn:ogc:def:crs:OGC:1.3:CRS84",
              "CRS84", "WGS84"}

# feature_class -> acceptable geometry types (deterministic compat check)
_CLASS_GEOM = {
    "city": {"Point", "MultiPoint"},
    "town": {"Point", "MultiPoint"},
    "village": {"Point", "MultiPoint"},
    "country": {"Polygon", "MultiPolygon"},
    "first_order_admin": {"Polygon", "MultiPolygon"},
    "boundary": {"Polygon", "MultiPolygon", "LineString", "MultiLineString"},
    "waterbody": {"Polygon", "MultiPolygon"},
    "waterway": {"LineString", "MultiLineString"},
    "road": {"LineString", "MultiLineString"},
    "building": {"Polygon", "MultiPolygon"},
    "landuse": {"Polygon", "MultiPolygon"},
    "natural_feature": {"Point", "Polygon", "MultiPolygon", "LineString"},
    "poi": {"Point", "MultiPoint"},
    "neighbourhood": {"Polygon", "MultiPolygon", "Point"},
    "place": {"Point", "Polygon", "MultiPolygon"},
}

# default profiles: required non-null attribute keys per entity class
DEFAULT_PROFILES = {
    "default": {"required_attrs": ["name"], "geom_required": False},
    "city": {"required_attrs": ["name"], "geom_required": True},
    "road": {"required_attrs": [], "geom_required": True},
    "waterbody": {"required_attrs": [], "geom_required": True},
    # Official building registers (BGT pand) carry identifiers, not names.
    "building": {"required_attrs": [], "geom_required": True},
}


def resolve_profile(profile_name: str = "default",
                    entity_class: str | None = None) -> dict:
    """Select required-attribute and geometry rules for a quality run.

    An explicit non-default ``profile_name`` wins. When the caller leaves
    the default profile, a dedicated entity-class profile is applied so
    unnamed classes such as buildings are not warned for a missing name.
    """
    named = DEFAULT_PROFILES.get(profile_name or "default",
                                 DEFAULT_PROFILES["default"])
    profile = dict(named)
    if entity_class:
        class_profile = DEFAULT_PROFILES.get(entity_class)
        if class_profile and (not profile_name or profile_name == "default"):
            profile = {**profile, **class_profile}
        profile["entity_class"] = entity_class
    return profile


# spatial_outlier: below this many located records a run has no reliable
# "main body", and the margin never shrinks under this many degrees.
OUTLIER_MIN_RECORDS = 100
OUTLIER_MIN_MARGIN_DEG = 5.0


def spatial_outliers(points: list[tuple[str, float, float]]) -> list[str]:
    """Ids of points far outside the main body of one extraction run.

    ``points`` is ``(id, lon, lat)``. The main body is the 1st to 99th
    percentile on each axis; a point is an outlier when it lies more than
    one full body-width (at least OUTLIER_MIN_MARGIN_DEG) beyond it.
    Longitudes are measured from the median, so a country that straddles
    the antimeridian stays in one piece."""
    if len(points) < OUTLIER_MIN_RECORDS:
        return []
    mid = sorted(p[1] for p in points)[len(points) // 2]
    axes = [[(p[1] - mid + 180.0) % 360.0 - 180.0 for p in points],
            [p[2] for p in points]]
    out: set[int] = set()
    for values in axes:
        ordered = sorted(values)
        low = ordered[len(ordered) // 100]
        high = ordered[-1 - len(ordered) // 100]
        margin = max(high - low, OUTLIER_MIN_MARGIN_DEG)
        out.update(i for i, v in enumerate(values)
                   if v < low - margin or v > high + margin)
    return [points[i][0] for i in sorted(out)]


def _geom_stats(wkb: bytes):
    """Return (geom_type, is_valid, bbox) or (None, False, None)."""
    try:
        from shapely import wkb as shapely_wkb
        g = shapely_wkb.loads(bytes(wkb))
        minx, miny, maxx, maxy = g.bounds
        return g.geom_type, bool(g.is_valid), (minx, miny, maxx, maxy)
    except Exception:
        return None, False, None


class QualityEngine:
    def __init__(self, conn, actor: str = "meridian/quality"):
        self.conn = conn
        self.actor = actor

    # ---------- individual rules (pure functions of one record) ----------

    def _r_schema(self, rec, profile):
        """Required attributes present and non-empty."""
        missing = [a for a in profile.get("required_attrs", [])
                   if rec["attributes"].get(a) in (None, "")]
        if missing:
            return "warning", {"missing": missing}
        return "pass", {"checked": profile.get("required_attrs", [])}

    def _r_geometry_valid(self, rec, profile):
        wkb = rec.get("geometry_wkb")
        if wkb is None:
            if profile.get("geom_required"):
                return "reject", {"reason": "geometry required but absent"}
            return "pass", {"note": "no geometry"}
        gtype, valid, bbox = _geom_stats(wkb)
        if gtype is None:
            return "quarantine", {"reason": "geometry unparseable"}
        if not valid:
            return "reject", {"reason": "invalid geometry (self-intersection etc.)",
                              "geom_type": gtype}
        return "pass", {"geom_type": gtype, "bbox": bbox}

    def _r_crs(self, rec, profile):
        crs = rec.get("source_crs")
        if rec.get("geometry_wkb") is None:
            return "pass", {"note": "no geometry"}
        if not crs:
            return "quarantine", {"reason": "geometry present but CRS undeclared"}
        if crs in _KNOWN_CRS or crs.upper().startswith("EPSG:4326"):
            # axis evidence must accompany the CRS — an 'unknown' axis
            # order is quarantined by the geometry boundary and must not
            # be reported as a clean pass here either (review 2)
            if rec.get("axis_order") == "unknown":
                return "quarantine", {"crs": crs,
                                      "reason": "axis_order unknown"}
            return "pass", {"crs": crs}
        # declared but non-4326: cannot verify axis order without proj —
        # honest warning, not silent acceptance
        return "warning", {"crs": crs,
                           "reason": "non-4326 CRS declared; transform unverified"}

    def _r_coord_range(self, rec, profile):
        wkb = rec.get("geometry_wkb")
        if wkb is None or not (rec.get("source_crs") or ""):
            return "pass", {"note": "skipped"}
        crs = rec["source_crs"]
        if not (crs in _KNOWN_CRS or crs.upper().startswith("EPSG:4326")):
            return "pass", {"note": "non-4326 — range check n/a"}
        _, _, bbox = _geom_stats(wkb)
        if bbox is None:
            return "pass", {"note": "no bbox"}
        minx, miny, maxx, maxy = bbox
        # geometry boundary normalizes to lon/lat; flag out-of-range source coords
        bad = []
        if minx < -180.5 or maxx > 180.5:
            bad.append("longitude outside [-180,180]")
        if miny < -90.5 or maxy > 90.5:
            bad.append("latitude outside [-90,90]")
        if bad:
            return "reject", {"violations": bad, "bbox": bbox}
        return "pass", {"bbox": bbox}

    def _r_licence(self, rec, profile):
        dom = rec.get("licence_domain")
        if dom in (None, "unclassified"):
            return "quarantine", {"reason": "licence_domain unclassified"}
        if dom not in _LICENCE_DOMAINS:
            return "warning", {"reason": f"unknown licence_domain {dom!r}"}
        return "pass", {"licence_domain": dom}

    def _r_class_geom(self, rec, profile):
        eclass = rec.get("entity_class") or profile.get("entity_class")
        allowed = _CLASS_GEOM.get(eclass or "", None)
        wkb = rec.get("geometry_wkb")
        if allowed is None or wkb is None:
            return "pass", {"note": "no class/geom constraint"}
        gtype, valid, _ = _geom_stats(wkb)
        if gtype is None:
            return "pass", {"note": "geom unparseable (covered elsewhere)"}
        # shapely 'Polygon' vs allowed set; MultiPolygon etc.
        if gtype in allowed or (gtype == "GeometryCollection" and valid):
            return "pass", {"geom_type": gtype, "entity_class": eclass}
        return "warning", {"geom_type": gtype, "entity_class": eclass,
                           "allowed": sorted(allowed)}

    # ---------- dataset-level rules ----------

    def _r_duplicates(self, records):
        """Exact attribute+geometry duplicates within the run."""
        seen = {}
        dups = []
        for rec in records:
            key = (json.dumps(rec["attributes"], sort_keys=True),
                   (rec.get("geometry_wkb") or b"").hex()
                   if rec.get("geometry_wkb") else "")
            if key in seen:
                dups.append((seen[key], rec["source_native_id"]))
            else:
                seen[key] = rec["source_native_id"]
        if dups:
            return "warning", {"duplicate_pairs": len(dups),
                               "examples": dups[:5]}
        return "pass", {"records_checked": len(records)}

    def _r_spatial_outliers(self, records):
        """Records located far from the rest of the run.

        A warning only: the source may be right (remote territory) or
        wrong (sign error, wrong country code). The coordinate is kept
        as published either way."""
        points = []
        for rec in records:
            crs = rec.get("source_crs") or ""
            if rec.get("geometry_wkb") is None or not (
                    crs in _KNOWN_CRS or crs.upper().startswith("EPSG:4326")):
                continue
            _, _, bbox = _geom_stats(rec["geometry_wkb"])
            if bbox is not None:
                points.append((rec["source_native_id"],
                               (bbox[0] + bbox[2]) / 2,
                               (bbox[1] + bbox[3]) / 2))
        found = spatial_outliers(points)
        if found:
            return "warning", {"outliers": len(found),
                               "records_checked": len(points),
                               "examples": found[:20]}
        return "pass", {"records_checked": len(points)}

    def _r_conflicts(self, entity_class):
        """Canonical entities of this class with >1 current value for the
        same predicate — conflicting source assertions."""
        rows = self.conn.execute(
            "SELECT a.subject_id, a.predicate, count(DISTINCT a.value)"
            " FROM assertions a JOIN entities e"
            "   ON e.entity_id::text = a.subject_id"
            " WHERE a.subject_type='entity' AND a.status='current'"
            "   AND e.entity_class=%s"
            " GROUP BY a.subject_id, a.predicate"
            " HAVING count(DISTINCT a.value) > 1 LIMIT 50",
            (entity_class,)).fetchall()
        if rows:
            return "warning", {"conflicting_assertions": len(rows),
                               "examples": [list(map(str, r)) for r in rows[:5]]}
        return "pass", {"note": "no conflicts detected"}

    # ---------- driver ----------

    _RULES = [
        ("schema_completeness", "_r_schema", "per_record"),
        ("geometry_validity", "_r_geometry_valid", "per_record"),
        ("crs_consistency", "_r_crs", "per_record"),
        ("coordinate_range", "_r_coord_range", "per_record"),
        ("licence_domain", "_r_licence", "per_record"),
        ("class_geometry_compat", "_r_class_geom", "per_record"),
        ("duplicate_detection", "_r_duplicates", "per_run"),
        ("spatial_outlier", "_r_spatial_outliers", "per_run"),
        ("conflicting_assertions", "_r_conflicts", "per_class"),
    ]

    def assess_run(self, run_id: str, profile_name: str = "default",
                   entity_class: str | None = None) -> dict:
        profile = resolve_profile(profile_name, entity_class)
        rows = self.conn.execute(
            "SELECT source_record_id, dataset_id, source_native_id, attributes,"
            " geometry_wkb, geometry_format, source_crs, axis_order, licence_domain"
            " FROM source_records WHERE run_id=%s ORDER BY source_record_id",
            (run_id,)).fetchall()
        records = [{
            "source_record_id": str(r[0]), "dataset_id": r[1],
            "source_native_id": r[2], "attributes": r[3] or {},
            "geometry_wkb": r[4], "geometry_format": r[5],
            "source_crs": r[6], "axis_order": r[7], "licence_domain": r[8],
        } for r in rows]

        summary = {"run_id": run_id, "profile": profile_name,
                   "records": len(records), "outcomes": {o: 0 for o in OUTCOMES},
                   "per_rule": {}}
        per_rule_stats = {rid: {o: 0 for o in OUTCOMES}
                          for rid, _, _ in self._RULES}

        _RESULT = {"pass": "pass", "warning": "warning",
                   "reject": "fail", "quarantine": "quarantined"}
        _SEV = {"pass": "info", "warning": "low",
                "reject": "high", "quarantine": "critical"}
        pending: list[tuple] = []

        def _flush() -> None:
            if not pending:
                return
            with self.conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO quality_assessments (assessment_id, subject_type,"
                    " subject_id, dimension, score, rubric_version, assessor, method,"
                    " evidence, feature_class, rule_id, result, severity, details)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
                    " %s, %s, %s, %s)"
                    " ON CONFLICT (assessment_id) DO NOTHING",
                    pending)
            pending.clear()

        def _record(subject_type, subject_id, dimension, outcome, evidence,
                    feature_class=None):
            # deterministic id → stage retries/reclaims dedup instead of
            # duplicating the whole assessment set (review 1, finding 3)
            aid = uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"meridian-qa|{subject_type}|{subject_id}|{dimension}|"
                f"{RULES_VERSION}|{self.actor}")
            pending.append((
                str(aid), subject_type, subject_id, dimension,
                1.0 if outcome == "pass" else (0.5 if outcome == "warning"
                                              else 0.0),
                RULES_VERSION, self.actor, "deterministic",
                Jsonb({"outcome": outcome, "rule_version": RULES_VERSION,
                       "evidence": evidence}),
                feature_class, dimension, _RESULT[outcome],
                _SEV[outcome], Jsonb(evidence)))
            if len(pending) >= ASSESSMENT_BATCH:
                _flush()
            summary["outcomes"][outcome] += 1
            per_rule_stats[dimension][outcome] += 1

        for rec in records:
            sid = rec["source_record_id"]
            for rid, meth, scope in self._RULES:
                if scope != "per_record":
                    continue
                outcome, evidence = getattr(self, meth)(rec, profile)
                _record("source_record", sid, rid, outcome, evidence,
                        feature_class=profile.get("entity_class"))

        # per-run / per-class rules
        for rid, meth, scope in self._RULES:
            if scope == "per_run":
                outcome, evidence = getattr(self, meth)(records)
                _record("extraction_run", run_id, rid, outcome, evidence)
            if scope == "per_class" and rid == "conflicting_assertions" \
                    and profile.get("entity_class"):
                outcome, evidence = self._r_conflicts(profile["entity_class"])
                _record("entity_class", profile["entity_class"], rid,
                        outcome, evidence, feature_class=profile["entity_class"])

        _flush()
        summary["per_rule"] = per_rule_stats
        return summary
