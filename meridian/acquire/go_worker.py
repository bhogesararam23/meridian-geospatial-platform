"""Optional Go acquire worker bridge (opt-in integration).

Python retains policy. When ``MERIDIAN_ACQUIRE_BIN`` points at the
``meridian-acquire`` binary **and** ``MERIDIAN_ACQUIRE_USE_GO`` is truthy,
``engine.acquire`` may publish file:// or https:// tickets through Go into
the same ``ArchiveStore`` blob layout. Default remains pure Python.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlparse


def acquire_bin() -> str | None:
    raw = os.environ.get("MERIDIAN_ACQUIRE_BIN", "").strip()
    if raw and Path(raw).is_file():
        return raw
    return None


def use_go_acquire() -> bool:
    """True only when both the binary and explicit opt-in flag are set."""
    flag = os.environ.get("MERIDIAN_ACQUIRE_USE_GO", "").strip().lower()
    if flag not in ("1", "true", "yes", "on"):
        return False
    return acquire_bin() is not None


def probe_health() -> dict | None:
    """Call ``meridian-acquire version`` when the binary is configured.

    Returns parsed JSON or None if the binary is unset/unusable.
    """
    bin_path = acquire_bin()
    if not bin_path:
        return None
    try:
        out = subprocess.check_output(  # noqa: S603 — argv list, no shell; binary path from MERIDIAN_ACQUIRE_BIN env config
            [bin_path, "version"], stderr=subprocess.PIPE, text=True, timeout=5)
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def _run_ticket(ticket: dict, *, require_ok: bool = True) -> dict:
    bin_path = acquire_bin()
    if not bin_path:
        raise RuntimeError("MERIDIAN_ACQUIRE_BIN not set or missing")
    # meridian-acquire exits 1 on ticket failure but still emits JSON on stdout.
    proc = subprocess.run(  # noqa: S603 — argv list, no shell; binary path from env config, ticket JSON on stdin
        [bin_path], input=json.dumps(ticket).encode(),
        capture_output=True)
    if not proc.stdout:
        err = (proc.stderr or b"").decode("utf-8", "replace")[:500]
        raise RuntimeError(err or f"go acquire exited {proc.returncode} with empty stdout")
    try:
        res = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"go acquire returned non-JSON: {e}") from e
    if require_ok and not res.get("ok"):
        raise RuntimeError(res.get("error") or "go acquire failed")
    return res


def publish_local_file(*, dataset_id: str, source_path: str,
                       archive_root: str,
                       fetcher: str = "meridian/acquire/go_worker",
                       ) -> dict:
    """Run a local-file ticket through the Go worker. Raises on failure."""
    return _run_ticket({
        "ticket_version": 1,
        "dataset_id": dataset_id,
        "source_path": source_path,
        "archive_root": archive_root,
        "fetcher": fetcher,
    })


def publish_https(*, dataset_id: str, url: str, archive_root: str,
                  max_bytes: int = 0, timeout_s: float = 120.0,
                  fetcher: str = "meridian/acquire/go_worker",
                  partial_path: str | None = None,
                  ) -> dict:
    """Run an HTTPS ticket through the Go worker. Policy must already pass.

    ``partial_path`` (optional) resumes via HTTP Range into that file
    (meridian-acquire ≥ 0.1.2).
    """
    if not url.startswith("https://"):
        raise ValueError("go worker HTTPS path requires https:// URL")
    ticket = {
        "ticket_version": 1,
        "dataset_id": dataset_id,
        "url": url,
        "archive_root": archive_root,
        "fetcher": fetcher,
        "timeout_s": timeout_s,
    }
    if max_bytes > 0:
        ticket["max_bytes"] = int(max_bytes)
    if partial_path:
        ticket["partial_path"] = str(partial_path)
    return _run_ticket(ticket)


def check_url(*, url: str, dataset_id: str = "",
              fetcher: str = "meridian/acquire/go_worker") -> dict:
    """SSRF resolve-only ticket (no download). Raises on refusal."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "check_url",
        "dataset_id": dataset_id,
        "url": url,
        "fetcher": fetcher,
    })


def hash_file(*, source_path: str, dataset_id: str = "",
              fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Digest a local file without publishing into the archive."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "hash_file",
        "dataset_id": dataset_id,
        "source_path": source_path,
        "fetcher": fetcher,
    })


