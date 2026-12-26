"""Deterministic entity-resolution engine (M3/GEO-0005, Workstream D).

Generates candidate matches between staged SourceRecords and canonical
entities using independent signals, spatial blocking, and persisted
append-only candidate_matches rows. It NEVER merges entities — the best
it produces is status='candidate' with a decision label; confirmation
requires the proposal/policy pipeline.

Signals (each 0..1, recorded per-candidate in signals jsonb):
  external_id : exact confirmed external_identifier_mappings hit
  name        : normalized-name similarity (difflib, deterministic)
  feature_class : entity_class equality with the mapping entity_class
  geometry    : PostGIS distance + intersection on canonical geometries
                (only when the source CRS is declared 4326/CRS84 —
                undeclared CRS contributes no geometry signal, honestly)

Blocking (baseline equirectangular grid + exact-key blocks; H3/S2
comparison is benchmarked separately in Workstream E):
  - ext-id exact blocks
  - name prefix blocks (normalized first 4 chars)
  - spatial bbox blocks expanded by grid_deg

Persistence: one row per (source_record_id, entity_id) per run; skipped
when an un-superseded candidate already exists (idempotent re-runs).
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from psycopg.types.json import Jsonb

MATCHER_VERSION = "1.1"

MATCH_TIERS = (
    "exact_identity",
    "strong_match",
    "probable_match",
    "ambiguous_match",
    "distinct",
    "insufficient_evidence",
)

DEFAULT_CONFIG = {
    "entity_class": None,          # restrict candidates to this class
    "name_field": "name",          # source attribute holding the name
    "name_predicate": "name",      # canonical assertion predicate
    "ext_ids": {},                 # {namespace: source_attribute_field}
    "grid_deg": 0.5,               # spatial block size in degrees
    "near_m": 500.0,               # distance at which geometry signal ~1
    "weights": {"external_id": 0.45, "name": 0.25,
                "feature_class": 0.10, "geometry": 0.20},
    "strong": 0.80,                # score >= strong -> 'strong'
    "possible": 0.50,              # score >= possible -> 'possible'
    "exact": 0.90,                 # external_id==1.0 & score >= exact -> 'exact_identity'
    "ambiguity_margin": 0.08,      # runner-up within margin -> 'ambiguous_match'
    "name_block_prefix": 4,
}


def classify_match_tier(
    score: float,
    signals: dict,
    *,
    runner_up_score: float | None = None,
    cfg: dict | None = None,
) -> dict:
    """Classify a scored candidate into one of 6 explicit ER tiers (GEO-0015 / Workstream D).

    Never authorizes automatic merging of uncertain matches: only ``exact_identity``
    and corroborated ``strong_match`` may even be proposed for confirmation via the
    governed proposal/policy pipeline; ``probable_match``, ``ambiguous_match``,
    ``distinct``, and ``insufficient_evidence`` always set ``auto_merge_allowed=False``.
    """
    c = dict(DEFAULT_CONFIG)
    c.update(cfg or {})
    scored_keys = [k for k in ("external_id", "name", "feature_class", "geometry")
                   if signals.get(k) is not None]
    if not scored_keys:
        return {
            "tier": "insufficient_evidence",
            "auto_merge_allowed": False,
            "rationale": "no usable identity, name, class, or CRS-declared geometry signals",
        }

    ext = signals.get("external_id")
    geom = signals.get("geometry")
    strong_th = float(c["strong"])
    possible_th = float(c["possible"])
    exact_th = float(c.get("exact", 0.90))
    margin = float(c.get("ambiguity_margin", 0.08))

    if score < possible_th:
        return {
            "tier": "distinct",
            "auto_merge_allowed": False,
            "rationale": f"score={score:.3f} below possible threshold {possible_th:.2f}",
        }

    corroborated = (ext == 1.0) or ((geom or 0.0) >= 0.5)
    close_runner_up = (
        runner_up_score is not None
        and runner_up_score >= possible_th
        and (score - runner_up_score) <= margin
    )

    if ext == 1.0 and (geom is None or geom >= 0.5) and score >= exact_th and not close_runner_up:
        return {
            "tier": "exact_identity",
            "auto_merge_allowed": False,  # all canonical merges still go via proposal/policy
            "proposal_eligible": True,
            "rationale": f"confirmed external_id match with score={score:.3f}",
        }

    if close_runner_up:
        return {
            "tier": "ambiguous_match",
            "auto_merge_allowed": False,
            "proposal_eligible": False,
            "rationale": (
                f"competing candidate within margin {margin:.2f} "
                f"(score={score:.3f} vs runner_up={runner_up_score:.3f})"
            ),
        }

    if score >= strong_th and corroborated:
        return {
            "tier": "strong_match",
            "auto_merge_allowed": False,
            "proposal_eligible": True,
            "rationale": f"corroborated score={score:.3f} >= strong threshold {strong_th:.2f}",
        }

    if score >= strong_th and not corroborated:
        return {
            "tier": "ambiguous_match",
            "auto_merge_allowed": False,
            "proposal_eligible": False,
            "rationale": (
                f"uncorroborated high score={score:.3f} (no external_id or near geometry; "
                "homonym/Springfield guard)"
            ),
        }

    return {
        "tier": "probable_match",
        "auto_merge_allowed": False,
        "proposal_eligible": False,
        "rationale": f"score={score:.3f} in probable band [{possible_th:.2f}, {strong_th:.2f})",
    }

_KNOWN_4326 = {"EPSG:4326", "OGC:CRS84", "urn:ogc:def:crs:OGC:1.3:CRS84",
               "CRS84", "WGS84", "EPSG:4326 lon/lat"}
_VALID_AXIS = {"lon_lat", "lat_lon", "projected_xy", "unknown"}


def normalize_name(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def _name_sim(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


class MatchEngine:
    def __init__(self, conn, actor: str = "meridian/match"):
        self.conn = conn
        self.actor = actor

    # ---------- candidate generation ----------

    def _source_geom_4326(self, sr: dict):
        """Return (wkb_hex, geom_type_hint) usable for PostGIS distance,
        or None when CRS is undeclared/unsupported."""
        crs = (sr.get("source_crs") or "").strip()
        # Only declared 4326/CRS84 sources get a geometry signal — an
        # undeclared or foreign CRS is honestly unscored, never guessed.
        if not crs or not (crs in _KNOWN_4326
                           or crs.upper().startswith("EPSG:4326")):
            return None
        if sr.get("geometry_wkb") is None:
            return None
        # Axis order must be interpreted EXACTLY as normalize_geometry
        # does, or the same record is scored on mirrored coordinates
        # (review 2, finding 3). Conservative: only explicit lon/lat
        # evidence is scored; everything else is honestly unscored.
        axis = (sr.get("axis_order") or "").strip() or None
        if axis in ("lat_lon", "unknown"):
            return None
        if axis is not None and axis not in _VALID_AXIS:
            return None  # undeclared garbage axis string — do not guess
        crs_l = crs.lower()
        wkb = bytes(sr["geometry_wkb"]).hex()
        if "crs84" in crs_l:
            # CRS84 is lon/lat by definition; declared axis may confirm
            return wkb if axis in (None, "lon_lat") else None
        if "4326" in crs_l or "wgs84" in crs_l:
            # EPSG:4326 official order is lat/lon; normalize_geometry only
            # treats it as lon/lat when axis_order='lon_lat' is declared
            return wkb if axis == "lon_lat" else None
        return None

    def _spatial_candidates(self, wkb_hex: str, cfg: dict) -> dict:
        """entity_id -> {distance_m, intersects} via PostGIS.

        When ``entity_class`` is configured, candidates are restricted
        before distance/intersects. Geography distance against unrelated
        high-vertex polygons (for example PDOK municipalities while
        matching GeoNames places) is otherwise paid for every source
        record and then discarded.
        """
        size = float(cfg["grid_deg"])
        want = cfg.get("entity_class")
        # expand search by one cell in each direction (covers boundary cases)
        if want:
            rows = self.conn.execute(
                """
                WITH src AS (
                  SELECT ST_SetSRID(ST_GeomFromWKB(decode(%s,'hex')),4326) AS g
                ),
                bb AS (
                  SELECT ST_Expand(ST_Envelope(g), %s) AS env FROM src
                )
                SELECT DISTINCT gv.entity_id,
                       ST_Distance(gv.geom::geography,
                                   (SELECT g FROM src)::geography) AS dist_m,
                       ST_Intersects(gv.geom, (SELECT g FROM src)) AS intersects
                FROM geometry_versions gv
                JOIN entities e ON e.entity_id = gv.entity_id
                CROSS JOIN bb
                WHERE gv.superseded_at IS NULL
                  AND gv.geom && bb.env
                  AND e.entity_class = %s
                """,
                (wkb_hex, size, want),
            ).fetchall()
        else:
            rows = self.conn.execute(
                """
                WITH src AS (
                  SELECT ST_SetSRID(ST_GeomFromWKB(decode(%s,'hex')),4326) AS g
                ),
                bb AS (
                  SELECT ST_Expand(ST_Envelope(g), %s) AS env FROM src
                )
                SELECT DISTINCT gv.entity_id,
                       ST_Distance(gv.geom::geography,
                                   (SELECT g FROM src)::geography) AS dist_m,
                       ST_Intersects(gv.geom, (SELECT g FROM src)) AS intersects
                FROM geometry_versions gv
                CROSS JOIN bb
                WHERE gv.superseded_at IS NULL
                  AND gv.geom && bb.env
                """,
                (wkb_hex, size),
            ).fetchall()
        return {str(r[0]): {"distance_m": float(r[1]), "intersects": bool(r[2])}
                for r in rows}

    def _extid_candidates(self, sr: dict, cfg: dict) -> dict:
        """entity_id -> {namespace, external_id} for confirmed mappings."""
        attrs = sr.get("attributes") or {}
        out: dict = {}
        for ns, field in (cfg.get("ext_ids") or {}).items():
            val = attrs.get(field)
            if val in (None, ""):
                continue
            rows = self.conn.execute(
                "SELECT entity_id, namespace, external_id"
                " FROM external_identifier_mappings"
                " WHERE status='confirmed' AND namespace=%s AND external_id=%s",
                (ns, str(val))).fetchall()
            for r in rows:
                out.setdefault(str(r[0]), []).append(
                    {"namespace": r[1], "external_id": r[2]})
        return out

    def _name_candidates(self, sr: dict, cfg: dict) -> list[str]:
        """entity_ids having a name-ish assertion sharing the block prefix."""
        src_name = (sr.get("attributes") or {}).get(cfg["name_field"])
        if not src_name:
            return []
        norm = normalize_name(str(src_name))
        if not norm:
            return []
        prefix = norm[: int(cfg["name_block_prefix"])]
        pred = cfg["name_predicate"]
        # compare on the SAME normalization as scoring — raw lower() LIKE
        # misses names whose punctuation the normalizer strips
        # ("St. Paul's" -> "st paul s"-style prefixes; review 2 recall)
        # default predicate is inlined as a literal so the planner can
        # prove the partial-index condition (migration 0017); prepare=False
        # keeps custom plans, since a bound LIKE pattern cannot use the
        # btree range in a generic plan.
        lit = pred == "name"
        rows = self.conn.execute(
            "SELECT DISTINCT a.subject_id FROM assertions a"  # nosec B608  # noqa: S608 — predicate branch is a literal; LIKE value bound via %s
            " WHERE a.subject_type='entity' AND "
            + ("a.predicate='name'" if lit else "a.predicate=%s") +
            "   AND a.status='current'"
            "   AND left(btrim(regexp_replace(regexp_replace("
            "       lower(btrim(a.value #>> '{}')), '[^\\w\\s]', ' ', 'g'),"
            "       '\\s+', ' ', 'g')), 32) LIKE %s",
            ((prefix[:32] + "%",) if lit else (pred, prefix[:32] + "%")),
            prepare=False,
        ).fetchall()
        return [str(r[0]) for r in rows]

    def _entity_names(self, entity_ids: list[str], pred: str) -> dict:
        if not entity_ids:
            return {}
        rows = self.conn.execute(
            "SELECT subject_id, value #>> '{}' FROM assertions"
            " WHERE subject_type='entity' AND predicate=%s AND status='current'"
            "   AND subject_id = ANY(%s)",
            (pred, entity_ids),
        ).fetchall()
        out: dict[str, list[str]] = {}
        for sid, val in rows:
            if val is not None:
                out.setdefault(str(sid), []).append(str(val))
        return out

    def _entity_classes(self, entity_ids: list[str]) -> dict:
        if not entity_ids:
            return {}
        rows = self.conn.execute(
            "SELECT entity_id, entity_class FROM entities"
            " WHERE entity_id = ANY(%s::uuid[])", (entity_ids,),
        ).fetchall()
        return {str(r[0]): r[1] for r in rows}

    # ---------- scoring ----------

    def _signals(self, sr: dict, eid: str, ctx: dict, cfg: dict) -> dict:
        sig = {}
        # external id: scored only when the source actually carries the
        # configured id fields — absence of an id is not negative evidence
        xid_hits = ctx["extids"].get(eid) or []
        if ctx.get("has_ext_input"):
            sig["external_id"] = 1.0 if xid_hits else 0.0
        else:
            sig["external_id"] = None
        if xid_hits:
            sig["external_id_evidence"] = xid_hits[:3]
        # name
        src_name = (sr.get("attributes") or {}).get(cfg["name_field"])
        best = 0.0
        for ename in ctx["names"].get(eid, []):
            if src_name is not None:
                best = max(best, _name_sim(str(src_name), ename))
        sig["name"] = round(best, 4) if src_name is not None else None
        # feature class: scored only when a target class is configured
        eclass = ctx["classes"].get(eid)
        want = cfg.get("entity_class")
        sig["feature_class"] = (None if not want else
                                (1.0 if eclass == want else 0.0))
        # geometry: scored only when BOTH sides have geometry. A source
        # geometry that exists but finds no nearby entity geometry is
        # negative evidence (0.0), not missing data — this is what stops
        # same-name/different-place false merges.
        geo = ctx["geo"].get(eid)
        if geo is None:
            if ctx.get("has_geo_input") and eid in ctx["entities_with_geom"]:
                sig["geometry"] = 0.0
                sig["geometry_note"] = "entity geometry exists but outside block"
            else:
                sig["geometry"] = None  # not scored — honest absence
        else:
            d = geo["distance_m"]
            dist_score = max(0.0, 1.0 - d / float(cfg["near_m"]))
            inter = 1.0 if geo["intersects"] else 0.0
            sig["geometry"] = round(max(dist_score, inter * 0.9), 4)
            sig["geometry_distance_m"] = round(d, 2)
            sig["geometry_intersects"] = geo["intersects"]
        return sig

    def _score(self, sig: dict, cfg: dict) -> float:
        w = cfg["weights"]
        total = 0.0
        wsum = 0.0
        for k, wt in w.items():
            v = sig.get(k)
            if v is None:
                continue  # unscored signal doesn't penalize
            total += float(v) * wt
            wsum += wt
        return round(total / wsum, 6) if wsum else 0.0

    # ---------- main entry ----------

    def match_run(self, run_id: str, config: dict | None = None) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        rows = self.conn.execute(
            "SELECT source_record_id, dataset_id, source_native_id, attributes,"
            " geometry_wkb, geometry_format, source_crs, axis_order, licence_domain"
            " FROM source_records WHERE run_id=%s ORDER BY source_record_id",
            (run_id,)).fetchall()
        stats = {"records": len(rows), "candidates_written": 0,
                 "skipped_existing": 0, "possible": 0, "strong": 0,
                 "no_match": 0}
        for r in rows:
            sr = {
                "source_record_id": str(r[0]), "dataset_id": r[1],
                "source_native_id": r[2], "attributes": r[3] or {},
                "geometry_wkb": r[4], "geometry_format": r[5],
                "source_crs": r[6], "axis_order": r[7],
                "licence_domain": r[8],
            }
            cand: dict[str, dict] = {}
            ext = self._extid_candidates(sr, cfg)
            for eid, hits in ext.items():
                cand.setdefault(eid, {})["extids"] = hits
            name_eids = self._name_candidates(sr, cfg)
            for eid in name_eids:
                cand.setdefault(eid, {})
            wkb_hex = self._source_geom_4326(sr)
            geo_map = {}
            entities_with_geom = set()
            if eids_check := list(cand):
                rows = self.conn.execute(
                    "SELECT DISTINCT entity_id FROM geometry_versions"
                    " WHERE superseded_at IS NULL"
                    "   AND entity_id = ANY(%s::uuid[])",
                    (eids_check,)).fetchall()
                entities_with_geom = {str(r[0]) for r in rows}
            if wkb_hex:
                geo_map = self._spatial_candidates(wkb_hex, cfg)
                for eid in geo_map:
                    cand.setdefault(eid, {})
            if cfg.get("entity_class"):
                # restrict to matching class where known
                classes = self._entity_classes(list(cand))
                cand = {e: c for e, c in cand.items()
                        if classes.get(e) in (None, cfg["entity_class"])}
            if not cand:
                stats["no_match"] += 1
                continue
            # fetch shared context once per record
            eids = list(cand)
            attrs = sr.get("attributes") or {}
            ext_ids = cfg.get("ext_ids")
            if not isinstance(ext_ids, dict):
                ext_ids = {}
            has_ext = any(attrs.get(f) not in (None, "")
                          for f in ext_ids.values())
            ctx = {
                "extids": ext,
                "has_ext_input": has_ext,
                "names": self._entity_names(eids, cfg["name_predicate"]),
                "classes": self._entity_classes(eids),
                "geo": geo_map,
                "has_geo_input": wkb_hex is not None,
                "entities_with_geom": entities_with_geom,
            }
            scored_cands: list[tuple[str, dict, float]] = []
            for eid in eids:
                sig = self._signals(sr, eid, ctx, cfg)
                score = self._score(sig, cfg)
                if score >= float(cfg["possible"]):
                    scored_cands.append((eid, sig, score))
            scored_cands.sort(key=lambda item: item[2], reverse=True)
            for idx, (eid, sig, score) in enumerate(scored_cands):
                runner_up = scored_cands[1][2] if idx == 0 and len(scored_cands) > 1 else (
                    scored_cands[0][2] if idx > 0 else None
                )
                tier_info = classify_match_tier(
                    score, sig, runner_up_score=runner_up, cfg=cfg
                )
                # 'strong' requires corroboration beyond name+class:
                # an exact external-id hit or nearby geometry. Otherwise
                # every same-name entity in the class would score ~1.0
                # on renormalized weights alone (Springfield trap,
                # review 2 finding 1).
                corroborated = (sig.get("external_id") == 1.0
                                or (sig.get("geometry") or 0.0) >= 0.5)
                decision = ("strong" if score >= float(cfg["strong"])
                            and corroborated
                            and tier_info["tier"] in ("exact_identity", "strong_match")
                            else "possible")
                exists = self.conn.execute(
                    "SELECT 1 FROM candidate_matches"
                    " WHERE source_record_id=%s AND entity_id=%s"
                    "   AND superseded_at IS NULL LIMIT 1",
                    (sr["source_record_id"], eid)).fetchone()
                if exists:
                    stats["skipped_existing"] += 1
                    continue
                cur = self.conn.execute(
                    "INSERT INTO candidate_matches (match_id, source_record_id,"
                    " entity_id, score, signals, status, created_by,"
                    " algorithm_version, threshold, decision, rationale)"
                    " VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s,"
                    " %s, %s, %s, %s)"
                    " ON CONFLICT (source_record_id, entity_id)"
                    "   WHERE superseded_at IS NULL DO NOTHING",
                    (sr["source_record_id"], eid, score,
                     Jsonb({"matcher": MATCHER_VERSION,
                            "decision": decision,
                            "tier": tier_info["tier"],
                            "auto_merge_allowed": tier_info["auto_merge_allowed"],
                            "config": cfg,
                            "signals": sig}),
                     decision, self.actor, MATCHER_VERSION,
                     float(cfg["strong"]), decision,
                     f"tier={tier_info['tier']} score={score:.3f} "
                     f"thresholds strong>={cfg['strong']} "
                     f"possible>={cfg['possible']} ({tier_info['rationale']})"))
                if cur.rowcount == 0:
                    # lost a concurrent-insert race — pair already current
                    stats["skipped_existing"] += 1
                    continue
                stats["candidates_written"] += 1
                stats["strong" if decision == "strong" else "possible"] += 1
        return stats
