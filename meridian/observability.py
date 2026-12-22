"""Lightweight observability for the canonical foundation (M2).

Structured JSON logs to stderr, correlation IDs via contextvars, and
in-process counters. No external stack — production can swap the emitter.
"""
from __future__ import annotations

import bisect
import contextvars
import json
import logging
import re
import sys
import threading
import time
import uuid
from collections import Counter

correlation_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="")
transaction_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "transaction_id", default="")

METRICS: Counter = Counter()
# Timings are fixed-size histograms (bucket counts + sum + count + max), NOT
# lists of observations: the former `list[float]` per metric grew without
# bound for the life of a gateway/worker process.
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)
_LOCK = threading.Lock()
LABELLED: dict[tuple, int] = {}                  # (name, labels-tuple) -> count


class Histogram:
    __slots__ = ("counts", "sum", "count", "max")

    def __init__(self):
        self.counts = [0] * (len(BUCKETS) + 1)   # last = +Inf overflow
        self.sum = 0.0
        self.count = 0
        self.max = 0.0

    def observe(self, v: float) -> None:
        self.counts[bisect.bisect_left(BUCKETS, v)] += 1
        self.sum += v
        self.count += 1
        if v > self.max:
            self.max = v


TIMINGS: dict[tuple, Histogram] = {}             # (name, labels-tuple) -> Histogram


def _labels(labels: dict) -> tuple:
    return tuple(sorted((str(k), str(v)) for k, v in labels.items()))


def new_correlation_id() -> str:
    cid = uuid.uuid4().hex[:16]
    correlation_id.set(cid)
    return cid


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": correlation_id.get() or None,
            "transaction_id": transaction_id.get() or None,
        }
        for k in ("proposal_id", "run_id", "entity_id", "error_category",
                  "workflow_id", "stage", "attempt", "worker_id"):
            v = getattr(record, k, None)
            if v is not None:
                payload[k] = v
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_logger(name: str) -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(JsonFormatter())
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False
    return log


# Bound labelled series so a caller cannot grow process memory with
# arbitrary label values. Gateway families stay well under this.
_MAX_SERIES_PER_METRIC = 256


def _series_count_locked(metric: str) -> int:
    return sum(1 for name, _lab in LABELLED if name == metric)


def incr(metric: str, n: int = 1, **labels) -> None:
    if labels:
        with _LOCK:
            k = (metric, _labels(labels))
            if k in LABELLED:
                LABELLED[k] += n
                return
            if _series_count_locked(metric) >= _MAX_SERIES_PER_METRIC:
                dk = ("metrics_series_dropped",
                      (("metric", str(metric)[:64]),))
                LABELLED[dk] = LABELLED.get(dk, 0) + n
                return
            LABELLED[k] = LABELLED.get(k, 0) + n
    else:
        METRICS[metric] += n


def observe_timing(metric: str, seconds: float, **labels) -> None:
    with _LOCK:
        TIMINGS.setdefault((metric, _labels(labels)), Histogram()).observe(seconds)


class timed:
    """Context manager recording a timing observation + counter."""

    def __init__(self, metric: str):
        self.metric = metric
        self._t0 = 0.0

    def __enter__(self):
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        observe_timing(self.metric, time.perf_counter() - self._t0)
        incr(self.metric + ".count")
        if exc[0] is not None:
            incr(self.metric + ".errors")
        return False


def metrics_snapshot() -> dict:
    out = {"counters": dict(METRICS), "timings": {}}
    with _LOCK:
        items = list(TIMINGS.items())
    for (name, lab), h in items:
        if h.count and not lab:                  # unlabelled: historical shape
            out["timings"][name] = {
                "count": h.count,
                "mean_ms": round(1000 * h.sum / h.count, 3),
                "max_ms": round(1000 * h.max, 3),
            }
    return out


_NAME_BAD = re.compile(r"[^a-zA-Z0-9_]")


def _prom_name(name: str) -> str:
    n = _NAME_BAD.sub("_", name)
    return n if re.match(r"[a-zA-Z_]", n) else "_" + n


def _esc(v: str) -> str:
    return v.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _lab(lab: tuple, extra: tuple = ()) -> str:
    items = tuple(lab) + tuple(extra)
    return "{" + ",".join(f'{_prom_name(k)}="{_esc(v)}"' for k, v in items) + "}" if items else ""


def prometheus_text(info: dict | None = None,
                    extra_labels: dict | None = None) -> str:
    """Prometheus text exposition (v0.0.4) of every counter and histogram.

    Counters are exported as ``meridian_<name>_total``, timings as
    ``meridian_<name>_seconds`` histograms. Metric and label names are
    sanitised; label VALUES are escaped. ``info`` becomes a constant
    ``meridian_build_info`` gauge. ``extra_labels`` (e.g. worker pid)
    is appended to every sample so multiprocess scrapes do not collide.
    """
    extra = _labels(extra_labels or {})
    lines: list[str] = []
    with _LOCK:
        plain = dict(METRICS)
        labelled = dict(LABELLED)
        hists = {k: (list(h.counts), h.sum, h.count) for k, h in TIMINGS.items()}
    if info:
        lines += ["# HELP meridian_build_info Build information.",
                  "# TYPE meridian_build_info gauge",
                  f"meridian_build_info{_lab(_labels(info), extra)} 1"]
    by_name: dict[str, list] = {}
    for name, v in plain.items():
        by_name.setdefault(name, []).append(((), v))
    for (name, lab), v in labelled.items():
        by_name.setdefault(name, []).append((lab, v))
    for name in sorted(by_name):
        pn = _prom_name(name)
        pn = pn if pn.endswith("_total") else pn + "_total"
        lines += [f"# HELP meridian_{pn} Counter.", f"# TYPE meridian_{pn} counter"]
        for lab, v in sorted(by_name[name]):
            lines.append(f"meridian_{pn}{_lab(lab, extra)} {v}")
    h_by: dict[str, list] = {}
    for (name, lab), d in hists.items():
        h_by.setdefault(name, []).append((lab, d))
    for name in sorted(h_by):
        pn = "meridian_" + _prom_name(name) + "_seconds"
        lines += [f"# HELP {pn} Timing histogram.", f"# TYPE {pn} histogram"]
        for lab, (counts, total, n) in sorted(h_by[name]):
            cum = 0
            for b, c in zip(BUCKETS, counts, strict=False):
                cum += c
                lines.append(
                    f"{pn}_bucket{_lab(lab, extra + (('le', repr(b)),))} {cum}")
            lines.append(
                f"{pn}_bucket{_lab(lab, extra + (('le', '+Inf'),))} {n}")
            lines.append(f"{pn}_sum{_lab(lab, extra)} {total!r}")
            lines.append(f"{pn}_count{_lab(lab, extra)} {n}")
    # HELP text is fixed and never embeds caller-supplied names: a raw name
    # containing a newline could otherwise inject a forged "# TYPE" line.
    return ("\n".join(lines) + "\n") if lines else ""


def health_check(conn) -> dict:
    """DB health: connectivity, PostGIS version, migration status."""
    try:
        row = conn.execute("SELECT postgis_version()").fetchone()
        return {"ok": True, "postgis": row[0] if row else None}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
