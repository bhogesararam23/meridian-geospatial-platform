"""Tests for the independent Netherlands evaluation fixture (GEO-0015)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.independent_eval import (  # noqa: E402
    DATASET_NL_PATH,
    DATASET_V2_PATH,
    DEFAULT_DATASET_PATH,
    evaluate_search,
    load_independent_dataset,
)
from meridian.search.normalize import fold_text  # noqa: E402

# Frozen LF hashes of the unchanged v1/v2 fixtures. Windows checkouts may
# store CRLF; hash the newline-normalized bytes so CI and local agree.
_V1_SHA256 = "86961f7628aa830ae7b73ea79c4323eb2a85c02161397ba383e97522c9e17d56"
_V2_SHA256 = "04b23097c063b5ee16c364399092c9cb16fddd6e7c9baccf8e2cfbbc2a80e4b7"

_REQUIRED_CATEGORIES = {
    "exact",
    "multilingual_alias",
    "ascii_fold",
    "municipality",
    "place",
    "disambiguation",
    "address_like",
    "unavailable_coverage",
    "negative",
}

# In-test corpus only — not the live Meridian index and not sampled from it.
_CORPUS = [
    {"name": "Amsterdam", "alt_names": ["Gemeente Amsterdam"], "country_code": "NL", "lon": 4.89361, "lat": 52.37278},
    {"name": "Rotterdam", "alt_names": [], "country_code": "NL", "lon": 4.48, "lat": 51.92},
    {
        "name": "'s-Gravenhage",
        "alt_names": ["Den Haag", "The Hague", "'s-Gravenhage (gemeente)"],
        "country_code": "NL",
        "lon": 4.31,
        "lat": 52.08,
    },
    {
        "name": "Utrecht",
        "alt_names": ["Utrecht (gemeente)", "Gemeente Utrecht"],
        "country_code": "NL",
        "lon": 5.12167,
        "lat": 52.09083,
    },
    {"name": "Eindhoven", "alt_names": [], "country_code": "NL", "lon": 5.483, "lat": 51.433},
    {"name": "Groningen", "alt_names": ["Grunnen"], "country_code": "NL", "lon": 6.5675, "lat": 53.21889},
    {"name": "Maastricht", "alt_names": ["Mestreech"], "country_code": "NL", "lon": 5.683, "lat": 50.85},
    {"name": "Leiden", "alt_names": [], "country_code": "NL", "lon": 4.49, "lat": 52.16},
    {"name": "Haarlem", "alt_names": [], "country_code": "NL", "lon": 4.63556, "lat": 52.38139},
    {"name": "Nijmegen", "alt_names": [], "country_code": "NL", "lon": 5.8625, "lat": 51.8475},
    {"name": "Arnhem", "alt_names": [], "country_code": "NL", "lon": 5.917, "lat": 51.983},
    {"name": "Enschede", "alt_names": ["Eanske"], "country_code": "NL", "lon": 6.8925, "lat": 52.2225},
    {"name": "Delft", "alt_names": [], "country_code": "NL", "lon": 4.35917, "lat": 52.01167},
    {"name": "Dordrecht", "alt_names": ["Dordt"], "country_code": "NL", "lon": 4.67833, "lat": 51.79583},
    {"name": "Zwolle", "alt_names": [], "country_code": "NL", "lon": 6.1, "lat": 52.517},
    {
        "name": "Middelburg",
        "alt_names": ["Middelburg (Z.)", "Middelburg, Zeeland"],
        "country_code": "NL",
        "lon": 3.61667,
        "lat": 51.5,
    },
    {
        "name": "'s-Hertogenbosch",
        "alt_names": ["Den Bosch"],
        "country_code": "NL",
        "lon": 5.3,
        "lat": 51.683,
    },
    {
        "name": "Noord-Holland",
        "alt_names": ["North Holland", "Provincie Noord-Holland"],
        "country_code": "NL",
        "lon": 4.83333,
        "lat": 52.66667,
    },
    {
        "name": "Zuid-Holland",
        "alt_names": ["South Holland", "Provincie Zuid-Holland"],
        "country_code": "NL",
        "lon": 4.667,
        "lat": 52.0,
    },
    {
        "name": "Noord-Brabant",
        "alt_names": ["North Brabant", "Provincie Noord-Brabant"],
        "country_code": "NL",
        "lon": 5.1,
        "lat": 51.63333,
    },
    {
        "name": "Leeuwarden",
        "alt_names": ["Ljouwert", "Liwwadden", "Leeuwarden (gemeente)", "Gemeente Leeuwarden"],
        "country_code": "NL",
        "lon": 5.78333,
        "lat": 53.2,
    },
    {
        "name": "Fryslân",
        "alt_names": ["Friesland", "Fryslan", "Provincie Fryslân", "Provinsje Fryslân"],
        "country_code": "NL",
        "lon": 5.8,
        "lat": 53.2014,
    },
    {"name": "Sneek", "alt_names": ["Snits"], "country_code": "NL", "lon": 5.66, "lat": 53.0325},
    {"name": "Harlingen", "alt_names": ["Harns"], "country_code": "NL", "lon": 5.417, "lat": 53.183},
    {"name": "Franeker", "alt_names": ["Frjentsjer"], "country_code": "NL", "lon": 5.53333, "lat": 53.18333},
    {
        "name": "Heerenveen",
        "alt_names": ["It Hearrenfean"],
        "country_code": "NL",
        "lon": 5.917,
        "lat": 52.967,
    },
    {"name": "Bolsward", "alt_names": ["Boalsert"], "country_code": "NL", "lon": 5.53333, "lat": 53.06667},
    {"name": "Workum", "alt_names": ["Warkum"], "country_code": "NL", "lon": 5.45, "lat": 52.98333},
    {"name": "IJlst", "alt_names": ["Drylts"], "country_code": "NL", "lon": 5.63333, "lat": 53.01667},
    {"name": "Drachten", "alt_names": [], "country_code": "NL", "lon": 6.1, "lat": 53.1},
    {
        "name": "Súdwest-Fryslân",
        "alt_names": ["Sudwest-Fryslan", "Súdwest Fryslân"],
        "country_code": "NL",
        "lon": 5.54389,
        "lat": 53.0,
    },
    {
        "name": "Smallingerland",
        "alt_names": ["Smellingerlân", "Smellingerlan"],
        "country_code": "NL",
        "lon": 6.1,
        "lat": 53.1,
    },
    {"name": "Waadhoeke", "alt_names": [], "country_code": "NL", "lon": 5.53333, "lat": 53.18333},
    {
        "name": "Provincie Utrecht",
        "alt_names": ["Utrecht (province)"],
        "country_code": "NL",
        "lon": 5.17917,
        "lat": 52.10333,
    },
    {
        "name": "Provincie Groningen",
        "alt_names": ["Groningen", "Grunnen", "Grinslân"],
        "country_code": "NL",
        "lon": 6.733,
        "lat": 53.25,
    },
    {
        "name": "Bergen",
        "alt_names": ["Bergen (NH)", "Bergen, Noord-Holland"],
        "country_code": "NL",
        "lon": 4.71667,
        "lat": 52.66667,
    },
    {
        "name": "Bergen",
        "alt_names": ["Bergen (L)", "Bergen, Limburg", "Baerge"],
        "country_code": "NL",
        "lon": 6.05,
        "lat": 51.6,
    },
    {
        "name": "Hengelo",
        "alt_names": ["Hengelo, Overijssel", "Hengel"],
        "country_code": "NL",
        "lon": 6.79306,
        "lat": 52.26528,
    },
    {
        "name": "Hengelo",
        "alt_names": ["Hengelo, Gelderland"],
        "country_code": "NL",
        "lon": 6.31056,
        "lat": 52.05167,
    },
    {
        "name": "Rijswijk",
        "alt_names": ["Rijswijk, Zuid-Holland", "Ryswick"],
        "country_code": "NL",
        "lon": 4.317,
        "lat": 52.033,
    },
    {
        "name": "Rijswijk",
        "alt_names": ["Rijswijk, Gelderland"],
        "country_code": "NL",
        "lon": 5.35,
        "lat": 51.96667,
    },
    {
        "name": "Alphen aan den Rijn",
        "alt_names": ["Alphen"],
        "country_code": "NL",
        "lon": 4.66667,
        "lat": 52.13333,
    },
    {
        "name": "Alphen-Chaam",
        "alt_names": ["Alphen"],
        "country_code": "NL",
        "lon": 4.95,
        "lat": 51.48333,
    },
    {
        "name": "Paleis op de Dam",
        "alt_names": [
            "Koninklijk Paleis Amsterdam",
            "Royal Palace of Amsterdam",
            "Koninklijk Paleis van Amsterdam",
            "Paleis op de Dam, Amsterdam",
        ],
        "country_code": "NL",
        "lon": 4.89136,
        "lat": 52.37317,
    },
    {
        "name": "Vredespaleis",
        "alt_names": ["Peace Palace", "Vredespaleis, Den Haag"],
        "country_code": "NL",
        "lon": 4.2955,
        "lat": 52.0866,
    },
    {
        "name": "Binnenhof",
        "alt_names": ["Binnenhof (Den Haag)", "Binnenhof, Den Haag"],
        "country_code": "NL",
        "lon": 4.31333,
        "lat": 52.07972,
    },
]


def _corpus_search(query: str, country_filter: str | None) -> list[dict]:
    q = fold_text(query)
    out = []
    for row in _CORPUS:
        if country_filter and row["country_code"] != country_filter:
            continue
        names = [row["name"], *row["alt_names"]]
        folded = [fold_text(n) for n in names if n]
        best = max((SequenceMatcher(None, q, n).ratio() for n in folded), default=0.0)
        # Long aliases (civic names, qualified homonyms) may appear inside a
        # longer query. Short city names must not substring-match coverage
        # probes such as "Amsterdam street-level house-number address".
        contained = any(
            n and (n == q or (len(n) >= 16 and n in q) or (len(q) >= 16 and q in n))
            for n in folded
        )
        if best >= 0.80 or contained:
            out.append({**row, "score": 1.0 if contained and best < 0.80 else best})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out


def _sha256(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


class IndependentEvalNlTest(unittest.TestCase):
    def test_v1_default_path_unchanged(self):
        self.assertEqual(DEFAULT_DATASET_PATH.name, "independent_places_v1.json")
        ds = load_independent_dataset(DEFAULT_DATASET_PATH)
        self.assertEqual(ds["dataset_id"], "meridian-independent-places-v1")
        self.assertEqual(_sha256(DEFAULT_DATASET_PATH), _V1_SHA256)

    def test_v2_fixture_unchanged(self):
        self.assertEqual(DATASET_V2_PATH.name, "independent_places_v2.json")
        self.assertEqual(_sha256(DATASET_V2_PATH), _V2_SHA256)
        ds = load_independent_dataset(DATASET_V2_PATH)
        self.assertEqual(ds["dataset_id"], "meridian-independent-places-v2")

    def test_load_nl_independent_metadata(self):
        ds = load_independent_dataset(DATASET_NL_PATH)
        self.assertEqual(ds["dataset_kind"], "independent")
        self.assertEqual(ds["dataset_id"], "meridian-independent-places-nl")
        self.assertEqual(ds["geographic_scope"], "NL")
        self.assertIn("NOT sampled from Meridian", ds["provenance"]["authored_by"])
        self.assertIn("search_documents", ds["provenance"]["source_independence"])
        self.assertIn("GeoNames", ds["provenance"]["authored_by"])
        self.assertTrue(ds["provenance"].get("coordinate_basis"))
        self.assertEqual(ds["created_at"], "2026-12-27")
        self.assertGreaterEqual(len(ds["cases"]), 40)
        self.assertEqual(len(ds["cases"]), len({c["id"] for c in ds["cases"]}))

    def test_nl_fixture_covers_required_query_classes(self):
        ds = load_independent_dataset(DATASET_NL_PATH)
        cats = {c["category"] for c in ds["cases"]}
        self.assertTrue(_REQUIRED_CATEGORIES.issubset(cats), cats)
        queries = {c["query"] for c in ds["cases"]}
        for required in ("Ljouwert", "Fryslân", "Fryslan", "Súdwest-Fryslân", "Snits"):
            self.assertIn(required, queries)
        positives = [c for c in ds["cases"] if c.get("expected_positive")]
        self.assertTrue(all(c.get("country_filter") == "NL" for c in positives))
        self.assertTrue(all(c.get("region") in {"NL", "NEGATIVE"} for c in ds["cases"]))
        unavailable = [c for c in ds["cases"] if c["category"] == "unavailable_coverage"]
        self.assertGreaterEqual(len(unavailable), 2)
        for case in unavailable:
            self.assertFalse(case["expected_positive"])
            self.assertIsNone(case.get("ref_point"))
            self.assertNotRegex(case["query"], r"\b\d{1,5}\b")

    def test_refuses_non_independent_datasets(self):
        with self.assertRaises(ValueError):
            evaluate_search(_corpus_search, {"dataset_kind": "source_derived", "cases": []})
        circular = {
            "dataset_kind": "regression",
            "provenance": {
                "authored_by": "sampled from search_documents",
                "source_independence": "none",
                "licence": "internal",
            },
            "cases": [{"id": "circular", "query": "Amsterdam"}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "circular_golden.json"
            path.write_text(json.dumps(circular), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_independent_dataset(path)
            with self.assertRaises(ValueError):
                evaluate_search(_corpus_search, path)

    def test_nl_fixture_is_not_a_training_or_regression_golden_set(self):
        ds = load_independent_dataset(DATASET_NL_PATH)
        self.assertEqual(ds["dataset_kind"], "independent")
        self.assertIn("must not be used as training", ds["provenance"]["training_separation"])
        self.assertEqual(DATASET_NL_PATH.parent.name, "eval")
        self.assertNotEqual(DATASET_NL_PATH.parent.name, "golden")

        golden_dir = ROOT / "benchmarks" / "golden"
        golden_blob = ""
        if golden_dir.is_dir():
            for path in golden_dir.rglob("*"):
                if path.is_file():
                    golden_blob += path.read_text(encoding="utf-8", errors="replace")
                    self.assertNotEqual(path.name, DATASET_NL_PATH.name)
        self.assertNotIn("independent_places_nl.json", golden_blob)
        self.assertNotIn("meridian-independent-places-nl", golden_blob)

        regression_scripts = [
            ROOT / "benchmarks" / "eval_search.py",
            ROOT / "benchmarks" / "eval_search_m9.py",
            ROOT / "benchmarks" / "build_golden_m9.py",
        ]
        for script in regression_scripts:
            text = script.read_text(encoding="utf-8")
            self.assertNotIn("independent_places_nl", text)
            self.assertNotIn("meridian-independent-places-nl", text)

        fixture_blob = DATASET_NL_PATH.read_text(encoding="utf-8")
        self.assertNotIn('"_CORPUS"', fixture_blob)
        self.assertTrue(all("query" not in row for row in _CORPUS))

    def test_harness_against_in_test_corpus(self):
        report = evaluate_search(_corpus_search, DATASET_NL_PATH)
        self.assertEqual(report["dataset_kind"], "independent")
        self.assertEqual(report["dataset_id"], "meridian-independent-places-nl")
        # These floors exercise the harness against a stub corpus only.
        # They are not a live-index or product-accuracy claim.
        self.assertGreaterEqual(report["hit_at_1"], 0.90)
        self.assertGreaterEqual(report["mrr"], 0.90)
        self.assertEqual(report["negative_false_positive_rate"], 0.0)
        self.assertIn("by_category", report)
        for cat in ("multilingual_alias", "ascii_fold", "municipality", "place", "disambiguation"):
            self.assertGreater(report["by_category"][cat]["cases"], 0)

        noisy = evaluate_search(
            lambda q, cc: [{"name": "Amsterdam", "country_code": "NL", "lon": 4.89, "lat": 52.37, "score": 0.9}],
            DATASET_NL_PATH,
        )
        self.assertEqual(noisy["negative_false_positive_rate"], 1.0)

        empty = evaluate_search(lambda q, cc: [], DATASET_NL_PATH)
        self.assertEqual(empty["recall"], 0.0)
        self.assertEqual(empty["hit_at_1"], 0.0)

        original = list(_CORPUS)
        try:
            _CORPUS[:] = [row for row in original if "Ljouwert" not in row.get("alt_names", [])]
            missing = evaluate_search(_corpus_search, DATASET_NL_PATH)
        finally:
            _CORPUS[:] = original
        self.assertLess(missing["recall"], report["recall"])


if __name__ == "__main__":
    unittest.main()
