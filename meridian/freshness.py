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
from datetime import UTC

CHECK_STATUSES = ("current", "changed", "unavailable",
                  "not_monitorable")


def _dataset_record(conn, dataset_id: str) -> dict:
    row = conn.execute(
        "SELECT record FROM datasets WHERE dataset_id=%s",
        (dataset_id,)).fetchone()
    if not row:
        raise KeyError(f"dataset {dataset_id!r} not in registry")
    return row[0] or {}


MAX_PROBE_REDIRECTS = 5


def _probe(url: str, timeout: float = 15.0, resolver=None) -> dict:
    """HEAD with GET-range fallback. Returns header facts only —
    never downloads a body.

    SSRF controls mirror acquisition (acquire.urlsafety): https only, no
    credentials, hostname must resolve to public addresses, and redirects
    are followed MANUALLY with every hop re-validated (a public URL that
    redirects to 169.254.169.254 / loopback is refused).

    KNOWN RESIDUAL RISK: unlike acquisition (which pins the validated IP),
    the hostname is resolved once by validate_url and again by httpx when
    connecting, so a hostile DNS server could answer differently (DNS
    rebinding). Accepted because probed URLs come from the operator-
    controlled registry / acquisition manifests and only HEAD or a 1-byte
    ranged GET (streamed, never read) is sent; do not point this at
    untrusted URLs."""
    from .acquire import urlsafety
    resolver = resolver or urlsafety.resolve_host_ips   # test seam
    try:
        urlsafety.validate_url(url, resolver=resolver)
        with httpx.Client(timeout=timeout, follow_redirects=False) as cl:
            cur = url
            for _ in range(MAX_PROBE_REDIRECTS + 1):
                r = cl.head(cur)
                if r.status_code in (405, 403, 501, 404):
                    # stream and close WITHOUT reading: a server that
                    # ignores Range would otherwise send the whole file.
                    # PDOK OGC items answered HEAD 404 and GET 200, so a
                    # HEAD 404 is retried once; a genuine missing URL
                    # still returns 404 from GET.
                    with cl.stream("GET", cur,
                                   headers={"Range": "bytes=0-0"}) as resp:
                        r = resp
                if r.status_code in (301, 302, 303, 307, 308) and \
                        r.headers.get("location"):
                    from urllib.parse import urljoin
                    nxt = urljoin(cur, r.headers["location"])
                    urlsafety.validate_redirect(nxt, resolver=resolver)
                    cur = nxt
                    continue
                return {"http_status": r.status_code,
                        "etag": r.headers.get("etag"),
                        "last_modified": r.headers.get("last-modified"),
                        "content_length": _len(
                            r.headers.get("content-length")),
                        "final_url": cur}
            return {"error": "too many redirects"}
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
    probe: dict = {}
    now_status = "not_monitorable"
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
    from datetime import datetime, timedelta
    out = []
    now = datetime.now(UTC)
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
    s: dict = {}
    for r in rows:
        s[r["state"]] = s.get(r["state"], 0) + 1
    return s


# ----------------------------------------------------------------------
# Snapshot-anchored freshness (GEO-0011 M9-J): is upstream still the
# bytes we archived? Derived from the acquisition manifests, so it works
# for sources whose landing URL carries no version headers.
# ----------------------------------------------------------------------

def _normalize_archive_manifest(raw: dict) -> dict | None:
    """Map bulk and OGC acquisition manifests onto one snapshot shape.

    Direct downloads record ``requested_url`` and ``blob_sha256``.
    OGC API Features archives record ``source_url`` and ``blob.sha256``.
    Missing identity fields stay missing; this function does not invent
    a URL or checksum.
    """
    dataset_id = raw.get("dataset_id")
    url = raw.get("requested_url") or raw.get("source_url")
    blob_raw = raw.get("blob")
    blob = blob_raw if isinstance(blob_raw, dict) else {}
    sha = raw.get("blob_sha256") or blob.get("sha256")
    if not dataset_id or not url or not sha:
        return None
    size = raw.get("size_bytes")
    if size is None:
        size = blob.get("size_bytes")
    # OGC archives store the fetched page length separately from the
    # extracted GeoJSON blob. Probe the source URL against that length.
    if (not raw.get("requested_url") and raw.get("source_url")
            and raw.get("raw_response_bytes") is not None):
        size = raw.get("raw_response_bytes")
    out = dict(raw)
    out["dataset_id"] = dataset_id
    out["requested_url"] = url
    out["blob_sha256"] = sha
    if size is not None:
        out["size_bytes"] = size
    return out


