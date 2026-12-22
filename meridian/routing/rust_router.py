"""Optional bridge to ``meridian-geo edge-route-bin-server`` (PROPOSED wire).

Python remains the production offline router. When ``MERIDIAN_GEO_BIN`` and
``MERIDIAN_RUST_ROUTER=1`` are set, callers can open a keep-alive process
against an ``.mrgbin`` and issue edge-fraction queries. Default: unused.

Optional edge-fraction ALT: set ``MERIDIAN_RUST_ROUTER_ALT=1`` (and optionally
``MERIDIAN_RUST_ROUTER_LANDMARKS``, default 8). Preprocess happens at server
start; queries use ``algorithm=alt`` for Shortest only.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def geo_bin() -> str | None:
    raw = os.environ.get("MERIDIAN_GEO_BIN", "").strip()
    if raw and Path(raw).is_file():
        return raw
    root = Path(__file__).resolve().parents[2]
    for p in (
        root / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        root / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return str(p)
    return None


def rust_router_enabled() -> bool:
    flag = os.environ.get("MERIDIAN_RUST_ROUTER", "").strip().lower()
    return flag in ("1", "true", "yes", "on") and geo_bin() is not None


def rust_router_alt_enabled() -> bool:
    flag = os.environ.get("MERIDIAN_RUST_ROUTER_ALT", "").strip().lower()
    return flag in ("1", "true", "yes", "on")


def rust_router_landmarks() -> int:
    raw = os.environ.get("MERIDIAN_RUST_ROUTER_LANDMARKS", "").strip()
    if not raw:
        return 8
    try:
        n = int(raw)
    except ValueError:
        return 8
    return max(0, n)


class MrgbinRouter:
    """Keep-alive client for ``edge-route-bin-server``."""

    def __init__(self, graph_path: str | os.PathLike, *, bin_path: str | None = None,
                 restrictions_path: str | os.PathLike | None = None,
                 nodes_path: str | os.PathLike | None = None,
                 landmarks: int | None = None,
                 landmark_seed: int = 0,
                 prefer_alt: bool | None = None,
                 alt_table_path: str | os.PathLike | None = None):
        self.graph_path = str(graph_path)
        self.bin_path = bin_path or geo_bin()
        if not self.bin_path:
            raise RuntimeError("MERIDIAN_GEO_BIN / meridian-geo missing")
        if not Path(self.graph_path).is_file():
            raise FileNotFoundError(self.graph_path)
        if alt_table_path is None:
            env_alt = os.environ.get("MERIDIAN_RUST_ALT_TABLE", "").strip()
            if env_alt:
                alt_table_path = env_alt
        if alt_table_path is None:
            # Auto-discover write-alt-mrgbin sidecar next to the graph.
            acand = Path(self.graph_path).with_suffix(".mralt")
            if not acand.is_file():
                # Also accept graph.mrgbin.mralt (parallel to .restrictions.json).
                acand = Path(self.graph_path).with_suffix(
                    Path(self.graph_path).suffix + ".mralt")
            if acand.is_file():
                alt_table_path = acand
        if landmarks is None:
            landmarks = (
                0 if alt_table_path
                else (rust_router_landmarks() if rust_router_alt_enabled() else 0)
            )
        if prefer_alt is None:
            prefer_alt = rust_router_alt_enabled() or bool(alt_table_path)
        self.prefer_alt = bool(prefer_alt)
        # Auto-discover export_mrgbin sidecars
        side = restrictions_path
        if side is None:
            cand = Path(self.graph_path).with_suffix(
                Path(self.graph_path).suffix + ".restrictions.json")
            if cand.is_file():
                side = cand
        nodes = nodes_path
        if nodes is None:
            ncand = Path(self.graph_path).with_suffix(
                Path(self.graph_path).suffix + ".nodes.json")
            if ncand.is_file():
                nodes = ncand
        cmd = [self.bin_path, "edge-route-bin-server", "--graph", self.graph_path]
        if side is not None:
            side = str(side)
            if not Path(side).is_file():
                raise FileNotFoundError(side)
            cmd.extend(["--restrictions", side])
        if nodes is not None:
            nodes = str(nodes)
            if not Path(nodes).is_file():
                raise FileNotFoundError(nodes)
            cmd.extend(["--nodes", nodes])
        if alt_table_path is not None:
            alt_table_path = str(alt_table_path)
            if not Path(alt_table_path).is_file():
                raise FileNotFoundError(alt_table_path)
            cmd.extend(["--alt-table", alt_table_path])
        elif landmarks and landmarks > 0:
            cmd.extend(["--landmarks", str(int(landmarks)),
                        "--landmark-seed", str(int(landmark_seed))])
        self.restrictions_path = side
        self.nodes_path = nodes
        self.alt_table_path = alt_table_path
        self._proc = subprocess.Popen(  # noqa: S603 — argv list, no shell; binary resolved from repo target dirs
            cmd,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1)
        assert self._proc.stdout is not None
        try:
            line = self._proc.stdout.readline()
            if not line:
                err = ""
                if self._proc.stderr is not None:
                    err = self._proc.stderr.read() or ""
                self.close()
                raise RuntimeError(f"server produced no ready line: {err[:500]}")
            ready = json.loads(line)
        except json.JSONDecodeError as e:
            self.close()
            raise RuntimeError(f"server ready JSON invalid: {e}") from e
        if not ready.get("ready"):
            self.close()
            raise RuntimeError(f"server not ready: {ready}")
        self.edge_count = int(ready.get("edges") or 0)
        self.restriction_count = int(ready.get("restrictions") or 0)
        self.node_count = int(ready.get("nodes") or 0)
        self.nodes_lonlat = bool(ready.get("nodes_lonlat"))
        self.landmark_count = int(ready.get("landmarks") or 0)
        self.alt_ready = bool(ready.get("alt_ready"))
        self.alt_preprocess_s = float(ready.get("alt_preprocess_s") or 0.0)
        if self.prefer_alt and not self.alt_ready:
            # Fall back silently — Dijkstra still works.
            self.prefer_alt = False

    def route(self, *, start_edge: int, start_frac: float,
              goal_edge: int, goal_frac: float,
              objective: str = "shortest",
              algorithm: str | None = None) -> dict:
        assert self._proc.stdin is not None and self._proc.stdout is not None
        if algorithm is None:
            if (self.prefer_alt and self.alt_ready
                    and objective == "shortest"):
                algorithm = "alt"
            else:
                algorithm = "dijkstra"
        q = {
            "start_edge": start_edge,
            "start_frac": start_frac,
            "goal_edge": goal_edge,
            "goal_frac": goal_frac,
            "objective": objective,
            "algorithm": algorithm,
        }
        self._proc.stdin.write(json.dumps(q) + "\n")
        self._proc.stdin.flush()
        return json.loads(self._proc.stdout.readline())

    def close(self) -> None:
        if self._proc is None:
            return
        try:
            if self._proc.stdin and self._proc.poll() is None:
                self._proc.stdin.write("quit\n")
                self._proc.stdin.flush()
            self._proc.wait(timeout=5)
        except Exception:
            if self._proc.poll() is None:
                self._proc.kill()
        finally:
            for stream in (self._proc.stdin, self._proc.stdout, self._proc.stderr):
                try:
                    if stream:
                        stream.close()
                except Exception:  # noqa: S110 — best-effort stream close
                    pass
            self._proc = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def path_from_rust_result(g, rust: dict) -> dict | None:
    """Convert a Rust route JSON (with segments) into engine.route shape.

    Remaps ``edge_id`` → ``g.edges`` index. Infers ``dir`` from f0/f1
    (``f`` when f1>=f0 else ``b``). Returns None if any edge_id is missing.
    """
    if not rust.get("ok"):
        return None
    segs_in = rust.get("segments") or []
    if not segs_in:
        return None
    id_to_ei = {e["edge_id"]: i for i, e in enumerate(g.edges)}
    segments = []
    for s in segs_in:
        eid = s.get("edge_id")
        ei = id_to_ei.get(eid)
        if ei is None:
            return None
        f0, f1 = float(s["f0"]), float(s["f1"])
        segments.append({
            "edge_index": ei,
            "dir": "f" if f1 >= f0 else "b",
            "f0": f0,
            "f1": f1,
        })
    router = "rust_mrgbin_alt" if rust.get("algorithm") == "edge_alt" else "rust_mrgbin"
    return {
        "segments": segments,
        "cost": float(rust["cost"]),
        "expanded": int(rust.get("settled") or 0),
        "router": router,
    }
