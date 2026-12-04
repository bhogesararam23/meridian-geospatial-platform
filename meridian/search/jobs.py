"""Search-index workflow stages (GEO-0007 / M5, Workstream K).

Pipeline `search_index`:
    search_plan      resolve release_key|release_id, create (or reuse)
                     a 'building' generation pinned to the manifest.
    search_build     populate docs/names/prefixes (idempotent, chunked).
    search_validate  run mandatory gates -> 'validating' or 'failed'.
    search_activate  atomic activate + retire previous generation.

Rollback is not a separate destructive op: activating any prior
'validating'/'retired' generation atomically swaps the active pointer.
"""
from __future__ import annotations

import json

from ..workflow.errors import PermanentError, RetryableError


def _release_id(ctx) -> str:
    inp = ctx.input or {}
    key = inp.get("release_key") or inp.get("release_id")
    if not key:
        raise PermanentError("search_index requires release_key or "
                             "release_id")
    if _is_uuid(key):
        return str(key)
    row = ctx.conn.execute(
        "SELECT release_id FROM releases WHERE release_key=%s",
        (key,)).fetchone()
    if not row:
        raise PermanentError(f"release {key} not found")
    return str(row[0])


def _is_uuid(s: str) -> bool:
    import uuid as _u
    try:
        _u.UUID(str(s))
        return True
    except Exception:
        return False


def _gen_id(ctx) -> str:
    """Generation id from plan output or input override."""
    plan = (ctx.prior_outputs or {}).get("search_plan") or {}
    gid = plan.get("generation_id") or (ctx.input or {}).get(
        "generation_id")
    if not gid:
        raise PermanentError("no search generation pinned")
    return gid


def search_plan(ctx) -> dict:
    from ..search.index import start_generation, SearchIndexError
    release_id = _release_id(ctx)
    # idempotent: reuse an existing 'building' generation for this
    # release+versions rather than duplicating work
    inp = ctx.input or {}
    scope = inp.get("scope") or "global"
    countries = inp.get("countries")
    want = (sorted({c.upper() for c in countries}) if countries else None)
    row = ctx.conn.execute(
        "SELECT generation_id FROM search_index_generations"
        " WHERE release_id=%s AND status='building' AND scope=%s"
        "   AND scope_countries IS NOT DISTINCT FROM %s::text[]"
        " ORDER BY created_at DESC LIMIT 1",
        (release_id, scope, want)).fetchone()
    if row:
        gid = str(row[0])
    else:
        try:
            gid = start_generation(ctx.conn, release_id,
                                   actor=f"search/{ctx.workflow_id}",
                                   scope=scope, countries=want)
        except SearchIndexError as exc:
            raise PermanentError(str(exc)) from exc
    ctx.engine.conn.commit()
    return {"release_id": release_id, "generation_id": gid,
            "scope": scope, "countries": want}


def search_build(ctx) -> dict:
    from ..search.index import build_generation, SearchIndexError
    gid = _gen_id(ctx)
    try:
        return build_generation(ctx.conn, gid,
                                actor=f"search/{ctx.workflow_id}")
    except SearchIndexError as exc:
        raise PermanentError(str(exc)) from exc


def search_validate(ctx) -> dict:
    from ..search.index import validate_generation, SearchIndexError
    gid = _gen_id(ctx)
    try:
        checks = validate_generation(ctx.conn, gid)
    except SearchIndexError as exc:
        raise PermanentError(str(exc)) from exc
    if not checks.get("ok"):
        raise PermanentError(f"index validation failed: {checks}")
    return {"generation_id": gid, "validation": checks}


def search_activate(ctx) -> dict:
    from ..search.index import activate_generation, SearchIndexError
    gid = _gen_id(ctx)
    try:
        return activate_generation(ctx.conn, gid,
                                   actor=f"search/{ctx.workflow_id}")
    except SearchIndexError as exc:
        raise PermanentError(str(exc)) from exc


def search_pipelines() -> dict:
    from ..workflow.engine import StageDef
    return {
        "search_index": [
            StageDef("search_plan", search_plan, max_attempts=3),
            StageDef("search_build", search_build, max_attempts=3),
            StageDef("search_validate", search_validate, max_attempts=2),
            StageDef("search_activate", search_activate, max_attempts=2),
        ],
    }
