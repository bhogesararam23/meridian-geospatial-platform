"""GeoNames bulk staging: bounded-memory, resumable, idempotent.

Streams ``allCountries`` (feature rows) and ``alternateNamesV2`` straight
from an archived, hash-verified zip into the immutable staging tier:

- features  -> ``source_records`` (same shape the in-memory adapter
  produces, adapter ``geonames``), one extraction run per job;
- alt names -> ``source_alt_names`` (language-tagged, one row per source
  assertion, bound to snapshot + licence domain).

Memory is O(batch_size). The cursor lives in ``ingest_checkpoints`` and
is advanced in the SAME transaction as the batch it covers, so a kill at
any instant leaves cursor and data consistent; resuming skips
``lines_done`` raw lines (decompress-and-discard, no parsing) and
continues. Re-running a completed job is a no-op; re-staging the same
snapshot never duplicates (ON CONFLICT DO NOTHING on the same
idempotency key the row-wise path uses).

This module never writes canonical entities. Promotion to canonical
data stays on the governed proposal -> verdict -> policy path, bounded
by region/filters (see docs).
"""
from __future__ import annotations

import hashlib
import json
import struct
import time
import zipfile
from itertools import islice
from pathlib import Path

from psycopg.types.json import Jsonb

from ..canonical import ids
from ..extract import adapters
from ..extract.geonames import (_ALT_COLS, _COLS, _f, _i,
                                _parse_alternatenames, feature_attributes)

DEFAULT_BATCH = 20_000
MAX_WARNINGS = 50
_MAX_MEMBER_UNCOMPRESSED = 4 * 1024 ** 3


class IngestBusy(RuntimeError):
    """Another worker holds the advisory lock for this job."""


# ---------------------------------------------------------------- streaming

def _pick_member(zf: zipfile.ZipFile, member: str | None) -> str:
    names = zf.namelist()
    if member:
        cand = [n for n in names if member.lower() in n.lower()
                and "readme" not in n.lower()]
    else:
        cand = [n for n in names if n.lower().endswith(".txt")
                and "readme" not in n.lower()
                and "alternatenames" not in n.lower()
                and "iso-languagecodes" not in n.lower()]
    if not cand:
        raise ValueError(f"no matching data member in zip "
                         f"(member={member!r}, have {names[:6]})")
    name = max(cand, key=lambda n: zf.getinfo(n).file_size)
    if zf.getinfo(name).file_size > _MAX_MEMBER_UNCOMPRESSED:
        raise ValueError(f"member {name} exceeds uncompressed cap")
    return name


def _open_lines(path: Path, member: str | None):
    """Return (binary line iterator, member name). Streams; never
    buffers the member."""
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return open(path, "rb"), path.name
    name = _pick_member(zf, member)
    return zf.open(name), name


def resolve_member(path: Path, member: str | None) -> str:
    """Name of the data member that would be streamed (no handle kept)."""
    try:
        with zipfile.ZipFile(path) as zf:
            return _pick_member(zf, member)
    except zipfile.BadZipFile:
        return path.name


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                return h.hexdigest()
            h.update(b)


def _decode(raw: bytes) -> str:
    # NUL cannot be stored in text/jsonb — drop, never fail the batch
    return raw.decode("utf-8", errors="replace").replace("\x00", "") \
        .rstrip("\n\r")


# ---------------------------------------------------------------- checkpoint

def _job_key(kind: str, dataset_id: str, sha: str, member: str,
             filters: dict) -> str:
    fh = hashlib.sha256(json.dumps(filters, sort_keys=True)
                        .encode()).hexdigest()[:12]
    return f"{kind}|{dataset_id}|{sha[:16]}|{member}|{fh}"


def _lock_id(job_key: str) -> int:
    return int.from_bytes(hashlib.sha256(job_key.encode()).digest()[:8],
                          "big", signed=True)


def get_job(conn, job_key: str) -> dict | None:
    row = conn.execute(
        "SELECT job_key, kind, dataset_id, snapshot_sha256, member, run_id,"
        " status, lines_done, rows_seen, rows_inserted, rows_duplicate,"
        " rows_rejected, rows_filtered, batch_size, warnings, error,"
        " started_at, updated_at, finished_at FROM ingest_checkpoints"
        " WHERE job_key=%s", (job_key,)).fetchone()
    if not row:
        return None
    keys = ["job_key", "kind", "dataset_id", "snapshot_sha256", "member",
            "run_id", "status", "lines_done", "rows_seen", "rows_inserted",
            "rows_duplicate", "rows_rejected", "rows_filtered",
            "batch_size", "warnings", "error", "started_at", "updated_at",
            "finished_at"]
    d = dict(zip(keys, row, strict=False))
    d["run_id"] = str(d["run_id"]) if d["run_id"] else None
    return d