def head_url(*, url: str, dataset_id: str = "",
             timeout_s: float = 30.0,
             fetcher: str = "meridian/acquire/go_worker") -> dict:
    """HTTPS HEAD after SSRF pin — Content-Length / Accept-Ranges for resume."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "head_url",
        "dataset_id": dataset_id,
        "url": url,
        "fetcher": fetcher,
        "timeout_s": timeout_s,
    })


def verify_blob(*, archive_root: str, expected_sha: str,
                dataset_id: str = "",
                fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Re-hash a CAS blob and confirm path + digest agree (meridian-acquire ≥ 0.1.4)."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "verify_blob",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "expected_sha": expected_sha,
        "fetcher": fetcher,
    })


def list_blobs(*, archive_root: str, dataset_id: str = "",
               fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Enumerate CAS blobs under archive_root (meridian-acquire ≥ 0.1.5)."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "list_blobs",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "fetcher": fetcher,
    })


def stat_blob(*, archive_root: str, expected_sha: str,
              dataset_id: str = "",
              fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Stat a CAS blob path without re-hashing (meridian-acquire ≥ 0.1.6)."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "stat_blob",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "expected_sha": expected_sha,
        "fetcher": fetcher,
    })


def verify_blobs(*, archive_root: str, expected_shas: list[str],
                 dataset_id: str = "",
                 fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Batch re-hash CAS blobs (meridian-acquire ≥ 0.1.8).

    Returns the report even when some digests fail (``ok`` may be false).
    """
    res = _run_ticket({
        "ticket_version": 1,
        "op": "verify_blobs",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "expected_shas": list(expected_shas),
        "fetcher": fetcher,
    }, require_ok=False)
    if res.get("error") and "verify_results" not in res:
        raise RuntimeError(res["error"])
    return res


