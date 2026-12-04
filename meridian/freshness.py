"""Source freshness monitoring (GEO-0011 / M9 §12).

Polite, operator-triggered upstream checks: one HEAD (GET range
fallback) per dataset per run, recorded in ``source_checks``. State is
derived at read time — never stored stale:

  not_monitorable  no directly-fetchable download URL on the record
  unavailable      network/HTTP failure reaching the source
  changed          etag / last-modified / content-length differs
                   from the previous *successful* check
  current          unchanged vs previous successful check
  unknown          never successfully checked (or only failures)

Rate-limit respect: sequential checks only, no body downloads, no
retry loops. Operators control cadence via CLI/scheduler; the module
itself never polls on a timer.
"""
from __future__ import annotations

import json

import httpx

from .acquire.engine import pick_download_url

CHECK_STATUSES = ("current", "changed", "unavailable",
                  "not_monitorable")


def _dataset_record(conn, dataset_id: str) -> dict:
    row = conn.execute(
        "SELECT record FROM datasets WHERE dataset_id=%s",
        (dataset_id,)).fetchone()
    if not row:
        raise KeyError(f"dataset {dataset_id!r} not in registry")
    return row[0] or {}


def _probe(url: str, timeout: float = 15.0) -> dict:
    """HEAD with GET-range fallback. Returns header facts only —
    never downloads a body."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as cl:
            r = cl.head(url)
            if r.status_code in (405, 403, 501):
                r = cl.get(url, headers={"Range": "bytes=0-0"})
            return {"http_status": r.status_code,
                    "etag": r.headers.get("etag"),
                    "last_modified": r.headers.get("last-modified"),
                    "content_length": _len(r.headers.get("content-length")),
                    "final_url": str(r.url)}
    except Exception as exc:  # noqa: BLE001 — network failure is data
        return {"error": f"{type(exc).__name__}: {exc}"}


def _len(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _last_success_fingerprint(conn, dataset_id: str) -> dict | None:
    row = conn.execute(
        "SELECT etag, last_modified, content_length FROM source_checks"
        " WHERE dataset_id=%s AND status IN ('current','changed')"
        " ORDER BY checked_at DESC LIMIT 1", (dataset_id,)).fetchone()
    if not row:
        return None
    return {"etag": row[0], "last_modified": row[1],
            "content_length": row[2]}


def check_dataset(conn, dataset_id: str, *, timeout: float = 15.0,
                  opener=None) -> dict:
    """Run one freshness check for a dataset and record it.

    ``opener`` is a test seam: callable(url, timeout) -> probe dict.
    Returns the recorded check row as a dict."""
    record = _dataset_record(conn, dataset_id)
    access = record.get("access") or {}
    card = {"access": access}
    url = pick_download_url(card)
    now_status, probe = "not_monitorable", {}
    if url:
        probe = (opener or _probe)(url, timeout)
        if "error" in probe:
            now_status = "unavailable"
        elif 200 <= (probe.get("http_status") or 0) < 400:
            prev = _last_success_fingerprint(conn, dataset_id)
            now_status = ("changed" if prev and (
                prev["etag"] != probe.get("etag")
                or prev["last_modified"] != probe.get("last_modified")
                or prev["content_length"] != probe.get("content_length"))
                else "current")
            if prev is None:
                now_status = "current"  # first observation = baseline
        else:
            now_status = "unavailable"
    cur = conn.execute(
        "INSERT INTO source_checks (dataset_id, status, url,"
        " http_status, etag, last_modified, content_length, detail)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING check_id",
        (dataset_id, now_status, url,
         probe.get("http_status"), probe.get("etag"),
         probe.get("last_modified"), probe.get("content_length"),
         probe.get("error") or probe.get("detail")))
    check_id = cur.fetchone()[0]
    conn.commit()
    return {"check_id": check_id, "dataset_id": dataset_id,
            "status": now_status, "url": url, **{
                k: v for k, v in probe.items() if k != "error"},
            "detail": probe.get("error")}


def check_all(conn, *, timeout: float = 15.0, opener=None,
              only: list[str] | None = None) -> list[dict]:
    """Sequential checks for every monitorable dataset (or `only`).
    Sequential by design — no concurrency against publisher hosts."""
    if only:
        ids = only
    else:
        ids = [r[0] for r in conn.execute(
            "SELECT dataset_id FROM datasets ORDER BY dataset_id")]
    return [check_dataset(conn, d, timeout=timeout, opener=opener)
            for d in ids]


def report(conn) -> dict:
    """Freshness report: latest check per dataset + derived state.

    Derived state adds 'stale' when the latest successful check is
    older than the dataset's declared update cadence (record
    dates.update_cadence_days, if present) — 'unknown' when there is
    no successful check at all."""
    rows = conn.execute(
        "SELECT DISTINCT ON (dataset_id) dataset_id, checked_at, status,"
        " url, http_status, etag, last_modified, content_length, detail"
        " FROM source_checks ORDER BY dataset_id, checked_at DESC"
    ).fetchall()
    datasets = {r[0]: (r[1] or {}) for r in conn.execute(
        "SELECT dataset_id, record FROM datasets")}
    from datetime import datetime, timezone, timedelta
    out = []
    now = datetime.now(timezone.utc)
    for did, checked_at, status, url, hs, etag, lm, cl, detail in rows:
        rec = datasets.get(did) or {}
        cadence = ((rec.get("dates") or {}).get("update_cadence_days"))
        state = status
        if status in ("current", "changed") and cadence:
            age = now - checked_at
            if age > timedelta(days=float(cadence)):
                state = "stale"
        out.append({
            "dataset_id": did, "state": state,
            "last_check": checked_at.isoformat() if checked_at else None,
            "url": url, "http_status": hs,
            "has_etag": bool(etag),
            "last_modified": lm,
            "content_length": cl, "detail": detail,
            "update_cadence_days": cadence})
    # datasets never checked
    checked = {r["dataset_id"] for r in out}
    for did in datasets:
        if did not in checked:
            out.append({"dataset_id": did, "state": "unknown",
                        "last_check": None})
    out.sort(key=lambda r: r["dataset_id"])
    return {"datasets": out,
            "summary": _summary(out)}


def _summary(rows: list[dict]) -> dict:
    s = {}
    for r in rows:
        s[r["state"]] = s.get(r["state"], 0) + 1
    return s
