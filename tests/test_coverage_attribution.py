"""Coverage attribution must not clip served counts. No database."""
import inspect
import unittest

from meridian.coverage import attribution


class AttributionSqlTest(unittest.TestCase):
    def test_served_count_is_not_the_minimum_of_staged(self):
        src = inspect.getsource(attribution)
        self.assertIn("sum(sv)", src)
        self.assertIn("GREATEST(st - sv, 0)", src)
        self.assertNotIn("LEAST", src)


if __name__ == "__main__":
    unittest.main()
