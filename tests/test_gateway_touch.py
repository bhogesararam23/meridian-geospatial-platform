"""Gateway bookkeeping that must not run on every request. No database."""
import inspect
import unittest

from meridian.gateway import auth
from meridian.gateway.server import access_control


class TouchThrottleTest(unittest.TestCase):
    def setUp(self):
        with auth._TOUCH_LOCK:
            auth._TOUCHED.clear()

    def test_second_touch_inside_the_window_is_skipped(self):
        self.assertTrue(auth.should_touch("k", now=100.0))
        self.assertFalse(auth.should_touch("k", now=120.0))
        self.assertTrue(auth.should_touch("k", now=160.0))

    def test_keys_are_independent(self):
        self.assertTrue(auth.should_touch("a", now=10.0))
        self.assertTrue(auth.should_touch("b", now=10.0))


class GatewayConnectionReleaseTest(unittest.TestCase):
    def test_proxy_does_not_keep_the_auth_connection(self):
        src = inspect.getsource(access_control)
        self.assertIn("Do not hold this connection", src)
        self.assertLess(src.index("conn.commit()"), src.index("open_request("))
        self.assertIn("meter = connect()", src)


if __name__ == "__main__":
    unittest.main()
