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
import time
from pathlib import Path
from typing import BinaryIO, Iterator

GENESIS = "0" * 64
CHUNK = 1024 * 1024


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
        with open(self.ledger_path, "rb") as f:
            for line in f:
                line = line.strip()
                if line:
                    last = json.loads(line)
        return last

    def _append_ledger(self, entry: dict) -> dict:
        prev = self._ledger_tail()
        entry = dict(entry)
        entry["prev_hash"] = prev["entry_hash"] if prev else GENESIS
        entry["ts"] = time.time()
        canonical = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()
        entry["entry_hash"] = hashlib.sha256(canonical).hexdigest()
        with open(self.ledger_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return entry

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
        sha = h.hexdigest()
        dest = self.blob_path(sha)
        dedup = dest.exists()
        if not dedup:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp_hash, dest)
        else:
            tmp_hash.unlink(missing_ok=True)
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
        sha = h.hexdigest()
        dest = self.blob_path(sha)
        dedup = dest.exists()
        if not dedup:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, dest)
        else:
            tmp.unlink(missing_ok=True)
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

    # ---------- manifests ----------

    def write_manifest(self, acquisition_id: str, manifest: dict) -> Path:
        if not acquisition_id or "/" in acquisition_id or "\\" in acquisition_id or ".." in acquisition_id:
            raise ArchiveError(f"unsafe acquisition_id: {acquisition_id!r}")
        p = self.manifests_dir / f"{acquisition_id}.json"
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, p)
        self._append_ledger({"op": "manifest", "acquisition_id": acquisition_id,
                             "sha256": manifest.get("blob_sha256")})
        return p

    def read_manifest(self, acquisition_id: str) -> dict:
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
        for e in self.ledger_entries():
            n_entries += 1
            if e.get("prev_hash") != prev:
                errors.append(f"ledger chain break at entry {n_entries}")
            body = {k: v for k, v in e.items() if k != "entry_hash"}
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            if hashlib.sha256(canonical).hexdigest() != e.get("entry_hash"):
                errors.append(f"ledger entry {n_entries} hash mismatch")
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
