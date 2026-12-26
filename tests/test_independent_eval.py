"""Tests for independent non-circular search evaluation (GEO-0015 / #52)."""
from __future__ import annotations

import sys
import unittest
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.independent_eval import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    evaluate_search,
    load_independent_dataset,
)
from meridian.search.normalize import fold_text  # noqa: E402


# Minimal multi-region reference corpus for harness verification (DE + NL + MD)
_CORPUS = [
    {"name": "Wilmington", "alt_names": [], "country_code": "US", "lon": -75.5466, "lat": 39.7459},
    {"name": "Dover", "alt_names": ["Dover, Delaware"], "country_code": "US", "lon": -75.5244, "lat": 39.1582},
    {"name": "Newark", "alt_names": ["Newark, Delaware"], "country_code": "US", "lon": -75.7497, "lat": 39.6837},
    {"name": "Rehoboth Beach", "alt_names": [], "country_code": "US", "lon": -75.0760, "lat": 38.7209},
    {"name": "Lewes", "alt_names": [], "country_code": "US", "lon": -75.1394, "lat": 38.7746},
    {"name": "Amsterdam", "alt_names": [], "country_code": "NL", "lon": 4.9041, "lat": 52.3676},
    {"name": "Rotterdam", "alt_names": [], "country_code": "NL", "lon": 4.4777, "lat": 51.9244},
    {"name": "'s-Gravenhage", "alt_names": ["Den Haag", "The Hague"], "country_code": "NL", "lon": 4.3007, "lat": 52.0705},
    {"name": "Fryslân", "alt_names": ["Friesland"], "country_code": "NL", "lon": 5.7818, "lat": 53.1642},
    {"name": "Utrecht", "alt_names": [], "country_code": "NL", "lon": 5.1214, "lat": 52.0907},
    {"name": "Groningen", "alt_names": [], "country_code": "NL", "lon": 6.5665, "lat": 53.2194},
    {"name": "Noord-Brabant", "alt_names": ["North Brabant"], "country_code": "NL", "lon": 5.2322, "lat": 51.4827},
    {"name": "Zuid-Holland", "alt_names": ["South Holland"], "country_code": "NL", "lon": 4.4938, "lat": 52.0208},
    {"name": "Maastricht", "alt_names": [], "country_code": "NL", "lon": 5.6910, "lat": 50.8514},
    {"name": "Baltimore", "alt_names": [], "country_code": "US", "lon": -76.6122, "lat": 39.2904},
    {"name": "Annapolis", "alt_names": [], "country_code": "US", "lon": -76.4922, "lat": 38.9784},
    {"name": "Frederick", "alt_names": [], "country_code": "US", "lon": -77.4105, "lat": 39.4143},
]


def _simple_search(query: str, country_filter: str | None) -> list[dict]:
    q = fold_text(query.split(",")[0])
    out = []
    for row in _CORPUS:
        if country_filter and row["country_code"] != country_filter:
            continue
        names = [row["name"], *row["alt_names"]]
        best = max(SequenceMatcher(None, q, fold_text(n)).ratio() for n in names)
        if best >= 0.80:
            out.append({**row, "score": best})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out


class IndependentEvalTest(unittest.TestCase):
    def test_dataset_metadata_and_independence(self):
        ds = load_independent_dataset(DEFAULT_DATASET_PATH)
        self.assertEqual(ds["dataset_kind"], "independent")
        self.assertGreaterEqual(len(ds["cases"]), 20)
        regions = {c["region"] for c in ds["cases"]}
        self.assertTrue({"US-DE", "NL", "US-MD", "NEGATIVE"}.issubset(regions))

    def test_refuses_source_derived_circular_dataset(self):
        with self.assertRaises(ValueError):
            evaluate_search(_simple_search, {"dataset_kind": "source_derived", "cases": []})

    def test_metrics_and_negative_false_positive_detection(self):
        report = evaluate_search(_simple_search)
        self.assertEqual(report["dataset_kind"], "independent")
        self.assertGreaterEqual(report["hit_at_1"], 0.90)
        self.assertGreaterEqual(report["mrr"], 0.90)
        self.assertEqual(report["negative_false_positive_rate"], 0.0)
        self.assertEqual(report["precision"], 1.0)

    def test_matched_name_counts_when_display_name_differs(self):
        def search(query, country):
            return [{
                "name": "Gemeente Smallingerland",
                "matched_name": {"name": "Smellingerlân"},
                "country_code": "NL",
                "lon": 6.1,
                "lat": 53.1,
                "score": 1.0,
            }]
        ds = {
            "dataset_kind": "independent",
            "dataset_id": "matched-name-fixture",
            "provenance": {
                "authored_by": "test",
                "source_independence": "unit",
                "licence": "test",
            },
            "cases": [{
                "id": "smellingerlan",
                "query": "Smellingerlân",
                "expected_positive": True,
                "accepted_names": ["Smallingerland", "Smellingerlân"],
                "expected_country": "NL",
                "ref_point": [6.1, 53.1],
                "max_distance_km": 25.0,
            }],
        }
        report = evaluate_search(search, ds)
        self.assertEqual(report["hit_at_1"], 1.0)

        # A broken search that always returns a hit must be penalized on negatives
        noisy = evaluate_search(
            lambda q, cc: [{"name": "Amsterdam", "country_code": "NL", "lon": 4.9, "lat": 52.36, "score": 0.9}]
        )
        self.assertEqual(noisy["negative_false_positive_rate"], 1.0)
        self.assertLess(noisy["precision"], 0.25)


if __name__ == "__main__":
    unittest.main()
