"""review #195 / I2-3: Sentinel-2 offset resolution must consult the
authoritative earthsearch:boa_offset_applied item property, not just
raster:bands.offset (unreliable — Element84 earth-search issue #71)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.raster.s2_offset import resolve_s2_offset  # noqa: E402


class S2OffsetResolutionTest(unittest.TestCase):
    DECLARED = -0.1   # sentinel-2-l2a raster:bands.offset (scale 1e-4)

    def test_offset_applied_flag_true_means_zero_effective_offset(self):
        r = resolve_s2_offset({"earthsearch:boa_offset_applied": True},
                              self.DECLARED)
        self.assertEqual(r["used"], 0.0)
        self.assertEqual(r["expected"], 0.0)
        self.assertIn("boa_offset_applied", r["evidence"])

    def test_offset_applied_flag_false_means_declared_offset_applies(self):
        r = resolve_s2_offset({"earthsearch:boa_offset_applied": False},
                              self.DECLARED)
        self.assertEqual(r["used"], self.DECLARED)
        self.assertEqual(r["expected"], self.DECLARED)

    def test_missing_flag_falls_back_to_processing_baseline(self):
        # baseline >= 04.00 introduced the +1000 DN bias → declared offset
        r = resolve_s2_offset({"s2:processing_baseline": "05.13"},
                              self.DECLARED)
        self.assertEqual(r["used"], self.DECLARED)
        self.assertIn("processing_baseline", r["evidence"])
        # baseline < 04.00 never had the bias → no offset
        r = resolve_s2_offset({"s2:processing_baseline": "03.01"},
                              self.DECLARED)
        self.assertEqual(r["used"], 0.0)

    def test_no_signal_at_all_is_used_but_marked_unverified(self):
        r = resolve_s2_offset({}, self.DECLARED)
        self.assertEqual(r["used"], self.DECLARED)   # unchanged behaviour…
        self.assertIsNone(r["expected"])
        self.assertEqual(r["evidence"], "unverified")  # …but honestly flagged

    def test_assume_offset_matching_evidence_is_accepted(self):
        r = resolve_s2_offset({"earthsearch:boa_offset_applied": True},
                              self.DECLARED, assume_offset=0.0)
        self.assertEqual(r["used"], 0.0)

    def test_assume_offset_contradicting_flag_is_refused(self):
        # the pilot's --assume-offset 0 is now *verified* when the flag says
        # applied; an assume that contradicts the flag must not pass silently
        with self.assertRaises(ValueError) as cm:
            resolve_s2_offset({"earthsearch:boa_offset_applied": False},
                              self.DECLARED, assume_offset=0.0)
        self.assertIn("contradicts", str(cm.exception))
        with self.assertRaises(ValueError):
            resolve_s2_offset({"earthsearch:boa_offset_applied": True},
                              self.DECLARED, assume_offset=-0.1)

    def test_assume_offset_allowed_when_evidence_absent(self):
        # unverified items may still be overridden by an analyst, recorded
        r = resolve_s2_offset({}, self.DECLARED, assume_offset=0.0)
        self.assertEqual(r["used"], 0.0)
        self.assertEqual(r["evidence"], "unverified")


if __name__ == "__main__":
    unittest.main()
