"""Tests for independent evaluation set v2 (GEO-0015): non-Latin + multilingual."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.independent_eval import (  # noqa: E402
    DATASET_V2_PATH,
    DEFAULT_DATASET_PATH,
    case_in_region_scope,
    evaluate_search,
    load_independent_dataset,
)
from meridian.search.normalize import fold_text, script_of  # noqa: E402

_NON_LATIN_SCRIPTS = {"grek", "cyrl", "arab", "hani", "deva", "hang", "thai", "hebr"}

# In-test corpus only — not the live Meridian index and not sampled from it.
_CORPUS = [
    {"name": "Αθήνα", "alt_names": ["Athens", "Athína"], "country_code": "GR", "lon": 23.72806, "lat": 37.98417},
    {"name": "Θεσσαλονίκη", "alt_names": ["Thessaloniki", "Saloniki"], "country_code": "GR", "lon": 22.9356, "lat": 40.6403},
    {"name": "Москва", "alt_names": ["Moscow"], "country_code": "RU", "lon": 37.61778, "lat": 55.75583},
    {"name": "Київ", "alt_names": ["Kyiv", "Kiev"], "country_code": "UA", "lon": 30.52333, "lat": 50.45},
    {"name": "София", "alt_names": ["Sofia"], "country_code": "BG", "lon": 23.33, "lat": 42.70},
    {"name": "Београд", "alt_names": ["Beograd", "Belgrade"], "country_code": "RS", "lon": 20.45694, "lat": 44.81778},
    {"name": "القاهرة", "alt_names": ["Cairo"], "country_code": "EG", "lon": 31.23583, "lat": 30.04444},
    {"name": "الرياض", "alt_names": ["Riyadh"], "country_code": "SA", "lon": 46.715, "lat": 24.6383},
    {"name": "دبي", "alt_names": ["Dubai", "Dubayy"], "country_code": "AE", "lon": 55.27083, "lat": 25.20472},
    {"name": "بغداد", "alt_names": ["Baghdad"], "country_code": "IQ", "lon": 44.36611, "lat": 33.31528},
    {"name": "東京", "alt_names": ["東京都", "Tokyo", "Tōkyō", "とうきょう", "トウキョウ"], "country_code": "JP", "lon": 139.69222, "lat": 35.68972},
    {"name": "大阪", "alt_names": ["大阪市", "Osaka", "Ōsaka", "Osaka City Hall", "大阪市役所"], "country_code": "JP", "lon": 135.50222, "lat": 34.69389},
    {"name": "京都", "alt_names": ["京都市", "Kyoto", "Kyōto"], "country_code": "JP", "lon": 135.76811, "lat": 35.01161},
    {"name": "北京", "alt_names": ["Beijing", "Peking"], "country_code": "CN", "lon": 116.3975, "lat": 39.90667},
    {"name": "上海", "alt_names": ["Shanghai"], "country_code": "CN", "lon": 121.46917, "lat": 31.2325},
    {"name": "नई दिल्ली", "alt_names": ["New Delhi", "Naī Dillī"], "country_code": "IN", "lon": 77.2089, "lat": 28.6139},
    {"name": "मुंबई", "alt_names": ["Mumbai", "Bombay"], "country_code": "IN", "lon": 72.8775, "lat": 19.07611},
    {"name": "वाराणसी", "alt_names": ["वराणसी", "Varanasi", "Benares", "Banaras", "Kashi", "काशी", "बनारस"], "country_code": "IN", "lon": 83.01278, "lat": 25.31889},
    {"name": "हैदराबाद", "alt_names": ["Hyderabad", "Haidarābād"], "country_code": "IN", "lon": 78.47472, "lat": 17.36167},
    {"name": "Hyderabad", "alt_names": ["Hyderabad, Sindh"], "country_code": "PK", "lon": 68.36833, "lat": 25.37917},
    {"name": "서울", "alt_names": ["서울특별시", "Seoul"], "country_code": "KR", "lon": 126.99000, "lat": 37.56000},
    {"name": "부산", "alt_names": ["부산광역시", "Busan", "Pusan"], "country_code": "KR", "lon": 129.07500, "lat": 35.18000},
    {"name": "กรุงเทพมหานคร", "alt_names": ["กรุงเทพฯ", "กรุงเทพ", "บางกอก", "Bangkok", "Krung Thep Maha Nakhon"], "country_code": "TH", "lon": 100.49417, "lat": 13.75250},
    {"name": "ירושלים", "alt_names": ["יְרוּשָׁלַיִם", "Jerusalem", "القُدس", "القدس"], "country_code": "IL", "lon": 35.22556, "lat": 31.77889},
    {"name": "臺北市", "alt_names": ["台北市", "臺北", "Taipei", "Taipei City"], "country_code": "TW", "lon": 121.56250, "lat": 25.03750},
    {"name": "Hà Nội", "alt_names": ["Hanoi", "Thành phố Hà Nội"], "country_code": "VN", "lon": 105.85333, "lat": 21.02833},
    {"name": "Paris", "alt_names": [], "country_code": "FR", "lon": 2.3522, "lat": 48.8567},
    {"name": "Paris", "alt_names": ["Paris, Texas"], "country_code": "US", "lon": -95.54611, "lat": 33.63889},
    {"name": "London", "alt_names": [], "country_code": "GB", "lon": -0.1275, "lat": 51.50722},
    {"name": "London", "alt_names": ["London, Ontario"], "country_code": "CA", "lon": -81.24528, "lat": 42.985},
    {"name": "Cambridge", "alt_names": [], "country_code": "GB", "lon": 0.1225, "lat": 52.205},
    {"name": "Cambridge", "alt_names": ["Cambridge, Massachusetts"], "country_code": "US", "lon": -71.11056, "lat": 42.37361},
    {"name": "Athens", "alt_names": ["Athens, Georgia"], "country_code": "US", "lon": -83.383, "lat": 33.95},
    {"name": "Valencia", "alt_names": ["València"], "country_code": "ES", "lon": -0.37639, "lat": 39.47},
    {"name": "Valencia", "alt_names": [], "country_code": "VE", "lon": -68.0, "lat": 10.183},
    {"name": "Santiago", "alt_names": [], "country_code": "CL", "lon": -70.65, "lat": -33.4375},
    {"name": "Santiago de Cuba", "alt_names": ["Santiago"], "country_code": "CU", "lon": -75.82944, "lat": 20.02167},
    {"name": "طرابلس", "alt_names": ["Tripoli"], "country_code": "LY", "lon": 13.1875, "lat": 32.8875},
    {"name": "طرابلس", "alt_names": ["Tripoli", "Ṭarābulus"], "country_code": "LB", "lon": 35.83444, "lat": 34.43667},
    {
        "name": "White House",
        "alt_names": ["1600 Pennsylvania Avenue NW", "1600 Pennsylvania Avenue", "1600 Pennsylvania Avenue NW, Washington, D.C."],
        "country_code": "US",
        "lon": -77.0365,
        "lat": 38.8977,
    },
    {
        "name": "10 Downing Street",
        "alt_names": ["Number 10", "Downing Street", "10 Downing Street, London"],
        "country_code": "GB",
        "lon": -0.1275,
        "lat": 51.50333,
    },
    {
        "name": "Rashtrapati Bhavan",
        "alt_names": ["Rāṣṭrapati Bhavan", "Rashtrapati Bhavan, Raisina Hill, New Delhi"],
        "country_code": "IN",
        "lon": 77.19972,
        "lat": 28.61444,
    },
    {
        "name": "Osaka City Hall",
        "alt_names": ["大阪市役所", "Osaka City Hall, 1-3-20 Nakanoshima, Kita-ku, Osaka"],
        "country_code": "JP",
        "lon": 135.50222,
        "lat": 34.69389,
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
        # Long aliases (civic addresses) may appear inside a longer query.
        # Short city names must not substring-match coverage probes such as
        # "Thessaloniki street-level house-number address".
        contained = any(n and (n == q or (len(n) >= 16 and n in q) or (len(q) >= 16 and q in n)) for n in folded)
        if best >= 0.80 or contained:
            out.append({**row, "score": 1.0 if contained and best < 0.80 else best})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out


class IndependentEvalV2Test(unittest.TestCase):
    def test_v1_default_path_unchanged(self):
        self.assertEqual(DEFAULT_DATASET_PATH.name, "independent_places_v1.json")
        ds = load_independent_dataset(DEFAULT_DATASET_PATH)
        self.assertEqual(ds["dataset_id"], "meridian-independent-places-v1")

    def test_load_v2_independent_metadata(self):
        ds = load_independent_dataset(DATASET_V2_PATH)
        self.assertEqual(ds["dataset_kind"], "independent")
        self.assertEqual(ds["dataset_id"], "meridian-independent-places-v2")
        self.assertIn("NOT sampled from Meridian", ds["provenance"]["authored_by"])
        self.assertIn("search_documents", ds["provenance"]["source_independence"])
        self.assertGreaterEqual(len(ds["cases"]), 40)

    def test_v2_contains_required_non_latin_scripts(self):
        ds = load_independent_dataset(DATASET_V2_PATH)
        scripts = {c.get("script") or script_of(c["query"]) for c in ds["cases"]}
        self.assertTrue(_NON_LATIN_SCRIPTS.issubset(scripts), scripts)
        cats = {c["category"] for c in ds["cases"]}
        for required in (
            "multilingual_alias",
            "disambiguation",
            "cross_region",
            "address_like",
            "unavailable_coverage",
            "negative",
        ):
            self.assertIn(required, cats)

    def test_refuses_circular_fixture_file(self):
        circular = {
            "dataset_kind": "source_derived",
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

    def test_in_test_corpus_is_not_loaded_from_the_v2_fixture(self):
        ds = load_independent_dataset(DATASET_V2_PATH)
        fixture_blob = DATASET_V2_PATH.read_text(encoding="utf-8")
        self.assertNotIn('"_CORPUS"', fixture_blob)
        # The corpus is a harness stub. It must not be produced by dumping
        # fixture cases into search hits, and scores from it are not live
        # Meridian index accuracy.
        self.assertTrue(all("query" not in row for row in _CORPUS))
        self.assertEqual(len(ds["cases"]), len({c["id"] for c in ds["cases"]}))

    def test_harness_against_in_test_corpus(self):
        report = evaluate_search(_corpus_search, DATASET_V2_PATH)
        self.assertEqual(report["dataset_kind"], "independent")
        self.assertEqual(report["dataset_id"], "meridian-independent-places-v2")
        # These floors exercise the harness against a stub corpus only.
        # They are not a live-index or product-accuracy claim.
        self.assertGreaterEqual(report["hit_at_1"], 0.90)
        self.assertGreaterEqual(report["mrr"], 0.90)
        self.assertEqual(report["negative_false_positive_rate"], 0.0)
        self.assertIn("by_script", report)
        self.assertIn("by_category", report)
        for script in _NON_LATIN_SCRIPTS:
            self.assertIn(script, report["by_script"])
            self.assertGreater(report["by_script"][script]["cases"], 0)
        self.assertGreater(report["by_category"]["multilingual_alias"]["cases"], 0)
        self.assertGreater(report["by_category"]["cross_region"]["cases"], 0)

        noisy = evaluate_search(
            lambda q, cc: [{"name": "Paris", "country_code": "FR", "lon": 2.35, "lat": 48.85, "score": 0.9}],
            DATASET_V2_PATH,
        )
        self.assertEqual(noisy["negative_false_positive_rate"], 1.0)

        empty = evaluate_search(lambda q, cc: [], DATASET_V2_PATH)
        self.assertEqual(empty["recall"], 0.0)
        self.assertEqual(empty["hit_at_1"], 0.0)

        original = list(_CORPUS)
        try:
            _CORPUS[:] = [row for row in original if row["name"] != "東京"]
            missing = evaluate_search(_corpus_search, DATASET_V2_PATH)
        finally:
            _CORPUS[:] = original
        self.assertLess(missing["recall"], report["recall"])

    def test_region_filter_keeps_gr_cases_and_negatives(self):
        ds = load_independent_dataset(DATASET_V2_PATH)
        scoped = [c for c in ds["cases"] if case_in_region_scope(c, ["GR"])]
        ids = {c["id"] for c in scoped}
        self.assertIn("gr-athina-exact", ids)
        self.assertIn("gr-saloniki-alias", ids)
        self.assertIn("unavail-thessaloniki-street", ids)
        self.assertIn("neg-greek-fiction", ids)
        self.assertIn("neg-athina-wrong-country", ids)
        self.assertNotIn("ru-moskva-exact", ids)
        self.assertNotIn("jp-tokyo-kanji", ids)
        self.assertNotIn("unavail-varanasi-street", ids)

    def test_region_filter_does_not_score_absent_countries_as_misses(self):
        full = evaluate_search(_corpus_search, DATASET_V2_PATH)
        original = list(_CORPUS)
        try:
            _CORPUS[:] = [row for row in original if row["country_code"] == "GR"]
            unfiltered = evaluate_search(_corpus_search, DATASET_V2_PATH)
            filtered = evaluate_search(
                _corpus_search, DATASET_V2_PATH, regions=["gr"])
        finally:
            _CORPUS[:] = original
        self.assertEqual(filtered["regions"], ["GR"])
        self.assertGreater(filtered["positives"], 0)
        self.assertEqual(filtered["recall"], 1.0)
        self.assertLess(unfiltered["recall"], full["recall"])
        self.assertGreater(filtered["recall"], unfiltered["recall"])
        self.assertIn("NEGATIVE", filtered["by_region"])
        self.assertNotIn("RU", filtered["by_region"])
        self.assertNotIn("JP", filtered["by_region"])

    def test_region_filter_rejects_empty_or_unknown_regions(self):
        with self.assertRaises(ValueError):
            evaluate_search(_corpus_search, DATASET_V2_PATH, regions=[])
        with self.assertRaises(ValueError):
            evaluate_search(_corpus_search, DATASET_V2_PATH, regions=["NEGATIVE"])
        with self.assertRaises(ValueError):
            evaluate_search(_corpus_search, DATASET_V2_PATH, regions=["ZZ"])


if __name__ == "__main__":
    unittest.main()