def has_blob(*, archive_root: str, expected_sha: str,
             dataset_id: str = "",
             fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Existence check without re-hash (meridian-acquire ≥ 0.1.9).

    Returns ``ok`` true with ``exists`` bool — missing blobs are not errors.
    """
    return _run_ticket({
        "ticket_version": 1,
        "op": "has_blob",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "expected_sha": expected_sha,
        "fetcher": fetcher,
    })


def purge_tmp(*, archive_root: str, dry_run: bool = False,
              dataset_id: str = "",
              fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Remove ``.tmp-`` crash leftovers (meridian-acquire ≥ 0.1.10)."""
    return _run_ticket({
        "ticket_version": 1,
        "op": "purge_tmp",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "dry_run": bool(dry_run),
        "fetcher": fetcher,
    })


def inventory_blobs(*, archive_root: str, dataset_id: str = "",
                    fetcher: str = "meridian/acquire/go_worker") -> dict:
    """Fast ledger↔disk inventory without re-hash (meridian-acquire ≥ 0.1.7).

    ``ok`` may be false when missing/unreferenced/tmp leftovers exist; that
    is a successful inventory report, not a transport failure.
    """
    res = _run_ticket({
        "ticket_version": 1,
        "op": "inventory_blobs",
        "dataset_id": dataset_id,
        "archive_root": archive_root,
        "fetcher": fetcher,
    }, require_ok=False)
    if res.get("error") and "ledger_blob_count" not in res:
        raise RuntimeError(res["error"])
    return res


def list_zip_members(*, source_path: str, dataset_id: str = "",
                     fetcher: str = "meridian/acquire/go_worker") -> dict:
    """List ZIP central-directory members for extract planning (≥ 0.1.19).

    Does not extract. Policy authorization remains in Python acquire.
    Pair with Go worker ≥0.1.20 for drain-reject cancelled metrics;
    ≥0.1.21 exposes ``rate_limited`` in worker metrics snapshots.
    """
    return _run_ticket({
        "ticket_version": 1,
        "op": "list_zip_members",
        "dataset_id": dataset_id,
        "source_path": source_path,
        "fetcher": fetcher,
    })


def file_url_to_path(url: str) -> str:
    """Convert a validated file:// URL to a filesystem path."""
    parsed = urlparse(url)
    if parsed.scheme != "file":
        raise ValueError(f"not a file URL: {url!r}")
    path = unquote(parsed.path)
    # Windows: file:///C:/x → /C:/x
    if os.name == "nt" and path.startswith("/") and len(path) >= 3 and path[2] == ":":
        path = path[1:]
    return path


def run_worker_batch(tickets: list[dict], *, concurrency: int = 4,
                     timeout_s: float = 120.0,
                     include_metrics: bool = False,
                     lease_dir: str | Path | None = None,
                     lease_owner: str | None = None,
                     lease_ttl_s: float = 300.0,
                     rate_per_sec: float | None = None,
                     rate_table: dict | str | Path | None = None,
                     end_control: str = "quit") -> list[dict]:
    """Run tickets through ``meridian-acquire worker`` (NDJSON; ≥ 0.1.13).

    Tickets may include ``idempotency_key`` (worker process cache). When
    ``lease_dir`` is set, each ticket with an ``idempotency_key`` (or
    ``url``) attempts a multi-process file lease before enqueue; busy
    tickets are skipped with ``status=lease_busy``. ``rate_per_sec``
    (``≥ 0.1.15``) enables a uniform Go token bucket. ``rate_table``
    (``≥ 0.1.16``) prefers a policy JSON table (dict or path); written
    to a temp file when a dict is passed. ``end_control`` is ``quit``
    (default) or ``drain`` (``≥ 0.1.18``, emits draining metrics).
    Returns result objects in completion order (not input order).
    Metrics/control lines are omitted unless ``include_metrics``. Raises
    if the binary is unset or the worker exits without a ready banner.
    """
    ctrl = (end_control or "quit").strip().lower()
    if ctrl not in ("quit", "exit", "drain"):
        raise ValueError(f"end_control must be quit|exit|drain, got {end_control!r}")
    owner = lease_owner or f"go_worker-{os.getpid()}"
    lease_mgr = None
    held: list[str] = []
    skipped: list[dict] = []
    runnable: list[dict] = []
    if lease_dir is not None:
        from meridian.acquire.leases import FileLeaseManager
        lease_mgr = FileLeaseManager(lease_dir, default_ttl_s=lease_ttl_s)
        for t in tickets:
            key = str(t.get("idempotency_key") or t.get("url") or "")
            if not key:
                runnable.append(t)
                continue
            acq = lease_mgr.try_acquire(key, owner, ttl_s=lease_ttl_s)
            if acq.get("ok"):
                held.append(key)
                runnable.append(t)
            else:
                skipped.append({
                    "ok": False,
                    "status": "lease_busy",
                    "idempotency_key": key,
                    "holder": acq.get("holder"),
                })
    else:
        runnable = list(tickets)
    try:
        if not runnable:
            return skipped
        bin_path = acquire_bin()
        if not bin_path:
            raise RuntimeError("MERIDIAN_ACQUIRE_BIN not set or missing")
        body = "".join(json.dumps(t, separators=(",", ":")) + "\n" for t in runnable)
        body += ctrl + "\n"
        cmd = [bin_path, "worker", "--concurrency", str(max(1, int(concurrency)))]
        tmp_rate = None
        if rate_table is not None:
            from meridian.acquire import rate_policy
            if isinstance(rate_table, (str, Path)):
                cmd.extend(["--rate-table", str(rate_table)])
            else:
                import tempfile
                fd, tmp_rate = tempfile.mkstemp(suffix=".rate.json")
                os.close(fd)
                rate_policy.write_rate_table(rate_table, tmp_rate)
                cmd.extend(["--rate-table", tmp_rate])
        elif rate_per_sec is not None and float(rate_per_sec) > 0:
            cmd.extend(["--rate-per-sec", str(float(rate_per_sec))])
        try:
            proc = subprocess.run(  # noqa: S603 — argv list, no shell; binary path from env config
                cmd,
                input=body.encode(),
                capture_output=True,
                timeout=timeout_s)
        finally:
            if tmp_rate:
                try:
                    os.unlink(tmp_rate)
                except OSError:
                    pass
        if not proc.stdout:
            err = (proc.stderr or b"").decode("utf-8", "replace")[:500]
            raise RuntimeError(err or f"go worker exited {proc.returncode} empty")
        lines = [ln for ln in proc.stdout.decode("utf-8", "replace").splitlines()
                 if ln.strip()]
        if not lines:
            raise RuntimeError("go worker produced no lines")
        ready = json.loads(lines[0])
        if ready.get("mode") != "worker":
            raise RuntimeError(f"unexpected worker banner: {ready}")
        results = list(skipped)
        for ln in lines[1:]:
            obj = json.loads(ln)
            if obj.get("mode") == "metrics" and not include_metrics:
                continue
            results.append(obj)
        return results
    finally:
        if lease_mgr is not None:
            for key in held:
                lease_mgr.release(key, owner)