def archived_snapshots(archive_root: str) -> list[dict]:
    """Latest acquisition manifest per (dataset_id, requested_url) from
    the immutable archive (read-only)."""
    from pathlib import Path
    mdir = Path(archive_root) / "manifests"
    latest: dict[tuple, dict] = {}
    if not mdir.is_dir():
        return []
    for p in sorted(mdir.glob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        m = _normalize_archive_manifest(raw) if isinstance(raw, dict) else None
        if m is None:
            continue
        key = (m["dataset_id"], m["requested_url"])
        cur = latest.get(key)
        if cur is None or (m.get("acquired_at") or "") >= \
                (cur.get("acquired_at") or ""):
            latest[key] = m
    return sorted(latest.values(),
                  key=lambda m: (m["dataset_id"], m["requested_url"]))


def _http_date(v):
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(v) if v else None
    except (TypeError, ValueError):
        return None


def classify_snapshot(manifest: dict, probe: dict) -> tuple[str, list]:
    """('current'|'changed'|'unavailable', reasons). Changed when the
    upstream size differs from the archived bytes, or upstream was
    modified AFTER we acquired it (when it reports a date)."""
    if "error" in probe:
        return "unavailable", [probe["error"]]
    hs = probe.get("http_status") or 0
    if not 200 <= hs < 400:
        return "unavailable", [f"http {hs}"]
    reasons = []
    up_len = probe.get("content_length")
    if up_len is not None and manifest.get("size_bytes") is not None \
            and int(up_len) != int(manifest["size_bytes"]):
        reasons.append(f"size {manifest['size_bytes']} -> {up_len}")
    from datetime import datetime
    lm = _http_date(probe.get("last_modified"))
    acq = manifest.get("acquired_at")
    try:
        acq_dt = datetime.strptime(acq, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=UTC) if acq else None
    except ValueError:
        acq_dt = None
    if lm and acq_dt and lm > acq_dt:
        reasons.append(f"modified {probe['last_modified']} after "
                       f"acquisition {acq}")
    return ("changed" if reasons else "current"), reasons


def check_snapshots(conn, archive_root: str, *, timeout: float = 15.0,
                    opener=None, only_dataset: str | None = None
                    ) -> list[dict]:
    """HEAD each archived snapshot's source URL once (sequential, no
    body download) and record snapshot_checks rows."""
    out = []
    for m in archived_snapshots(archive_root):
        if only_dataset and m["dataset_id"] != only_dataset:
            continue
        probe = (opener or _probe)(m["requested_url"], timeout)
        status, reasons = classify_snapshot(m, probe)
        conn.execute(
            "INSERT INTO snapshot_checks (dataset_id, snapshot_sha256,"
            " url, status, reasons, snapshot_size_bytes,"
            " snapshot_acquired_at, upstream_size_bytes,"
            " upstream_last_modified, upstream_etag, http_status, detail)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (m["dataset_id"], m["blob_sha256"], m["requested_url"],
             status, reasons, m.get("size_bytes"), m.get("acquired_at"),
             probe.get("content_length"), probe.get("last_modified"),
             probe.get("etag"), probe.get("http_status"),
             probe.get("error")))
        out.append({"dataset_id": m["dataset_id"],
                    "url": m["requested_url"],
                    "snapshot_sha256": m["blob_sha256"],
                    "status": status, "reasons": reasons,
                    "snapshot_size_bytes": m.get("size_bytes"),
                    "upstream_size_bytes": probe.get("content_length"),
                    "upstream_last_modified": probe.get("last_modified")})
    conn.commit()
    return out


def rebuild_plan(conn) -> dict:
    """Refresh plan from the LATEST check per (dataset, url): every
    'changed' snapshot gets a concrete, ordered action list. Staging is
    automatable (see `submit_refresh`); promotion/activation are listed
    as operator-gated steps — nothing here publishes data."""
    rows = conn.execute(
        "SELECT DISTINCT ON (dataset_id, url) dataset_id, url,"
        " snapshot_sha256, status, reasons, checked_at FROM"
        " snapshot_checks ORDER BY dataset_id, url, checked_at DESC"
    ).fetchall()
    items = []
    for did, url, sha, status, reasons, at in rows:
        item = {"dataset_id": did, "url": url, "snapshot_sha256": sha,
                "status": status, "reasons": list(reasons or []),
                "checked_at": at.isoformat()}
        if status == "changed":
            item["actions"] = [
                {"step": "refresh_snapshot", "automated": True,
                 "detail": "acquire the new bytes, stage resumably, "
                           "reconcile (workflow refresh_snapshot)"},
                {"step": "promote_regions", "automated": False,
                 "detail": "re-run promote_region for regions whose "
                           "source rows changed"},
                {"step": "build_release_and_search", "automated": False,
                 "detail": "new release + regional search generations; "
                           "activation is policy-gated"},
                {"step": "coverage_rebuild", "automated": True,
                 "detail": "coverage build-staged / build-search"}]
        items.append(item)
    return {"changed": sum(1 for i in items if i["status"] == "changed"),
            "items": items}


_CADENCE_DAYS: dict[str, int] = {
    "daily": 3,
    "weekly": 14,
    "monthly": 45,
    "quarterly": 120,
    "annual": 400,
    "biannual": 210,
}