def list_jobs(conn, dataset_id: str | None = None) -> list[dict]:
    rows = conn.execute(
        "SELECT job_key FROM ingest_checkpoints WHERE %s::text IS NULL"
        " OR dataset_id=%s ORDER BY started_at", (dataset_id, dataset_id)
    ).fetchall()
    return [get_job(conn, r[0]) for r in rows]


# ---------------------------------------------------------------- core loop

def _run_job(conn, *, kind: str, path: Path, member: str | None,
             dataset_id: str, snapshot_sha256: str, licence_domain: str,
             filters: dict, batch_size: int, max_batches: int | None,
             parse_batch, write_batch, adapter_meta: dict | None,
             verify_hash: bool, progress=None) -> dict:
    t0 = time.monotonic()
    actual = sha256_file(path) if verify_hash else snapshot_sha256
    if actual != snapshot_sha256:
        raise ValueError(
            f"snapshot_sha256 mismatch: declared {snapshot_sha256} but "
            f"file hashes to {actual} — refusing to stage under a false "
            "snapshot identity")
    member_name = resolve_member(path, member)
    key = _job_key(kind, dataset_id, snapshot_sha256, member_name, filters)
    lock = _lock_id(key)
    got = conn.execute("SELECT pg_try_advisory_lock(%s)", (lock,)
                       ).fetchone()[0]
    if not got:
        raise IngestBusy(f"job {key} is held by another worker")
    try:
        job = get_job(conn, key)
        if job and job["status"] == "completed":
            job["resumed_from"] = job["lines_done"]
            job["noop"] = True
            return job
        if job is None:
            run_id = None
            if adapter_meta is not None:
                from ..canonical.service import CanonicalService
                run_id = CanonicalService(
                    conn, actor=f"ingest/{kind}").begin_extraction(
                    snapshot_sha256, dataset_id, adapter_meta["adapter"],
                    adapter_meta["version"], adapters.SCHEMA_MAP_VERSION)
            conn.execute(
                "INSERT INTO ingest_checkpoints (job_key, kind, dataset_id,"
                " snapshot_sha256, member, run_id, batch_size)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (key, kind, dataset_id, snapshot_sha256, member_name,
                 run_id, batch_size))
            conn.commit()
            job = get_job(conn, key)
        else:
            conn.execute(
                "UPDATE ingest_checkpoints SET status='running', error=NULL,"
                " updated_at=clock_timestamp() WHERE job_key=%s", (key,))
            conn.commit()
        start = job["lines_done"]
        resumed_from = start
        fh, _ = _open_lines(path, member)
        if start:                       # decompress-and-discard
            for _ in islice(fh, start):
                pass
        warnings = list(job["warnings"] or [])
        batches = 0
        try:
            while True:
                raw = list(islice(fh, batch_size))
                if not raw:
                    break
                parsed, stats = parse_batch(raw, start + 1)
                with conn.transaction():
                    ins = write_batch(conn, job, parsed) if parsed else 0
                    dup = len(parsed) - ins
                    for w in stats["warnings"]:
                        if len(warnings) < MAX_WARNINGS:
                            warnings.append(w)
                    conn.execute(
                        "UPDATE ingest_checkpoints SET"
                        " lines_done=lines_done+%s,"
                        " rows_seen=rows_seen+%s,"
                        " rows_inserted=rows_inserted+%s,"
                        " rows_duplicate=rows_duplicate+%s,"
                        " rows_rejected=rows_rejected+%s,"
                        " rows_filtered=rows_filtered+%s,"
                        " warnings=%s, updated_at=clock_timestamp()"
                        " WHERE job_key=%s",
                        (len(raw), stats["seen"], ins, dup,
                         stats["rejected"], stats["filtered"],
                         Jsonb(warnings), key))
                # durable per batch: conn.transaction() alone is only a
                # savepoint when an implicit transaction is already open
                conn.commit()
                start += len(raw)
                batches += 1
                if progress:
                    progress(key, start, time.monotonic() - t0)
                if max_batches is not None and batches >= max_batches:
                    fh.close()
                    out = get_job(conn, key)
                    if out is None:
                        raise RuntimeError(f"ingest job disappeared: {key}")
                    out["resumed_from"] = resumed_from
                    out["interrupted"] = True
                    return out
        except BaseException as exc:
            conn.rollback()
            conn.execute(
                "UPDATE ingest_checkpoints SET status='failed', error=%s,"
                " updated_at=clock_timestamp() WHERE job_key=%s",
                (f"{type(exc).__name__}: {exc}"[:500], key))
            conn.commit()
            raise
        finally:
            fh.close()
        done = get_job(conn, key)
        with conn.transaction():
            conn.execute(
                "UPDATE ingest_checkpoints SET status='completed',"
                " finished_at=clock_timestamp(), updated_at=clock_timestamp()"
                " WHERE job_key=%s", (key,))
            if done["run_id"]:
                conn.execute(
                    "UPDATE extraction_runs SET status='completed',"
                    " records_seen=%s, records_accepted=%s,"
                    " records_rejected=%s, warnings=%s,"
                    " finished_at=clock_timestamp() WHERE run_id=%s",
                    (done["rows_seen"], done["rows_inserted"],
                     done["rows_rejected"], Jsonb(warnings),
                     done["run_id"]))
        conn.commit()
        out = get_job(conn, key)
        if out is None:
            raise RuntimeError(f"ingest job disappeared: {key}")
        out["resumed_from"] = resumed_from
        out["elapsed_s"] = round(time.monotonic() - t0, 2)
        return out
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (lock,))
        conn.commit()


