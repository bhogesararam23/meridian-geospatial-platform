#!/usr/bin/env python3
"""Persistent acquire worker loop — ticket file + scheduler (no network)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]

from meridian.acquire.worker_loop import (  # noqa: E402
    echo_worker,
    load_tickets,
    run_ticket_file,
)


class AcquireWorkerLoopTest(unittest.TestCase):
    def test_load_jsonl_and_run(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            tickets = root / "q.jsonl"
            tickets.write_text(
                '{"dataset_id":"ds","source_path":"a"}\n'
                '{"dataset_id":"ds","source_path":"b"}\n',
                encoding="utf-8",
            )
            self.assertEqual(len(load_tickets(tickets)), 2)
            idempo = root / "done.json"
            rep = run_ticket_file(
                tickets,
                echo_worker,
                lease_dir=root / "leases",
                owner="w1",
                idempo_path=idempo,
                max_inflight=2,
            )
            self.assertEqual(rep["completed"], 2)
            rep2 = run_ticket_file(
                tickets,
                echo_worker,
                lease_dir=root / "leases",
                owner="w1",
                idempo_path=idempo,
            )
            self.assertEqual(rep2["status"], "noop")

    def test_cli_worker_plan(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            tickets = root / "t.json"
            tickets.write_text(json.dumps([
                {"dataset_id": "ds", "source_path": "x"},
            ]) + "\n", encoding="utf-8")
            out = subprocess.check_output(
                [
                    sys.executable, "-m", "meridian", "acquire-schedule",
                    "worker-plan",
                    "--tickets-json", str(tickets),
                    "--leases", str(root / "leases"),
                ],
                cwd=str(ROOT),
                text=True,
            )
            doc = json.loads(out)
            self.assertEqual(doc["status"], "planned")
            self.assertEqual(doc["plan"]["runnable_count"], 1)


if __name__ == "__main__":
    unittest.main()
