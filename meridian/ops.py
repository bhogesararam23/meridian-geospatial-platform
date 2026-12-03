"""Operational summary for the whole platform (M3/GEO-0005).

`summarize(conn)` returns a JSON-serializable snapshot answering "is the
pipeline healthy and what is it doing" without raw SQL: workflow queue
depth, dead stages, canonical counts, quality outcomes, release state and
recent failures with their recorded errors.
"""
from __future__ import annotations

from .observability import health_check, metrics_snapshot


def _count(conn, sql: str, args: tuple = ()) -> int:
    return conn.execute(sql, args).fetchone()[0]


def _group(conn, sql: str, args: tuple = ()) -> dict:
    return {str(r[0]): r[1] for r in conn.execute(sql, args)}


def summarize(conn, *, recent_failures: int = 10) -> dict:
    out: dict = {"health": health_check(conn)}

    out["workflows"] = {
        "by_status": _group(
            conn, "SELECT status, count(*) FROM workflows GROUP BY status"),
        "stages_by_status": _group(
            conn, "SELECT status, count(*) FROM workflow_stages"
                 " GROUP BY status"),
        "queue_depth": _count(
            conn, "SELECT count(*) FROM workflow_stages"
                 " WHERE status='pending'"),
    }

    out["failures"] = conn.execute(
        "SELECT s.stage_id, s.workflow_id, w.kind, s.stage, s.attempt,"
        " s.error->>'error' AS err, s.error->>'category' AS category,"
        " s.started_at"
        " FROM workflow_stages s JOIN workflows w USING (workflow_id)"
        " WHERE s.status IN ('dead','failed')"
        " ORDER BY s.started_at DESC NULLS LAST LIMIT %s",
        (recent_failures,)).fetchall()
    out["failures"] = [
        {"stage_id": str(r[0]), "workflow_id": str(r[1]), "kind": r[2],
         "stage": r[3], "attempt": r[4], "error": r[5],
         "category": r[6],
         "started_at": r[7].isoformat() if r[7] else None}
        for r in out["failures"]]

    out["canonical"] = {
        "datasets": _count(conn, "SELECT count(*) FROM datasets"),
        "source_records": _count(conn, "SELECT count(*) FROM source_records"),
        "entities": _count(conn, "SELECT count(*) FROM entities"),
        "geometry_versions": _count(
            conn, "SELECT count(*) FROM geometry_versions"),
        "assertions": _count(conn, "SELECT count(*) FROM assertions"),
        "proposals_by_status": _group(
            conn, "SELECT status, count(*) FROM proposals GROUP BY status"),
        "candidate_matches_by_status": _group(
            conn, "SELECT status, count(*) FROM candidate_matches"
                 " GROUP BY status"),
        "quality_by_result": _group(
            conn, "SELECT result, count(*) FROM quality_assessments"
                 " GROUP BY result"),
    }

    out["releases"] = {
        "total": _count(conn, "SELECT count(*) FROM releases"),
        "active": _group(
            conn, "SELECT release_key, version::text FROM releases"
                 " WHERE status='active'"),
    }

    out["tilesets"] = {
        "total": _count(conn, "SELECT count(*) FROM tile_tilesets"),
        "by_status": _group(
            conn, "SELECT status, count(*) FROM tile_tilesets"
                 " GROUP BY status"),
        "active": [
            {"tileset_key": r[0], "release_key": r[1], "matrix": r[2],
             "zooms": f"{r[3]}-{r[4]}", "tiles": r[5],
             "sha256": (r[6] or "")[:16]}
            for r in conn.execute(
                "SELECT t.tileset_key, r.release_key, t.matrix_id,"
                " t.min_zoom, t.max_zoom, t.tile_count, t.pmtiles_sha256"
                " FROM tile_tilesets t JOIN releases r"
                " USING (release_id) WHERE t.status='active'"
                " ORDER BY t.matrix_id")],
    }

    out["metrics"] = metrics_snapshot()
    return out


def explain_workflow(conn, workflow_id: str) -> dict | None:
    """Human-readable failure diagnosis for one workflow."""
    row = conn.execute(
        "SELECT kind, status, error FROM workflows WHERE workflow_id=%s",
        (workflow_id,)).fetchone()
    if not row:
        return None
    stages = conn.execute(
        "SELECT stage, status, attempt, error->>'error', error->>'category'"
        " FROM workflow_stages WHERE workflow_id=%s ORDER BY seq",
        (workflow_id,)).fetchall()
    return {
        "workflow_id": workflow_id, "kind": row[0], "status": row[1],
        "workflow_error": (row[2] or {}).get("error")
        if isinstance(row[2], dict) else row[2],
        "stages": [
            {"stage": s[0], "status": s[1], "attempt": s[2],
             "error": s[3], "category": s[4]} for s in stages],
        "diagnosis": _diagnose(row[1], stages),
    }


def _diagnose(status: str, stages) -> str:
    dead = [s for s in stages if s[1] in ("dead", "failed")]
    if status == "completed":
        return "all stages completed"
    if not dead:
        return f"workflow {status}; no dead stages"
    s = dead[0]
    cat = s[4] or "unknown"
    if cat == "permanent":
        return (f"stage {s[0]!r} hit a permanent error after {s[2]} "
                f"attempt(s): {s[3]}. Fix the input/config and retry the "
                f"stage — earlier completed stages are preserved.")
    return (f"stage {s[0]!r} exhausted retries ({s[2]} attempts, last: "
            f"{s[3]}). Inspect the error; retry the stage if transient.")
