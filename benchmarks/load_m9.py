#!/usr/bin/env python3
"""Formal HTTP load benchmark for M9 (GEO-0011 §17).

Starts the real services as separate processes exactly as deployed
(`python -m uvicorn meridian.<svc>.server:app`, one worker each), creates
a throw-away API key, then drives fixed-duration closed-loop workloads at
several concurrency levels and records, per (workload, concurrency):

  requests, errors (non-2xx or exception), throughput (req/s),
  latency p50/p95/p99/max (ms, wall clock at the client),
  CPU-seconds and peak RSS of each service process and of PostgreSQL.

Workloads (all through the PUBLIC gateway unless marked direct):
  search        GET /v1/search?q=…         golden-set queries (non-prefix)
  autocomplete  GET /v1/autocomplete?q=…   golden-set prefixes
  reverse       GET /v1/geocode/reverse    points sampled from the index
  search_direct GET :8790/v1/search        same queries, no gateway
  tiles         PMTiles client over HTTP Range via /v1/tiles/<key>/
                archive.pmtiles (header+directory+tile = 1–3 ranges per
                tile), random tiles that exist in the archive

Closed loop: each client issues its next request when the previous one
returns (no coordinated-omission correction; stated in the results).

Usage (env must point at the DB holding the pilot state):
  python benchmarks/load_m9.py --duration 20 --levels 1,8,32 \
      --out benchmarks/results/load_m9.json
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PORTS = {"tile": 8787, "search": 8790, "gateway": 8080}


def pct(v: list[float], p: float) -> float:
    if not v:
        return 0.0
    s = sorted(v)
    return round(s[min(len(s) - 1, max(0, int(round(p / 100 * (len(s) - 1)))))],
                 2)


# ------------------------------------------------------------ processes

def start_service(name: str, module: str, port: int, env: dict) -> subprocess.Popen:
    p = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", module, "--port", str(port),
         "--host", "127.0.0.1", "--log-level", "warning"],
        cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health",
                         timeout=2).status_code == 200:
                return p
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    p.kill()
    raise RuntimeError(f"{name} did not become healthy")


def _proc_cpu_s(pid: int) -> float:
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
    except OSError:
        return 0.0


def _proc_rss_mb(pid: int) -> float:
    status = Path(f"/proc/{pid}/status")
    if status.exists():
        try:
            for line in status.read_text().splitlines():
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
        except OSError:
            return 0.0
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            class PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
            kernel = ctypes.windll.kernel32
            h = kernel.OpenProcess(0x0410, False, pid)
            if not h:
                return 0.0
            c = PMC()
            c.cb = ctypes.sizeof(PMC)
            fn = kernel.K32GetProcessMemoryInfo
            fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC),
                           wintypes.DWORD]
            fn.restype = wintypes.BOOL
            ok = fn(h, ctypes.byref(c), c.cb)
            kernel.CloseHandle(h)
            if ok:
                return c.WorkingSetSize / (1024 * 1024)
        except Exception:
            return 0.0
    return 0.0


def _pg_pids() -> list[int]:
    root = Path("/proc")
    if not root.is_dir():
        return []
    out = []
    for d in root.iterdir():
        if d.name.isdigit():
            try:
                if (d / "comm").read_text().strip() == "postgres":
                    out.append(int(d.name))
            except OSError:
                pass
    return out


def _pss_mb(pid: int) -> float:
    """Proportional set size — shared buffers are counted once across
    backends (summed RSS would double-count them)."""
    try:
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            if line.startswith("Pss:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def _machine_cpu_s():
    """Busy CPU seconds. None when the platform has no /proc/stat."""
    stat = Path("/proc/stat")
    if not stat.exists():
        return None
    try:
        f = stat.read_text().splitlines()[0].split()[1:]
        v = [int(x) for x in f]
        busy = v[0] + v[1] + v[2] + v[5] + v[6]
        return busy / os.sysconf("SC_CLK_TCK")
    except OSError:
        return None


class Sampler(threading.Thread):
    """CPU and memory for the services, the load generator and (derived)
    PostgreSQL + everything else."""

    def __init__(self, pids: dict[str, int]):
        super().__init__(daemon=True)
        self.pids, self.stop_ev = pids, threading.Event()
        self.peak = {k: 0.0 for k in list(pids) + ["postgres_pss"]}
        self.c0 = self._cpu()

    def _cpu(self):
        t = os.times()
        return {"services": {k: _proc_cpu_s(p) for k, p in self.pids.items()},
                "client": t.user + t.system, "machine": _machine_cpu_s(),
                "wall": time.time()}

    def run(self):
        while not self.stop_ev.is_set():
            for k, p in self.pids.items():
                self.peak[k] = max(self.peak[k], _proc_rss_mb(p))
            self.peak["postgres_pss"] = max(
                self.peak["postgres_pss"],
                sum(_pss_mb(p) for p in _pg_pids()))
            time.sleep(0.5)

    def finish(self):
        self.stop_ev.set()
        c1 = self._cpu()
        svc = {k: round(c1["services"][k] - self.c0["services"][k], 2)
               for k in self.pids}
        client = round(c1["client"] - self.c0["client"], 2)
        machine = c1["machine"]
        wall = c1["wall"] - self.c0["wall"]
        if machine is None or self.c0["machine"] is None:
            cpu = {k: 0.0 for k in self.pids}
            cpu.update({"load_generator": 0.0, "postgres_and_other": 0.0,
                        "machine_total": None,
                        "machine_util_pct": None,
                        "note": "host CPU counters unavailable on this platform"})
            return cpu, {k: round(v) for k, v in self.peak.items()}
        machine = round(machine - self.c0["machine"], 2)
        other = round(machine - sum(svc.values()) - client, 2)
        cpu = {**svc, "load_generator": client,
               "postgres_and_other": max(other, 0.0),
               "machine_total": machine,
               "machine_util_pct": round(100 * machine / (wall * os.cpu_count()), 1)}
        return cpu, {k: round(v) for k, v in self.peak.items()}


# ------------------------------------------------------------ workloads

def load_golden():
    rows = [json.loads(line) for line in (ROOT / "benchmarks/golden/search_m9.jsonl")
            .read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if "query" in r]
    return ([r["query"] for r in rows if r["category"] != "prefix"],
            [r["query"] for r in rows if r["category"] == "prefix"])


def sample_points(n=500):
    from meridian.db import connect
    conn = connect()
    rows = conn.execute(
        "SELECT ST_Y(point), ST_X(point) FROM search_documents d JOIN"
        " search_index_generations g USING (generation_id) WHERE"
        " g.status='active' AND point IS NOT NULL ORDER BY"
        " md5(doc_id::text) LIMIT %s", (n,)).fetchall()
    conn.close()
    return rows


class PmtilesHttp:
    """Reads a remote PMTiles archive with HTTP Range requests."""

    def __init__(self, client: httpx.Client, url: str, headers: dict):
        self.c, self.url, self.h = client, url, headers

    def get_bytes(self, offset: int, length: int) -> bytes:
        r = self.c.get(self.url, headers={
            **self.h, "Range": f"bytes={offset}-{offset + length - 1}"})
        if r.status_code not in (200, 206):
            raise RuntimeError(f"range {r.status_code}")
        return r.content


def tile_list(client, url, headers, cap=4000):
    from pmtiles.reader import all_tiles
    out = []
    for (z, x, y), _ in all_tiles(PmtilesHttp(client, url, headers).get_bytes):
        if z >= 5:                      # realistic viewing zooms
            out.append((z, x, y))
        if len(out) >= cap:
            break
    return out


def _ok(resp):
    """True on HTTP 200, else a reason string recorded in error_kinds."""
    return True if resp.status_code == 200 else f"http_{resp.status_code}"


def run_level(make_request, concurrency: int, duration: float):
    lat, errs, lock = [], [0], threading.Lock()
    kinds: dict[str, int] = {}
    stop = time.time() + duration

    def worker(i):
        rnd = random.Random(1000 + i)
        local, e, lk = [], 0, {}
        with httpx.Client(timeout=30) as cl:
            while time.time() < stop:
                t0 = time.perf_counter()
                try:
                    ok = make_request(cl, rnd)
                except Exception as exc:  # noqa: BLE001
                    ok = f"exc_{type(exc).__name__}"
                dt = (time.perf_counter() - t0) * 1000
                if ok is True:
                    local.append(dt)
                else:
                    e += 1
                    key = ok if isinstance(ok, str) else "failed"
                    lk[key] = lk.get(key, 0) + 1
        with lock:
            lat.extend(local)
            errs[0] += e
            for k_, v_ in lk.items():
                kinds[k_] = kinds.get(k_, 0) + v_
    ts = [threading.Thread(target=worker, args=(i,)) for i in range(concurrency)]
    t0 = time.time()
    [t.start() for t in ts]
    [t.join() for t in ts]
    wall = time.time() - t0
    n = len(lat)
    return {"concurrency": concurrency, "requests": n + errs[0],
            "ok": n, "errors": errs[0], "error_kinds": kinds,
            "rps": round(n / wall, 1) if wall else 0,
            "p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95),
            "p99_ms": pct(lat, 99),
            "max_ms": round(max(lat), 1) if lat else 0,
            "mean_ms": round(statistics.mean(lat), 2) if lat else 0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway-port", type=int, default=8800)
    ap.add_argument("--search-port", type=int, default=8790)
    ap.add_argument("--tile-port", type=int, default=8787)
    ap.add_argument("--duration", type=float, default=20)
    ap.add_argument("--levels", default="1,8,32")
    ap.add_argument("--out", default=None)
    ap.add_argument("--skip-tiles", action="store_true")
    ap.add_argument("--allow-non-scratch", action="store_true",
                    help="permit a database whose name does not contain "
                         "'test' (the benchmark creates then revokes an "
                         "all-scope API key and writes usage rows)")
    ap.add_argument("--only", default=None,
                    help="comma-separated workload names to run")
    a = ap.parse_args()
    levels = [int(x) for x in a.levels.split(",")]
    dbname = os.environ.get("MERIDIAN_PG_DB", "meridian")
    if "test" not in dbname.lower() and not a.allow_non_scratch:
        sys.exit(f"refusing: database {dbname!r} is not a scratch database "
                 "(name lacks 'test'); pass --allow-non-scratch to override")

    env = dict(os.environ)
    env.update({
        "PYTHONPATH": str(ROOT),
        "MERIDIAN_TILE_URL": f"http://127.0.0.1:{a.tile_port}",
        "MERIDIAN_SEARCH_URL": f"http://127.0.0.1:{a.search_port}",
        "MERIDIAN_ROUTING_URL": "http://127.0.0.1:1",
        "MERIDIAN_RASTER_URL": "http://127.0.0.1:1",
        "MERIDIAN_ADMIN_TOKEN": "bench-admin"})
    from meridian.db import connect
    from meridian.gateway import auth
    conn = connect()
    key = auth.create_key(conn, actor="load-m9", label="load-m9",
                          scopes=list(auth.SCOPES), environment="dev",
                          rate_limit_rpm=100_000)
    conn.commit()
    conn.close()
    hdr = {"Authorization": f"Bearer {key['api_key']}"}

    procs = {
        "search": start_service("search", "meridian.search.server:app",
                                a.search_port, env),
        "tile": start_service("tile", "meridian.tile.server:app",
                              a.tile_port, env),
        "gateway": start_service("gateway", "meridian.gateway.server:app",
                                 a.gateway_port, env)}
    pids = {k: p.pid for k, p in procs.items()}
    gw = f"http://127.0.0.1:{a.gateway_port}"
    sd = f"http://127.0.0.1:{a.search_port}"
    queries, prefixes = load_golden()
    points = sample_points()
    results = {"config": {
        "duration_s": a.duration, "levels": levels,
        "services": "one uvicorn worker per service (as deployed)",
        "loop": "closed (no coordinated-omission correction)",
        "queries": len(queries), "prefixes": len(prefixes),
        "points": len(points),
        "host": {"cpus": os.cpu_count()}}, "workloads": {}}
    try:
        def search(cl, rnd):
            return _ok(cl.get(gw + "/v1/search", headers=hdr, params={
                "q": rnd.choice(queries), "limit": 10}))

        def autoc(cl, rnd):
            return _ok(cl.get(gw + "/v1/autocomplete", headers=hdr, params={
                "q": rnd.choice(prefixes), "limit": 8}))

        def reverse(cl, rnd):
            lat, lon = rnd.choice(points)
            return _ok(cl.get(gw + "/v1/geocode/reverse", headers=hdr,
                              params={"lat": lat, "lon": lon, "limit": 3}))

        def search_direct(cl, rnd):
            return _ok(cl.get(sd + "/v1/search", params={
                "q": rnd.choice(queries), "limit": 10}))
        wl = {"search": search, "autocomplete": autoc, "reverse": reverse,
              "search_direct": search_direct}

        if not a.skip_tiles:
            ts = httpx.get(gw + "/v1/tiles", headers=hdr, timeout=30).json()
            active = [t for t in ts.get("tilesets", [])
                      if t.get("status") == "active"]
            if active:
                tkey = active[0]["tileset_key"]
                turl = f"{gw}/v1/tiles/{tkey}/archive.pmtiles"
                with httpx.Client(timeout=60) as c0:
                    tiles = tile_list(c0, turl, hdr)
                results["config"]["tileset"] = tkey
                results["config"]["tiles_sampled"] = len(tiles)

                from pmtiles.reader import Reader

                def tile_fetch(cl, rnd):
                    z, x, y = rnd.choice(tiles)
                    rd = Reader(PmtilesHttp(cl, turl, hdr).get_bytes)
                    return True if rd.get(z, x, y) is not None \
                        else "tile_missing"
                wl["tiles"] = tile_fetch
            else:
                results["config"]["tiles"] = "no active tileset — skipped"

        only = set(a.only.split(",")) if a.only else None
        for name, fn in wl.items():
            if only and name not in only:
                continue
            results["workloads"][name] = []
            for c in levels:
                s = Sampler(pids)
                s.start()
                row = run_level(fn, c, a.duration)
                cpu, rss = s.finish()
                row["cpu_s"], row["peak_rss_mb"] = cpu, rss
                results["workloads"][name].append(row)
                print(name, json.dumps({k: row[k] for k in (
                    "concurrency", "rps", "p50_ms", "p95_ms", "p99_ms",
                    "errors", "error_kinds")}), flush=True)
    finally:
        # the key is throw-away: never leave an all-scope credential behind
        try:
            from meridian.db import connect as _c
            _conn = _c()
            auth.revoke_key(_conn, key["key_id"], actor="load-m9")
            _conn.commit()
            _conn.close()
        except Exception as exc:  # noqa: BLE001
            print(f"WARNING: could not revoke load key: {exc}",
                  file=sys.stderr)
        for p in procs.values():
            p.terminate()
        for p in procs.values():
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
