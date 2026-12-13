#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.idempotency_checkpoint_compose import (  # noqa: E402
    compose_idempotency_checkpoint,
)


class IdempotencyCheckpointComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_idempotency_checkpoint(
            tickets=[{
                "job_id": "j1",
                "idempotency_key": "k1",
                "status": "pending",
            }],
            completed_keys=["k0"],
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["completions_invented"])
        self.assertIsNone(out["bus"])


if __name__ == "__main__":
    unittest.main()