# ---------------------------------------------------------------- features

def _wkb_point(lon: float, lat: float) -> str:
    # identical bytes to canonical.geometry.geojson_to_wkb for a 2D Point
    # (asserted in tests) — avoids per-row shapely/JSON overhead
    return struct.pack("<BIdd", 1, 1, lon, lat).hex()


def stage_features(conn, path: str | Path, *, dataset_id: str,
                   snapshot_sha256: str, licence_domain: str,
                   member: str | None = None,
                   country_filter: list[str] | None = None,
                   feature_classes: list[str] | None = None,
                   min_population: int | None = None,
                   batch_size: int = DEFAULT_BATCH,
                   max_batches: int | None = None,
                   verify_hash: bool = True, progress=None) -> dict:
    """Stream a GeoNames feature dump into ``source_records``."""
    path = Path(path)
    cset = {c.upper() for c in country_filter} if country_filter else None
    fset = {c.upper() for c in feature_classes} if feature_classes else None
    meta = {"adapter": "geonames",
            "version": adapters.ADAPTERS["geonames"]["version"]}
    filters = {"countries": sorted(cset) if cset else None,
               "classes": sorted(fset) if fset else None,
               "min_pop": min_population}
    member_name = resolve_member(path, member)

    def parse(raw, first_line_no):
        rows, rejected, filtered, seen = [], 0, 0, 0
        warns: list[str] = []
        for off, b in enumerate(raw):
            line = _decode(b)
            if not line:
                continue
            seen += 1
            cols = line.split("\t")
            if len(cols) < 19:
                rejected += 1
                if len(warns) < 5:
                    warns.append(f"line {first_line_no + off}: "
                                 f"{len(cols)} cols < 19 — rejected")
                continue
            d = dict(zip(_COLS, cols, strict=False))
            gid = d["geonameid"].strip()
            cc = d["country_code"].strip().upper()
            if not gid:
                rejected += 1
                continue
            if cset and cc not in cset:
                filtered += 1
                continue
            if fset and d["feature_class"].strip().upper() not in fset:
                filtered += 1
                continue
            if min_population is not None and \
                    d["feature_class"].strip().upper() == "P":
                pop = _i(d["population"])
                if pop is not None and pop < min_population:
                    filtered += 1
                    continue
            lat, lon = _f(d["latitude"]), _f(d["longitude"])
            if lat is None or lon is None or not (-90 <= lat <= 90
                                                  and -180 <= lon <= 180):
                rejected += 1
                if len(warns) < 5:
                    warns.append(f"geonameid {gid}: bad coordinates — "
                                 "rejected")
                continue
            attrs = feature_attributes(d, cc)
            alts = _parse_alternatenames(d["alternatenames"])
            if alts:
                attrs["alt_names"] = alts
            attrs = {k: v for k, v in attrs.items() if v is not None}
            rows.append((str(ids.uuid7()), gid,
                         f"geonames:{member_name}:{gid}",
                         json.dumps(attrs, ensure_ascii=False,
                                    separators=(",", ":")),
                         _wkb_point(lon, lat)))
        return rows, {"seen": seen, "rejected": rejected,
                      "filtered": filtered, "warnings": warns}

    def write(conn_, job, rows):
        with conn_.cursor() as cur:
            cur.execute(
                "CREATE TEMP TABLE IF NOT EXISTS _stage_sr ("
                " srid uuid, native_id text, locator text, attrs text,"
                " wkb_hex text) ON COMMIT DELETE ROWS")
            with cur.copy("COPY _stage_sr (srid, native_id, locator, attrs,"
                          " wkb_hex) FROM STDIN") as cp:
                for r in rows:
                    cp.write_row(r)
            cur.execute(
                "INSERT INTO source_records (source_record_id, run_id,"
                " dataset_id, snapshot_sha256, source_native_id,"
                " record_locator, attributes, geometry_wkb, geometry_format,"
                " source_crs, axis_order, licence_domain, adapter,"
                " adapter_version)"
                " SELECT srid, %s::uuid, %s, %s, native_id, locator,"
                " attrs::jsonb, decode(wkb_hex,'hex'), 'geojson',"
                " 'OGC:CRS84', 'lon_lat', %s, %s, %s FROM _stage_sr"
                " ON CONFLICT (dataset_id, snapshot_sha256, source_native_id,"
                " adapter, adapter_version) WHERE adapter IS NOT NULL"
                " DO NOTHING",
                (job["run_id"], dataset_id, snapshot_sha256, licence_domain,
                 meta["adapter"], meta["version"]))
            return cur.rowcount

    return _run_job(
        conn, kind="geonames_features", path=path, member=member,
        dataset_id=dataset_id, snapshot_sha256=snapshot_sha256,
        licence_domain=licence_domain, filters=filters,
        batch_size=batch_size, max_batches=max_batches, parse_batch=parse,
        write_batch=write, adapter_meta=meta, verify_hash=verify_hash,
        progress=progress)


