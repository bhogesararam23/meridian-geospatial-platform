#!/usr/bin/env python3
"""Backup/restore drill (GEO-0011 M9-N §16).

1. fingerprint the SOURCE database (row counts + content checksums);
2. `pg_dump -Fd -jN` the whole database (timed, sized);
3. create an empty database and `pg_restore -jN` it (timed), optionally
   excluding the DATA of leaf tables to fit the disk;
4. fingerprint the RESTORED database and compare — every table and
   checksum must match exactly (excluded tables are compared separately);
5. for excluded tables, prove the DUMP is complete by checksumming the
   COPY stream inside the dump against COPY ... TO STDOUT of the source;
6. optionally run a command against the restored DB (e.g. the search
   evaluation) to prove it is functionally usable, then drop it.

Never touches the source except for reads. The restore target is created
fresh and refused if it already exists. Logical backups only: no PITR /
WAL archiving is configured in this deployment, which this drill makes
explicit rather than claiming.

Usage:
  python scripts/backup_drill.py --src meridian --dst meridian_restore \
      --dump-dir /tmp/dump --jobs 4 --exclude-data source_alt_names \
      [--verify-cmd "python benchmarks/eval_search_m9.py"] \
      --out benchmarks/results/backup_drill_m9.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# (name, SQL) — each returns ONE row; compared verbatim between DBs
FINGERPRINTS = [
    ("schema_migrations",
     "SELECT count(*), md5(string_agg(version||checksum, ',' ORDER BY"
     " version)) FROM schema_migrations"),
    ("entities",
     "SELECT count(*), md5(string_agg(entity_id::text, ',' ORDER BY"
     " entity_id)) FROM entities"),
    ("assertions",
     "SELECT count(*), md5(string_agg(assertion_id::text, ',' ORDER BY"
     " assertion_id)) FROM assertions"),
    ("proposals", "SELECT count(*), sum(hashtext(proposal_id::text)::bigint)"
                  " FROM proposals"),
    ("provenance_links",
     "SELECT count(*), sum(hashtext(from_id::text||to_id::text)::bigint)"
     " FROM provenance_links"),
    ("source_records",
     "SELECT count(*), sum(hashtext(source_native_id||snapshot_sha256||"
     "adapter)::bigint) FROM source_records"),
    ("source_alt_names",
     "SELECT count(*), sum(hashtext(alt_name_id::text||name)::bigint)"
     " FROM source_alt_names"),
    ("ingest_checkpoints",
     "SELECT count(*), sum(rows_inserted) FROM ingest_checkpoints"),
    ("releases",
     "SELECT count(*), md5(string_agg(release_key||manifest_sha256, ','"
     " ORDER BY release_key)) FROM releases"),
    ("release_artifacts",
     "SELECT count(*), md5(string_agg(sha256, ',' ORDER BY sha256))"
     " FROM release_artifacts"),
    ("tile_tilesets",
     "SELECT count(*), md5(string_agg(tileset_key||status, ',' ORDER BY"
     " tileset_key)) FROM tile_tilesets"),
    ("search_generations",
     "SELECT count(*), md5(string_agg(scope||status||doc_count::text, ','"
     " ORDER BY scope, generation_id)) FROM search_index_generations"),
    ("search_documents",
     "SELECT count(*), sum(hashtext(entity_id::text||display_name)::bigint)"
     " FROM search_documents"),
    ("search_names",
     "SELECT count(*), sum(hashtext(norm||lang)::bigint) FROM search_names"),
    ("coverage_cells",
     "SELECT count(*), sum(feature_count) FROM coverage_cells"),
    ("workflows",
     "SELECT count(*), md5(string_agg(status, ',' ORDER BY workflow_id))"
     " FROM workflows"),
]


def env_for(db: str) -> dict:
    e = dict(os.environ)
    e.setdefault("PGHOST", os.environ.get("MERIDIAN_PG_HOST", "127.0.0.1"))
    e.setdefault("PGPORT", os.environ.get("MERIDIAN_PG_PORT", "5432"))
    e.setdefault("PGUSER", os.environ.get("MERIDIAN_PG_USER", "meridian"))
    if os.environ.get("MERIDIAN_PG_PASSWORD"):
        e["PGPASSWORD"] = os.environ["MERIDIAN_PG_PASSWORD"]
    e["PGDATABASE"] = db
    return e


def psql(db: str, sql: str) -> str:
    r = subprocess.run(["psql", "-At", "-v", "ON_ERROR_STOP=1", "-c", sql],
                       env=env_for(db), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"psql failed on {db}: {r.stderr.strip()}")
    return r.stdout.strip()


def fingerprint(db: str, skip: set[str]) -> dict:
    out = {}
    for name, sql in FINGERPRINTS:
        if name in skip:
            continue
        t0 = time.time()
        out[name] = {"value": psql(db, sql),
                     "secs": round(time.time() - t0, 2)}
    return out


def du(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def stream_md5_from_dump(dump: Path, table: str) -> tuple[str, int]:
    """md5 + row count of the COPY data for `table` inside the dump."""
    p = subprocess.Popen(
        ["pg_restore", "-a", "-t", table, "-f", "-", str(dump)],
        stdout=subprocess.PIPE, env=env_for("postgres"))
    # Content fingerprint only — not used for security decisions.
    h, n, in_copy = hashlib.md5(usedforsecurity=False), 0, False
    for line in p.stdout:
        if not in_copy:
            if line.startswith(b"COPY "):
                in_copy = True
            continue
        if line == b"\\.\n":
            in_copy = False
            continue
        h.update(line)
        n += 1
    p.wait()
    return h.hexdigest(), n


def stream_md5_from_db(db: str, table: str, cols: str) -> tuple[str, int]:
    p = subprocess.Popen(
        ["psql", "-At", "-c", f"COPY (SELECT {cols} FROM {table}) TO STDOUT"],  # nosec B608  # noqa: S608 — table/cols are validated identifiers or DB catalog names
        stdout=subprocess.PIPE, env=env_for(db))
    # Content fingerprint only — not used for security decisions.
    h, n = hashlib.md5(usedforsecurity=False), 0
    for line in p.stdout:
        h.update(line)
        n += 1
    p.wait()
    return h.hexdigest(), n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--dump-dir", required=True)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--compress", type=int, default=3)
    ap.add_argument("--exclude-data", action="append", default=[])
    ap.add_argument("--verify-cmd", default=None)
    ap.add_argument("--keep", action="store_true",
                    help="keep dump + restored DB (default: delete both)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    for nm in (a.src, a.dst):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", nm):
            sys.exit(f"refusing: unsafe database name {nm!r}")
    if a.dst == a.src:
        sys.exit("refusing: dst == src")
    exists = psql("postgres", f"SELECT 1 FROM pg_database WHERE"  # nosec B608  # noqa: S608 — a.dst regex-validated as identifier above
                              f" datname='{a.dst}'")
    if exists:
        sys.exit(f"refusing: database {a.dst} already exists")
    dump = Path(a.dump_dir)
    if dump.exists():
        sys.exit(f"refusing: {dump} already exists")

    skip = set(a.exclude_data)
    for t in skip:
        # table names are interpolated into COPY/information_schema SQL below
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", t):
            sys.exit(f"refusing: unsafe excluded table name {t!r}")
    res: dict = {"src": a.src, "dst": a.dst, "jobs": a.jobs,
                 "excluded_data": sorted(skip),
                 "pitr": "NOT CONFIGURED (logical backups only; no WAL "
                         "archiving) — recovery point = dump time"}
    res["src_db_size_bytes"] = int(psql(
        a.src, "SELECT pg_database_size(current_database())"))
    print("fingerprinting source …", flush=True)
    res["source_fingerprint"] = fingerprint(a.src, set())

    print("dumping …", flush=True)
    t0 = time.time()
    r = subprocess.run(
        ["pg_dump", "-Fd", f"-j{a.jobs}", f"-Z{a.compress}",
         "-f", str(dump), a.src], env=env_for(a.src),
        capture_output=True, text=True)
    res["dump"] = {"secs": round(time.time() - t0, 1),
                   "returncode": r.returncode, "stderr": r.stderr[-500:],
                   "size_bytes": du(dump) if dump.exists() else 0}
    if r.returncode:
        print(json.dumps(res, indent=2))
        return 1

    print("restoring …", flush=True)
    psql("postgres", f"CREATE DATABASE {a.dst}")
    cmd = ["pg_restore", f"-j{a.jobs}", "-d", a.dst, "--no-owner"]
    if skip:
        # pg_restore has no --exclude-table-data (pg_dump only): drop the
        # TABLE DATA entries from a restore list instead
        toc = subprocess.run(["pg_restore", "-l", str(dump)],
                             env=env_for("postgres"), capture_output=True,
                             text=True, check=True).stdout.splitlines()
        # TOC line: "<id>; <oid> <oid> TABLE DATA public <table> <owner>"
        keep = [ln for ln in toc
                if not any(f" TABLE DATA public {t} " in ln + " "
                           for t in skip)]
        res["toc_entries_total"] = len(toc)
        res["toc_entries_excluded"] = len(toc) - len(keep)
        if res["toc_entries_excluded"] != len(skip):
            raise SystemExit(
                f"expected to exclude {len(skip)} TABLE DATA entries, "
                f"matched {res['toc_entries_excluded']}")
        listfile = dump.parent / (dump.name + ".restore.list")
        listfile.write_text("\n".join(keep) + "\n")
        cmd += ["-L", str(listfile)]
    cmd.append(str(dump))
    t0 = time.time()
    r = subprocess.run(cmd, env=env_for(a.dst), capture_output=True,
                       text=True)
    res["restore"] = {"secs": round(time.time() - t0, 1),
                      "returncode": r.returncode,
                      "stderr_tail": r.stderr[-800:]}
    # a failed restore must stop the drill — never fingerprint (or call
    # "ok") an empty or partial database
    ntab = int(psql(a.dst, "SELECT count(*) FROM information_schema."
                           "tables WHERE table_schema='public'"))
    res["restored_table_count"] = ntab
    if r.returncode or ntab < 20:
        res["ok"] = False
        res["failure"] = (f"restore failed (rc={r.returncode}, "
                          f"{ntab} tables restored)")
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(json.dumps(res, indent=2))
        print(json.dumps(res, indent=2))
        return 1
    res["restored_db_size_bytes"] = int(psql(
        a.dst, "SELECT pg_database_size(current_database())"))

    print("fingerprinting restored …", flush=True)
    res["restored_fingerprint"] = fingerprint(a.dst, skip)
    cmp = {}
    for k, v in res["restored_fingerprint"].items():
        cmp[k] = v["value"] == res["source_fingerprint"][k]["value"]
    res["fingerprint_match"] = cmp

    res["excluded_table_dump_check"] = {}
    for t in skip:
        cols = psql(a.src, "SELECT string_agg(column_name, ',' ORDER BY"  # nosec B608  # noqa: S608 — t validated as identifier below
                           " ordinal_position) FROM information_schema."
                           f"columns WHERE table_name='{t}' AND"
                           " table_schema='public'")
        d_md5, d_n = stream_md5_from_dump(dump, t)
        s_md5, s_n = stream_md5_from_db(a.src, f"public.{t}", cols)  # nosec B608  # noqa: S608 — t validated as identifier above
        res["excluded_table_dump_check"][t] = {
            "rows_in_dump": d_n, "rows_in_source": s_n,
            "md5_dump": d_md5, "md5_source": s_md5,
            "match": d_md5 == s_md5 and d_n == s_n}

    if a.verify_cmd:
        print("verify command …", flush=True)
        e = dict(os.environ)
        e["MERIDIAN_PG_DB"] = a.dst
        e["PYTHONPATH"] = str(ROOT)
        t0 = time.time()
        # Operator-supplied --verify-cmd from trusted local CLI only.
        r = subprocess.run(  # nosec B602  # noqa: S602 — operator-supplied local CLI
            a.verify_cmd, shell=True, env=e,
            capture_output=True, text=True, cwd=str(ROOT))
        res["verify"] = {"cmd": a.verify_cmd, "returncode": r.returncode,
                         "secs": round(time.time() - t0, 1),
                         "stdout_tail": r.stdout[-1500:],
                         "stderr_tail": r.stderr[-300:]}

    res["ok"] = (res["dump"]["returncode"] == 0
                 and res["restore"]["returncode"] == 0
                 and all(cmp.values())
                 and all(v["match"] for v in
                         res["excluded_table_dump_check"].values())
                 and (not a.verify_cmd
                      or res["verify"]["returncode"] == 0))
    # clean up only after a PASS: a failed drill must leave the dump and
    # the restored database behind for diagnosis
    if not a.keep and res["ok"]:
        psql("postgres", f"DROP DATABASE {a.dst}")
        shutil.rmtree(dump, ignore_errors=True)
    elif not res["ok"]:
        res["left_for_diagnosis"] = {"database": a.dst, "dump": str(dump)}
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2))
    print(json.dumps({k: res[k] for k in (
        "ok", "dump", "restore", "fingerprint_match",
        "excluded_table_dump_check")}, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
