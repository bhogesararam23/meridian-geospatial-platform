"""Immutable, content-addressed local archive (prototype per ADR-0006).

Layout under <root>:
    blobs/sha256/<hh>/<rest-of-hash>   # blob bytes, written atomically, never overwritten
    ledger.jsonl                        # append-only JSONL audit log, hash-chained
    manifests/<acquisition_id>.json     # acquisition manifests

Guarantees:
- Content addressing: blob path derives from SHA-256 of bytes; identical content dedups.
- Atomic writes: temp file + os.replace; partial files never appear as blobs.
- Tamper evidence: every ledger entry chains to the previous entry's hash; get()
  re-hashes on read and verify() walks the whole store.
- No overwrites: existing blobs are left untouched (same content => same path).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import BinaryIO, Iterator

GENESIS = "0" * 64
CHUNK = 1024 * 1024
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _check_safe_id(value: str, what: str) -> str:
    if not isinstance(value, str) or not SAFE_ID_RE.match(value) or ".." in value:
        raise ArchiveError(f"unsafe {what}: {value!r}")
    return value


class ArchiveError(Exception):
    pass


class IntegrityError(ArchiveError):
    pass


class ArchiveStore:
    def __init__(self, root: str | os.PathLike):
        self.root = Path(root)
        self.blobs = self.root / "blobs" / "sha256"
        self.ledger_path = self.root / "ledger.jsonl"
        self.manifests_dir = self.root / "manifests"
        for d in (self.blobs, self.manifests_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.ledger_path.touch(exist_ok=True)

    # ---------- hashing helpers ----------

    @staticmethod
    def _hash_stream(stream: BinaryIO) -> tuple[str, int]:
        h = hashlib.sha256()
        n = 0
        while True:
            chunk = stream.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
            n += len(chunk)
        return h.hexdigest(), n

    def blob_path(self, sha256: str) -> Path:
        if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
            raise ArchiveError(f"invalid sha256: {sha256!r}")
        return self.blobs / sha256[:2] / sha256[2:]

    # ---------- ledger ----------

    def _ledger_tail(self) -> dict | None:
        last = None
        try:
            lines = self.ledger_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return None
        for line in lines:
            if not line.strip():
                continue
            try:
                last = json.loads(line)
            except json.JSONDecodeError:
                continue  # tolerate corrupt lines; verify() reports them
        return last if isinstance(last, dict) else None

    def _append_ledger(self, entry: dict) -> dict:
        # Serialize appends across threads/processes on this host: without a
        # lock two writers can read the same tail and fork the hash chain.
        lock_path = self.root / ".ledger.lock"
        with open(lock_path, "a+b") as lock:
            self._lock_file(lock)
            try:
                prev = self._ledger_tail()
                entry = dict(entry)
                entry["prev_hash"] = prev["entry_hash"] if prev else GENESIS
                entry["ts"] = time.time()
                canonical = json.dumps(entry, sort_keys=True,
                                       separators=(",", ":")).encode()
                entry["entry_hash"] = hashlib.sha256(canonical).hexdigest()
                with open(self.ledger_path, "a", encoding="utf-8",
                          newline="\n") as f:
                    f.write(json.dumps(entry, sort_keys=True) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                return entry
            finally:
                self._unlock_file(lock)

    @staticmethod
    def _lock_file(f) -> None:
        f.seek(0, os.SEEK_END)
        if f.tell() == 0:
            f.write(b"\0")
            f.flush()
        f.seek(0)
        try:
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        except ImportError:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)

    @staticmethod
    def _unlock_file(f) -> None:
        try:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except ImportError:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass

    def ledger_entries(self) -> Iterator[dict]:
        with open(self.ledger_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)

    # ---------- core ops ----------

    def put_file(self, src: str | os.PathLike, *, meta: dict | None = None) -> dict:
        """Ingest a local file. Returns {sha256, size_bytes, deduplicated, path}."""
        src = Path(src)
        if not src.is_file():
            raise ArchiveError(f"not a file: {src}")
        tmp_hash = self.root / f".incoming-{os.getpid()}-{time.time_ns()}"
        h = hashlib.sha256()
        n = 0
        try:
            with open(src, "rb") as fin, open(tmp_hash, "wb") as fout:
                while True:
                    chunk = fin.read(CHUNK)
                    if not chunk:
                        break
                    h.update(chunk)
                    fout.write(chunk)
                    n += len(chunk)
                fout.flush()
                os.fsync(fout.fileno())
        except BaseException:
            tmp_hash.unlink(missing_ok=True)
            raise
        sha = h.hexdigest()
        dest = self.blob_path(sha)
        dedup = dest.exists()
        if dedup:
            # prove existing bytes match before reporting a dedup hit
            if self._hash_file(dest) != sha:
                tmp_hash.unlink(missing_ok=True)
                raise IntegrityError(f"existing blob {sha} fails hash check")
            tmp_hash.unlink(missing_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp_hash, dest)
        entry = self._append_ledger({
            "op": "put",
            "sha256": sha,
            "size_bytes": n,
            "source": str(src),
            "deduplicated": dedup,
            "meta": meta or {},
        })
        return {"sha256": sha, "size_bytes": n, "deduplicated": dedup,
                "path": str(dest), "ledger_entry_hash": entry["entry_hash"]}

    def put_stream(self, stream: BinaryIO, *, meta: dict | None = None) -> dict:
        """Ingest a readable binary stream (e.g. an HTTP response body)."""
        meta = meta or {}
        tmp = self.root / f".incoming-{os.getpid()}-{time.time_ns()}"
        h = hashlib.sha256()
        n = 0
        try:
            with open(tmp, "wb") as fout:
                while True:
                    chunk = stream.read(CHUNK)
                    if not chunk:
                        break
                    h.update(chunk)
                    fout.write(chunk)
                    n += len(chunk)
                fout.flush()
                os.fsync(fout.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        sha = h.hexdigest()
        dest = self.blob_path(sha)
        dedup = dest.exists()
        if dedup:
            if self._hash_file(dest) != sha:
                tmp.unlink(missing_ok=True)
                raise IntegrityError(f"existing blob {sha} fails hash check")
            tmp.unlink(missing_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, dest)
        self._append_ledger({
            "op": "put", "sha256": sha, "size_bytes": n,
            "source": meta.get("source", "<stream>"),
            "deduplicated": dedup, "meta": meta or {},
        })
        return {"sha256": sha, "size_bytes": n, "deduplicated": dedup,
                "path": str(dest)}

    def get(self, sha256: str) -> Path:
        """Return blob path after verifying its content hash (tamper check)."""
        p = self.blob_path(sha256)
        if not p.exists():
            raise ArchiveError(f"blob not found: {sha256}")
        actual = self._hash_file(p)
        if actual != sha256:
            raise IntegrityError(f"blob {sha256} content mismatch (got {actual})")
        return p

    def open_verified(self, sha256: str) -> BinaryIO:
        """Open blob for reading after hashing it (verify-on-open)."""
        p = self.get(sha256)
        return open(p, "rb")

    @staticmethod
    def _hash_file(p: Path) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while True:
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()

    def has(self, sha256: str) -> bool:
        return self.blob_path(sha256).exists()

    def stat(self, sha256: str) -> dict:
        """Return size/path for an on-disk blob without re-hashing.

        Layout parity with Go ``stat_blob`` (acquire ≥0.1.6). Raises
        ``ArchiveError`` when the blob path is absent. Use ``get()`` /
        ``verify()`` when content integrity must be confirmed.
        """
        if not isinstance(sha256, str) or len(sha256) != 64 or any(
                c not in "0123456789abcdef" for c in sha256):
            raise ArchiveError(f"invalid sha256: {sha256!r}")
        p = self.blob_path(sha256)
        if not p.exists():
            raise ArchiveError(f"blob not found: {sha256}")
        return {
            "ok": True,
            "sha256": sha256,
            "size_bytes": p.stat().st_size,
            "path": str(p),
        }

    def list_blobs(self) -> dict:
        """Enumerate on-disk CAS blobs (no re-hash).

        Layout parity with Go ``list_blobs`` (acquire ≥0.1.5): walks
        ``blobs/sha256/<hh>/<rest>``, skips ``.tmp-`` files. Does not
        consult the ledger — use ``verify()`` for chain + digest audit.
        """
        listing = []
        total = 0
        if self.blobs.is_dir():
            for p in sorted(self.blobs.rglob("*")):
                if not p.is_file():
                    continue
                if ".tmp-" in p.name:
                    continue
                parent = p.parent.name
                if len(parent) != 2:
                    continue
                sha = parent + p.name
                if len(sha) != 64 or any(
                        c not in "0123456789abcdef" for c in sha):
                    continue
                size = p.stat().st_size
                listing.append({
                    "sha256": sha, "size_bytes": size, "path": str(p)})
                total += size
        return {
            "ok": True,
            "blob_count": len(listing),
            "size_bytes": total,
            "listing": listing,
            "path": str(self.blobs),
        }

    def verify_blobs(self, shas: list[str]) -> dict:
        """Re-hash a batch of CAS blobs by SHA-256 (no ledger walk).

        Caps at 256 digests per call (parity with Go ``verify_blobs``).
        Returns per-sha results; ``ok`` is true only when every digest matches.
        """
        if not isinstance(shas, list) or not shas:
            raise ArchiveError("shas must be a non-empty list")
        if len(shas) > 256:
            raise ArchiveError("shas exceeds max batch 256")
        results = []
        ok_n = 0
        fail_n = 0
        for raw in shas:
            if not isinstance(raw, str) or len(raw) != 64 or any(
                    c not in "0123456789abcdef" for c in raw):
                results.append({"sha256": raw, "ok": False,
                                "error": "invalid sha256"})
                fail_n += 1
                continue
            p = self.blob_path(raw)
            if not p.exists():
                results.append({"sha256": raw, "ok": False,
                                "error": "blob not found"})
                fail_n += 1
                continue
            try:
                got = self._hash_file(p)
            except OSError as e:
                results.append({"sha256": raw, "ok": False, "error": str(e)})
                fail_n += 1
                continue
            if got != raw:
                results.append({
                    "sha256": raw, "ok": False, "size_bytes": p.stat().st_size,
                    "error": "blob digest mismatch"})
                fail_n += 1
                continue
            results.append({
                "sha256": raw, "ok": True, "size_bytes": p.stat().st_size})
            ok_n += 1
        return {
            "ok": fail_n == 0,
            "verified_count": ok_n,
            "failed_count": fail_n,
            "verify_results": results,
            "path": str(self.root),
        }

    def read_range(self, sha256: str, offset: int = 0,
                   length: int | None = None) -> dict:
        """Partial read of a CAS blob (HTTP Range analogue for local store).

        ``offset`` is zero-based inclusive. ``length`` None means through EOF.
        Does not re-hash the whole object — callers that need integrity should
        ``verify`` / ``verify_blobs`` separately. Raises ``ArchiveError`` on
        invalid digest, missing blob, or out-of-range offset.
        """
        if not isinstance(sha256, str) or len(sha256) != 64 or any(
                c not in "0123456789abcdef" for c in sha256):
            raise ArchiveError(f"invalid sha256: {sha256!r}")
        if not isinstance(offset, int) or offset < 0:
            raise ArchiveError(f"invalid offset: {offset!r}")
        if length is not None and (not isinstance(length, int) or length < 0):
            raise ArchiveError(f"invalid length: {length!r}")
        p = self.blob_path(sha256)
        if not p.exists():
            raise ArchiveError(f"blob not found: {sha256}")
        size = p.stat().st_size
        if offset > size:
            raise ArchiveError(
                f"offset {offset} beyond size {size} for {sha256}")
        end = size if length is None else min(size, offset + length)
        with open(p, "rb") as f:
            f.seek(offset)
            data = f.read(end - offset)
        return {
            "ok": True,
            "sha256": sha256,
            "offset": offset,
            "length": len(data),
            "size_bytes": size,
            "data": data,
            "complete": offset == 0 and end == size,
        }

    def integrity_audit(self, *, sample_limit: int = 32) -> dict:
        """Combine inventory with a capped random-ish digest sample.

        Walks ledger↔disk inventory, then re-hashes up to ``sample_limit``
        referenced blobs (sorted order for determinism). Reports missing,
        unreferenced, tmp leftovers, and sample digest failures without
        deleting anything.
        """
        inv = self.inventory()
        if not inv.get("ok") and inv.get("error"):
            return {
                "ok": False,
                "error": inv["error"],
                "inventory": inv,
                "sample_verify": None,
            }
        referenced = []
        try:
            for e in self.ledger_entries():
                if e.get("op") in ("put", "acquire") and e.get("sha256"):
                    sha = e["sha256"]
                    if isinstance(sha, str) and len(sha) == 64:
                        referenced.append(sha)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            referenced = []
        # Deterministic sample: sorted unique, first N
        sample = sorted(set(referenced))[: max(0, int(sample_limit))]
        sample_rep = None
        if sample:
            sample_rep = self.verify_blobs(sample)
        stale = self.incoming_staleness_report(grace_s=3600.0)
        ok = (
            inv.get("missing_count", 0) == 0
            and inv.get("tmp_leftover_count", 0) == 0
            and inv.get("incoming_leftover_count", 0) == 0
            and stale.get("stale_count", 0) == 0
            and (sample_rep is None or sample_rep.get("ok"))
        )
        return {
            "ok": ok,
            "inventory": {
                "missing_count": inv.get("missing_count"),
                "unreferenced_count": inv.get("unreferenced_count"),
                "tmp_leftover_count": inv.get("tmp_leftover_count"),
                "incoming_leftover_count": inv.get("incoming_leftover_count"),
                "referenced_count": inv.get("referenced_count"),
                "missing": inv.get("missing"),
                "unreferenced": inv.get("unreferenced"),
            },
            "incoming_staleness": {
                "grace_s": stale.get("grace_s"),
                "candidate_count": stale.get("candidate_count"),
                "stale_count": stale.get("stale_count"),
                "fresh_count": stale.get("fresh_count"),
            },
            "sample_limit": sample_limit,
            "sample_verify": sample_rep,
            "path": str(self.root),
        }

    def inventory(self) -> dict:
        """Fast ledger↔disk inventory without re-hashing blob contents.

        Classifies SHA-256 ids from ``put``/``acquire`` ledger ops vs
        on-disk ``list_blobs``:

        - ``referenced`` — in ledger and present on disk
        - ``missing`` — in ledger but absent on disk
        - ``unreferenced`` — on disk but not in ledger (crash leftovers)
        - ``tmp_leftovers`` — ``.tmp-`` under blobs/ and ``.incoming-``
          crash temps under the archive root (interrupted puts)

        Does **not** verify digests or ledger chain integrity — use
        ``verify()`` for that. Intended for large archives where a full
        re-hash is expensive.
        """
        referenced: set[str] = set()
        try:
            for e in self.ledger_entries():
                if e.get("op") in ("put", "acquire") and e.get("sha256"):
                    sha = e["sha256"]
                    if isinstance(sha, str) and len(sha) == 64:
                        referenced.add(sha)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as ex:
            return {
                "ok": False,
                "error": f"ledger unreadable: {ex}",
                "referenced": [],
                "missing": [],
                "unreferenced": [],
                "tmp_leftovers": [],
                "incoming_leftovers": [],
            }

        on_disk: set[str] = set()
        listing = self.list_blobs()
        for row in listing.get("listing") or []:
            on_disk.add(row["sha256"])

        tmp_leftovers: list[str] = []
        if self.blobs.is_dir():
            for p in self.blobs.rglob("*"):
                if p.is_file() and ".tmp-" in p.name:
                    tmp_leftovers.append(str(p))

        incoming_leftovers: list[str] = []
        if self.root.is_dir():
            for p in self.root.iterdir():
                if p.is_file() and p.name.startswith(".incoming-"):
                    incoming_leftovers.append(str(p))

        missing = sorted(referenced - on_disk)
        unreferenced = sorted(on_disk - referenced)
        present = sorted(referenced & on_disk)
        ok = (not missing and not unreferenced and not tmp_leftovers
              and not incoming_leftovers)
        return {
            "ok": ok,
            "ledger_blob_count": len(referenced),
            "disk_blob_count": len(on_disk),
            "referenced_count": len(present),
            "missing_count": len(missing),
            "unreferenced_count": len(unreferenced),
            "tmp_leftover_count": len(tmp_leftovers),
            "incoming_leftover_count": len(incoming_leftovers),
            "missing": missing,
            "unreferenced": unreferenced,
            "tmp_leftovers": sorted(tmp_leftovers),
            "incoming_leftovers": sorted(incoming_leftovers),
            "path": str(self.root),
        }

    def gc_unreferenced(
            self,
            *,
            dry_run: bool = True,
            protect_sha256: set[str] | frozenset[str] | None = None,
            min_age_s: float = 3600.0,
    ) -> dict:
        """Reference-safe garbage collection of unreferenced CAS blobs.

        Candidates are blobs present on disk but absent from the put/acquire
        ledger (``inventory()['unreferenced']``), minus any ``protect_sha256``
        set (active tilesets, routing packages, in-flight workflows).

        Safety:
        - Default ``dry_run=True`` (list only).
        - Never deletes ledger-referenced digests.
        - Never deletes ``.tmp-`` files here (use ``purge_tmp``).
        - Skips blobs newer than ``min_age_s`` (grace for in-progress puts).
        - Does not touch manifests or the ledger file.
        """
        inv = self.inventory()
        if inv.get("error"):
            return {
                "ok": False,
                "dry_run": dry_run,
                "error": inv["error"],
                "candidates": [],
                "deleted": [],
                "protected_skipped": [],
                "too_young": [],
            }
        protect = {s.lower() for s in (protect_sha256 or set()) if isinstance(s, str)}
        now = time.time()
        candidates: list[dict] = []
        protected_skipped: list[str] = []
        too_young: list[str] = []
        deleted: list[str] = []
        errors: list[dict] = []

        for sha in inv.get("unreferenced") or []:
            if sha.lower() in protect:
                protected_skipped.append(sha)
                continue
            path = self.blob_path(sha)
            if not path.is_file():
                continue
            age = now - path.stat().st_mtime
            if age < min_age_s:
                too_young.append(sha)
                continue
            candidates.append({
                "sha256": sha,
                "size_bytes": path.stat().st_size,
                "age_s": round(age, 3),
                "path": str(path),
            })
            if dry_run:
                continue
            try:
                path.unlink()
                deleted.append(sha)
            except OSError as e:
                errors.append({"sha256": sha, "error": str(e)})

        return {
            "ok": len(errors) == 0,
            "dry_run": dry_run,
            "min_age_s": min_age_s,
            "candidate_count": len(candidates),
            "deleted_count": len(deleted),
            "protected_skipped_count": len(protected_skipped),
            "too_young_count": len(too_young),
            "candidates": candidates,
            "deleted": deleted,
            "protected_skipped": protected_skipped,
            "too_young": too_young,
            "errors": errors,
            "path": str(self.root),
        }

    def purge_tmp(self, *, dry_run: bool = False) -> dict:
        """Remove crash leftover temps (``.tmp-`` blobs + ``.incoming-``).

        Deletes:
        - files under ``blobs/`` whose names contain ``.tmp-``
        - files directly under the archive root named ``.incoming-*``
          (interrupted ``put`` / ``put_stream`` temps)

        Never touches completed CAS objects or the ledger.
        ``dry_run`` lists candidates without deleting.
        """
        found: list[str] = []
        removed: list[str] = []
        errors: list[dict] = []
        candidates: list = []
        if self.blobs.is_dir():
            for p in sorted(self.blobs.rglob("*")):
                if p.is_file() and ".tmp-" in p.name:
                    candidates.append(p)
        if self.root.is_dir():
            for p in sorted(self.root.iterdir()):
                if p.is_file() and p.name.startswith(".incoming-"):
                    candidates.append(p)
        for p in candidates:
            found.append(str(p))
            if dry_run:
                continue
            try:
                p.unlink()
                removed.append(str(p))
            except OSError as e:
                errors.append({"path": str(p), "error": str(e)})
        return {
            "ok": len(errors) == 0,
            "dry_run": dry_run,
            "tmp_found": len(found),
            "tmp_removed": len(removed),
            "found": found,
            "removed": removed,
            "errors": errors,
            "path": str(self.root),
        }

    def incoming_staleness_report(
            self, *, grace_s: float = 3600.0, now: float | None = None,
    ) -> dict:
        """Age report for interrupted ``.incoming-*`` / ``.tmp-`` leftovers.

        Does **not** delete. Entries older than ``grace_s`` are marked
        ``stale`` so ops can decide on ``purge_tmp``. Protects in-progress
        writes within the grace window.
        """
        import time as _time
        if grace_s < 0:
            raise ValueError("grace_s must be >= 0")
        t0 = float(now if now is not None else _time.time())
        rows: list[dict] = []
        candidates: list = []
        if self.blobs.is_dir():
            for p in sorted(self.blobs.rglob("*")):
                if p.is_file() and ".tmp-" in p.name:
                    candidates.append(p)
        if self.root.is_dir():
            for p in sorted(self.root.iterdir()):
                if p.is_file() and p.name.startswith(".incoming-"):
                    candidates.append(p)
        stale = 0
        fresh = 0
        for p in candidates:
            try:
                mtime = p.stat().st_mtime
                size = p.stat().st_size
            except OSError as e:
                rows.append({
                    "path": str(p), "error": str(e), "stale": None,
                })
                continue
            age = max(0.0, t0 - float(mtime))
            is_stale = age > float(grace_s)
            if is_stale:
                stale += 1
            else:
                fresh += 1
            rows.append({
                "path": str(p),
                "size_bytes": int(size),
                "mtime": mtime,
                "age_s": round(age, 3),
                "stale": is_stale,
                "kind": (
                    "incoming" if p.name.startswith(".incoming-") else "tmp"
                ),
            })
        return {
            "ok": True,
            "grace_s": float(grace_s),
            "candidate_count": len(rows),
            "stale_count": stale,
            "fresh_count": fresh,
            "candidates": rows,
            "path": str(self.root),
            "note": (
                "Staleness report only — call purge_tmp to remove; "
                "never deletes referenced CAS objects."
            ),
        }

    def acknowledge_external_blob(
            self, sha256: str, *, size_bytes: int | None = None,
            source: str = "<external>", meta: dict | None = None,
            op: str = "acquire") -> dict:
        """Record a blob written by an external worker (e.g. Go acquire).

        Verifies on-disk bytes match ``sha256`` before appending the ledger.
        Does not rewrite the blob. Raises ``ArchiveError`` / ``IntegrityError``
        if the path is missing or the digest mismatches.
        """
        dest = self.blob_path(sha256)
        if not dest.exists():
            raise ArchiveError(f"external blob missing: {sha256}")
        actual = self._hash_file(dest)
        if actual != sha256:
            raise IntegrityError(
                f"external blob {sha256} content mismatch (got {actual})")
        n = dest.stat().st_size
        if size_bytes is not None and int(size_bytes) != n:
            raise IntegrityError(
                f"external blob {sha256} size mismatch "
                f"(claimed {size_bytes}, on disk {n})")
        entry = self._append_ledger({
            "op": op,
            "sha256": sha256,
            "size_bytes": n,
            "source": source,
            "deduplicated": False,
            "meta": meta or {},
        })
        return {"sha256": sha256, "size_bytes": n, "path": str(dest),
                "ledger_entry_hash": entry["entry_hash"]}

    # ---------- manifests ----------

    def write_manifest(self, acquisition_id: str, manifest: dict) -> Path:
        _check_safe_id(acquisition_id, "acquisition_id")
        p = self.manifests_dir / f"{acquisition_id}.json"
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, p)
        ledger_row = {"op": "manifest", "acquisition_id": acquisition_id,
                      "sha256": manifest.get("blob_sha256")}
        if manifest.get("rights_card_sha256"):
            ledger_row["acquisition_card_sha256"] = manifest["rights_card_sha256"]
        self._append_ledger(ledger_row)
        return p

    def read_manifest(self, acquisition_id: str) -> dict:
        _check_safe_id(acquisition_id, "acquisition_id")
        p = self.manifests_dir / f"{acquisition_id}.json"
        if not p.exists():
            raise ArchiveError(f"manifest not found: {acquisition_id}")
        return json.loads(p.read_text(encoding="utf-8"))

    # ---------- verification ----------

    def verify(self) -> dict:
        """Full-store audit: ledger chain integrity + every blob hash. Returns report."""
        errors = []
        prev = GENESIS
        n_entries = 0
        seen_blobs = {}
        try:
            raw_lines = self.ledger_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as e:
            return {"entries": 0, "blobs_checked": 0,
                    "errors": [f"ledger unreadable: {e}"], "ok": False}
        for lineno, line in enumerate(raw_lines, 1):
            if not line.strip():
                continue
            n_entries += 1
            try:
                e = json.loads(line)
            except json.JSONDecodeError as ex:
                errors.append(f"ledger line {lineno} is not valid JSON: {ex}")
                continue
            if not isinstance(e, dict):
                errors.append(f"ledger line {lineno} is not an object")
                continue
            if e.get("prev_hash") != prev:
                errors.append(f"ledger chain break at entry {lineno}")
            body = {k: v for k, v in e.items() if k != "entry_hash"}
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            if hashlib.sha256(canonical).hexdigest() != e.get("entry_hash"):
                errors.append(f"ledger entry {lineno} hash mismatch")
            prev = e.get("entry_hash", prev)
            if e.get("op") in ("put", "acquire") and e.get("sha256"):
                seen_blobs.setdefault(e["sha256"], e.get("size_bytes"))
        n_blobs = 0
        for sha in seen_blobs:
            p = self.blob_path(sha)
            if not p.exists():
                errors.append(f"missing blob {sha}")
                continue
            n_blobs += 1
            if self._hash_file(p) != sha:
                errors.append(f"blob content mismatch {sha}")
        # blobs on disk not referenced by ledger (e.g. crashed ingest leftovers)
        for p in self.blobs.rglob("*"):
            if p.is_file() and p.name != "":
                rel = p.relative_to(self.blobs).as_posix()
                sha = rel.replace("/", "")
                if sha not in seen_blobs:
                    errors.append(f"unreferenced blob on disk: {rel}")
        return {"entries": n_entries, "blobs_checked": n_blobs,
                "errors": errors, "ok": not errors}