# ---------------------------------------------------------------- alt names

def stage_alt_names(conn, path: str | Path, *, dataset_id: str,
                    snapshot_sha256: str, licence_domain: str,
                    member: str | None = "alternateNamesV2",
                    batch_size: int = DEFAULT_BATCH,
                    max_batches: int | None = None,
                    verify_hash: bool = True, progress=None) -> dict:
    """Stream alternateNamesV2 into ``source_alt_names`` (all rows,
    language-tagged, verbatim; orphans are kept and counted by
    ``reconcile``)."""
    path = Path(path)

    def parse(raw, first_line_no):
        rows, rejected, seen = [], 0, 0
        warns: list[str] = []
        for off, b in enumerate(raw):
            line = _decode(b)
            if not line:
                continue
            seen += 1
            cols = line.split("\t")
            if len(cols) < 4:
                rejected += 1
                continue
            cols += [""] * (10 - len(cols))
            d = dict(zip(_ALT_COLS, cols, strict=False))
            aid = _i(d["alternateNameId"])
            gid = d["geonameid"].strip()
            nm = d["alternate_name"].strip()
            if aid is None or not gid or not nm:
                rejected += 1
                if len(warns) < 5:
                    warns.append(f"line {first_line_no + off}: missing "
                                 "id/geonameid/name — rejected")
                continue
            lang = d["isolanguage"].strip() or None
            flag = lambda k: d[k].strip() in ("1", "true", "True")  # noqa
            rows.append((aid, gid, lang, nm, flag("isPreferredName"),
                         flag("isShortName"), flag("isColloquialName"),
                         flag("isHistoricName"),
                         d["from"].strip() or None,
                         d["to"].strip() or None))
        return rows, {"seen": seen, "rejected": rejected, "filtered": 0,
                      "warnings": warns}

    def write(conn_, job, rows):
        with conn_.cursor() as cur:
            cur.execute(
                "CREATE TEMP TABLE IF NOT EXISTS _stage_alt ("
                " aid bigint, gid text, lang text, nm text, pref boolean,"
                " short boolean, coll boolean, hist boolean, vfrom text,"
                " vto text) ON COMMIT DELETE ROWS")
            with cur.copy("COPY _stage_alt FROM STDIN") as cp:
                for r in rows:
                    cp.write_row(r)
            cur.execute(
                "INSERT INTO source_alt_names (dataset_id, snapshot_sha256,"
                " alt_name_id, source_native_id, lang, name, is_preferred,"
                " is_short, is_colloquial, is_historic, valid_from, valid_to,"
                " licence_domain)"
                " SELECT %s, %s, aid, gid, lang, nm, pref, short, coll, hist,"
                " vfrom, vto, %s FROM _stage_alt"
                " ON CONFLICT (dataset_id, snapshot_sha256, alt_name_id)"
                " DO NOTHING", (dataset_id, snapshot_sha256, licence_domain))
            return cur.rowcount

    return _run_job(
        conn, kind="geonames_alt_names", path=path, member=member,
        dataset_id=dataset_id, snapshot_sha256=snapshot_sha256,
        licence_domain=licence_domain, filters={},
        batch_size=batch_size, max_batches=max_batches, parse_batch=parse,
        write_batch=write, adapter_meta=None, verify_hash=verify_hash,
        progress=progress)