def dataset_cadence_staleness(record: dict | None, *, now=None) -> dict:
    """Read-only cadence staleness from a registered dataset card.

    Uses ``dates.last_updated`` or ``dates.published`` as the observation
    timestamp and ``access.update_cadence`` (or ``dates.update_cadence``).
    Missing timestamps or unknown cadences stay ``unknown``. This helper
    never probes the network and never treats a missing check as current.
    """
    rec = record if isinstance(record, dict) else {}
    dates_raw = rec.get("dates")
    access_raw = rec.get("access")
    dates = dates_raw if isinstance(dates_raw, dict) else {}
    access = access_raw if isinstance(access_raw, dict) else {}
    observed = dates.get("last_updated") or dates.get("published")
    cadence = access.get("update_cadence") or dates.get("update_cadence")
    cadence_s = cadence.strip().lower() if isinstance(cadence, str) else None
    # Cards sometimes store phrases such as "annual municipal..."; take the
    # first token only when it is a known cadence word.
    if cadence_s and cadence_s not in _CADENCE_DAYS:
        token = cadence_s.split()[0] if cadence_s.split() else ""
        cadence_s = token if token in _CADENCE_DAYS else cadence_s
    result = evaluate_staleness(
        str(observed) if observed else None, cadence_s, now=now)
    return {
        "status": result.get("status") or "unknown",
        "age_days": result.get("age_days"),
        "threshold_days": result.get("threshold_days"),
        "warning": result.get("warning"),
        "observed_at": observed or None,
        "cadence": cadence if isinstance(cadence, str) else None,
        "probe": "not_performed",
        "note": (
            "Cadence classification from registered dates only; "
            "not a live upstream probe."
        ),
    }


def evaluate_staleness(
    observed_at: str | None,
    cadence: str | None,
    *,
    now=None,
) -> dict:
    """Classify a source's freshness against its declared update cadence (GEO-0015 / Workstream J).

    Returns ``status`` in {``fresh``, ``aging``, ``stale``, ``unknown``} plus ``age_days``.
    """
    from datetime import datetime

    if not observed_at:
        return {"status": "unknown", "age_days": None, "warning": "no observation timestamp"}
    s = str(observed_at).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        obs = datetime.fromisoformat(s)
    except ValueError:
        return {"status": "unknown", "age_days": None, "warning": f"unparseable timestamp: {observed_at!r}"}
    if obs.tzinfo is None:
        obs = obs.replace(tzinfo=UTC)
    ref = now if now is not None else datetime.now(UTC)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=UTC)
    age_days = max(0.0, (ref - obs).total_seconds() / 86400.0)
    limit = _CADENCE_DAYS.get((cadence or "").strip().lower())
    if limit is None:
        return {"status": "unknown", "age_days": round(age_days, 1),
                "warning": f"cadence {cadence!r} has no deterministic staleness threshold"}
    if age_days >= limit:
        return {"status": "stale", "age_days": round(age_days, 1), "threshold_days": limit,
                "warning": f"source age {age_days:.1f}d exceeds {cadence} threshold ({limit}d)"}
    if age_days >= limit * 0.75:
        return {"status": "aging", "age_days": round(age_days, 1), "threshold_days": limit,
                "warning": f"source age {age_days:.1f}d approaching {cadence} threshold ({limit}d)"}
    return {"status": "fresh", "age_days": round(age_days, 1), "threshold_days": limit, "warning": None}


def diff_geojson_snapshots(
    prev_path,
    curr_path,
    *,
    id_field: str | None = None,
) -> dict:
    """Compare two immutable GeoJSON FeatureCollection snapshots at feature level.

    Hashes each feature canonically without mutating either snapshot file.
    Returns counts and changed feature IDs (capped for bounded output).
    """
    import hashlib
    import json
    from pathlib import Path

    def _index(p: Path) -> tuple[str, dict[str, str]]:
        raw = p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        doc = json.loads(raw.decode("utf-8"))
        feats = doc.get("features") if isinstance(doc, dict) else []
        idx: dict[str, str] = {}
        for i, f in enumerate(feats or []):
            fid = None
            if id_field and isinstance(f.get("properties"), dict):
                fid = f["properties"].get(id_field)
            if fid is None:
                fid = f.get("id")
            if fid is None:
                fid = f"__idx_{i}"
            canonical = json.dumps(f, sort_keys=True, separators=(",", ":")).encode("utf-8")
            idx[str(fid)] = hashlib.sha256(canonical).hexdigest()
        return sha, idx

    prev_sha, prev_idx = _index(Path(prev_path))
    curr_sha, curr_idx = _index(Path(curr_path))
    prev_keys, curr_keys = set(prev_idx), set(curr_idx)
    added = sorted(curr_keys - prev_keys)
    removed = sorted(prev_keys - curr_keys)
    common = prev_keys & curr_keys
    modified = sorted(k for k in common if prev_idx[k] != curr_idx[k])
    unchanged = len(common) - len(modified)
    return {
        "prev_sha256": prev_sha,
        "curr_sha256": curr_sha,
        "identical_bytes": prev_sha == curr_sha,
        "added": len(added),
        "removed": len(removed),
        "modified": len(modified),
        "unchanged": unchanged,
        "added_ids_sample": added[:50],
        "removed_ids_sample": removed[:50],
        "modified_ids_sample": modified[:50],
    }
