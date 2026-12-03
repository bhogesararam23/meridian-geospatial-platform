#!/usr/bin/env python3
"""GEO-0007 E: normalization unit tests — pure, no DB required.

Covers the honesty contract: norm/fold/roman are distinct representations,
unsupported scripts degrade to None (never a fake Latin form), and prefix
keys stay bounded.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search import normalize as nz  # noqa: E402


class NormalizeTextTest(unittest.TestCase):
    def test_casefold_and_punct(self):
        self.assertEqual(nz.normalize_text("  New-York,  USA! "),
                         "new york usa")

    def test_nfc_and_casefold(self):
        # 'İ' casefolds to i + combining dot; NFKC-ish behavior via NFC
        self.assertEqual(nz.normalize_text("CAFÉ"), "café")
        self.assertEqual(nz.normalize_text("Straße"), "strasse")

    def test_empty(self):
        self.assertEqual(nz.normalize_text(""), "")
        self.assertEqual(nz.normalize_text(None), "")
        self.assertEqual(nz.normalize_text("!!!"), "")

    def test_fold_strips_marks(self):
        self.assertEqual(nz.fold_text("Café"), "cafe")
        self.assertEqual(nz.fold_text("Zürich"), "zurich")
        self.assertEqual(nz.fold_text("Москва"), "москва")

    def test_norm_and_fold_are_distinct(self):
        # fold is a fallback key — it must not destroy norm
        self.assertNotEqual(nz.normalize_text("Café"),
                            nz.fold_text("Café"))


class ScriptTest(unittest.TestCase):
    def test_latin(self):
        self.assertEqual(nz.script_of("France"), "latn")

    def test_cyrillic(self):
        self.assertEqual(nz.script_of("Россия"), "cyrl")

    def test_devanagari(self):
        self.assertEqual(nz.script_of("भारत"), "deva")

    def test_arabic(self):
        self.assertEqual(nz.script_of("مصر"), "arab")

    def test_punct_only(self):
        self.assertEqual(nz.script_of("123 !!!"), "zyyy")


class RomanizeTest(unittest.TestCase):
    def test_cyrillic(self):
        self.assertEqual(nz.romanize("Россия"), "rossiya")
        self.assertEqual(nz.romanize("Москва"), "moskva")

    def test_greek(self):
        self.assertEqual(nz.romanize("Ελλάδα"), "ellada")

    def test_unsupported_returns_none(self):
        # arabic, devanagari, hanzi: no table -> None, never a guess
        self.assertIsNone(nz.romanize("مصر"))
        self.assertIsNone(nz.romanize("भारत"))
        self.assertIsNone(nz.romanize(""))

    def test_latin_passthrough(self):
        # latin script has no roman table -> None (already roman)
        self.assertIsNone(nz.romanize("France"))

    def test_empty(self):
        self.assertIsNone(nz.romanize(""))
        self.assertIsNone(nz.romanize(None))


class NameFormTest(unittest.TestCase):
    def test_analyze_name(self):
        f = nz.analyze_name("Zürich", lang="de")
        self.assertIsNotNone(f)
        self.assertEqual(f.text, "Zürich")          # original preserved
        self.assertEqual(f.norm, "zürich")
        self.assertEqual(f.fold, "zurich")
        self.assertEqual(f.lang, "de")
        self.assertEqual(f.script, "latn")

    def test_analyze_name_rejects_empty(self):
        self.assertIsNone(nz.analyze_name(""))
        self.assertIsNone(nz.analyze_name("   "))
        self.assertIsNone(nz.analyze_name(None))

    def test_lang_fallback_from_script(self):
        f = nz.analyze_name("भारत")
        self.assertEqual(f.lang, "hi")   # deva -> hi (unambiguous)
        f2 = nz.analyze_name("Европа")
        self.assertEqual(f2.lang, "und")  # cyrl -> und (never guessed)


class PrefixTest(unittest.TestCase):
    def test_prefixes_bounded(self):
        keys = nz.token_prefixes("new york")
        self.assertIn("ne", keys)
        self.assertIn("new", keys)
        self.assertIn("yo", keys)
        self.assertIn("yor", keys)
        # no unbounded keys
        self.assertNotIn("new york", keys)
        self.assertTrue(all(len(k) <= 3 for k in keys))

    def test_short_tokens(self):
        keys = nz.token_prefixes("st petersburg")
        self.assertIn("st", keys)   # 2-char token contributes itself

    def test_empty(self):
        self.assertEqual(nz.token_prefixes(""), set())


if __name__ == "__main__":
    unittest.main()
