#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian import db_budget  # noqa: E402
from meridian import db as dbmod  # noqa: E402


class DbBudgetConnectTest(unittest.TestCase):
    def setUp(self):
        # Reset shared budget between tests.
        db_budget.DEFAULT_BUDGET = db_budget.ConnectionBudget(limit=1)

    def tearDown(self):
        os.environ.pop("MERIDIAN_PG_BUDGET", None)
        db_budget.DEFAULT_BUDGET = db_budget.ConnectionBudget()

    def test_opt_in_rejects_second_connect(self):
        os.environ["MERIDIAN_PG_BUDGET"] = "1"
        fake = mock.MagicMock()
        with mock.patch("psycopg.connect", return_value=fake) as conn_fn:
            with mock.patch.object(dbmod, "dsn_from_env", return_value="x"):
                c1 = dbmod.connect()
                self.assertIs(c1, fake)
                with self.assertRaises(RuntimeError):
                    dbmod.connect()
                c1.close()
                c2 = dbmod.connect()
                self.assertIs(c2, fake)
        self.assertGreaterEqual(conn_fn.call_count, 2)


if __name__ == "__main__":
    unittest.main()