# ---------------------------------------------------------------- verify

def reconcile(conn, *, dataset_id: str, feature_snapshot: str,
              alt_snapshot: str | None = None) -> dict:
    """Independent reconciliation of staged data against checkpoints.

    Returns counts computed directly from the tables (not from the
    checkpoint) plus invariant booleans; ``ok`` is True only if every
    invariant holds."""
    ver = adapters.ADAPTERS["geonames"]["version"]
    n_feat = conn.execute(
        "SELECT count(*) FROM source_records WHERE dataset_id=%s AND"
        " snapshot_sha256=%s AND adapter='geonames' AND adapter_version=%s",
        (dataset_id, feature_snapshot, ver)).fetchone()[0]
    out = {"features_in_table": n_feat}
    fj = conn.execute(
        "SELECT rows_seen, rows_inserted, rows_duplicate, rows_rejected,"
        " rows_filtered, lines_done, status FROM ingest_checkpoints"
        " WHERE kind='geonames_features' AND dataset_id=%s AND"
        " snapshot_sha256=%s", (dataset_id, feature_snapshot)).fetchall()
    inv = {}
    inv["feature_job_completed"] = bool(fj) and all(r[6] == "completed"
                                                    for r in fj)
    inv["feature_accounting"] = all(r[0] == r[1] + r[2] + r[3] + r[4]
                                    for r in fj)
    out["feature_jobs"] = len(fj)
    if alt_snapshot:
        n_alt = conn.execute(
            "SELECT count(*) FROM source_alt_names WHERE dataset_id=%s AND"
            " snapshot_sha256=%s", (dataset_id, alt_snapshot)).fetchone()[0]
        orphan = conn.execute(
            "SELECT count(*) FROM source_alt_names a WHERE a.dataset_id=%s"
            " AND a.snapshot_sha256=%s AND NOT EXISTS (SELECT 1 FROM"
            " source_records s WHERE s.dataset_id=a.dataset_id AND"
            " s.snapshot_sha256=%s AND s.adapter='geonames' AND"
            " s.source_native_id=a.source_native_id)",
            (dataset_id, alt_snapshot, feature_snapshot)).fetchone()[0]
        aj = conn.execute(
            "SELECT rows_seen, rows_inserted, rows_duplicate, rows_rejected,"
            " status FROM ingest_checkpoints WHERE kind='geonames_alt_names'"
            " AND dataset_id=%s AND snapshot_sha256=%s",
            (dataset_id, alt_snapshot)).fetchall()
        inv["alt_job_completed"] = bool(aj) and all(r[4] == "completed"
                                                    for r in aj)
        inv["alt_accounting"] = all(r[0] == r[1] + r[2] + r[3] for r in aj)
        inv["alt_table_matches_checkpoint"] = (
            bool(aj) and n_alt == sum(r[1] for r in aj))
        out.update(alt_names_in_table=n_alt, alt_orphans=orphan,
                   alt_orphan_ratio=round(orphan / n_alt, 6) if n_alt else 0)
    inv["features_match_checkpoint"] = (
        bool(fj) and n_feat == sum(r[1] for r in fj))
    out["invariants"] = inv
    out["ok"] = all(inv.values())
    return out
