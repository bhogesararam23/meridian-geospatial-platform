"""GEO-0011 M9-G: generation pruning and partial federation.

Pruning is pure. Partial failure is exercised with a fake connection so
the ranking merge does not depend on Postgres.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.service import (  # noqa: E402
    SearchService, prune_generations)


def _g(gid, countries):
    return {"generation_id": gid, "scope": gid,
            "scope_countries": countries}


class PruneTests(unittest.TestCase):
    def test_alpha2_drops_other_regions_and_keeps_global(self):
        gens = [_g("ch", ["CH"]), _g("jp", ["JP"]),
                _g("global", None)]
        kept, skipped = prune_generations(gens, country="jp")
        self.assertEqual([g["generation_id"] for g in kept], ["jp", "global"])
        self.assertEqual([g["generation_id"] for g in skipped], ["ch"])

    def test_names_and_alpha3_do_not_prune(self):
        gens = [_g("ch", ["CH"]), _g("jp", ["JP"])]
        for country in ("Switzerland", "CHE", "", None, "J"):
            kept, skipped = prune_generations(gens, country=country)
            self.assertEqual(len(kept), 2, country)
            self.assertEqual(skipped, [])

    def test_empty_country_list_is_kept(self):
        kept, skipped = prune_generations([_g("x", [])], country="FR")
        self.assertEqual(len(kept), 1)
        self.assertEqual(skipped, [])


class PartialFederationTests(unittest.TestCase):
    def test_merge_reports_partial_failure(self):
        class Conn:
            class info:
                transaction_status = 2  # in a transaction: stay sequential

        svc = SearchService(Conn())
        svc._targets = lambda region, gid: ([
            _g("ch", ["CH"]), _g("jp", ["JP"]), _g("nz", ["NZ"])], None)

        def query(_fn, targets, args, kw):
            return [
                {"results": [{"name": "Bern", "score": 3,
                              "confidence": "high"}],
                 "warnings": [], "query": args[0]},
                {"results": [],
                 "warnings": ["no candidates matched"], "query": args[0]},
                None,
            ]

        svc._query_regions = query
        result = svc._federate(
            lambda *a, **k: None, "forward", ("Bern",), {}, 10)
        self.assertEqual(result["results"][0]["name"], "Bern")
        self.assertIn("partial regional failure", result["warnings"])
        self.assertEqual(result["failed_generation_ids"], ["nz"])
        # the surviving region's "no candidates" warning is not global
        self.assertNotIn("no candidates matched", result["warnings"])
        self.assertEqual(result["results"][0]["generation_id"], "ch")


if __name__ == "__main__":
    unittest.main()
