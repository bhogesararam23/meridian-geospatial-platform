#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile import parallel_encode_bench as B  # noqa: E402


class ParallelEncodeBenchTest(unittest.TestCase):
    def test_speedup_bounded_by_workers(self):
        tiles = [(10, x, 0) for x in range(16)]
        out = B.simulate_encode(tiles, shards=4, workers=4)
        self.assertEqual(out["sequential_cost"], 16.0)
        self.assertEqual(out["parallel_makespan"], 4.0)
        self.assertAlmostEqual(out["speedup"], 4.0)

    def test_uneven_costs_use_greedy_balance(self):
        tiles = [(1, 0, 0), (1, 1, 0), (1, 2, 0), (1, 3, 0)]

        def cost(t):
            return float(1 + t[1])  # 1,2,3,4

        out = B.simulate_encode(tiles, shards=4, workers=2, cost_fn=cost)
        self.assertEqual(out["sequential_cost"], 10.0)
        # Greedy: 4+1 and 3+2 -> makespan 5
        self.assertEqual(out["parallel_makespan"], 5.0)

    def test_wall_time_probe_runs_work(self):
        seen = []
        tiles = [(5, i, i) for i in range(6)]
        rep = B.wall_time_probe(
            tiles, shards=2, work_fn=lambda t: seen.append(t))
        self.assertEqual(rep["tiles"], 6)
        self.assertEqual(len(seen), 6)
        self.assertEqual(len(rep["shard_wall_s"]), 2)


if __name__ == "__main__":
    unittest.main()
