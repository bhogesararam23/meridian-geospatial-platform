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
        from meridian.gateway import server as gw
        sync = inspect.getsource(gw._sync_auth)
        mid = inspect.getsource(access_control)
        self.assertIn("Do not hold this connection", sync)
        self.assertIn("run_in_threadpool", mid)
        self.assertIn("USAGE.enqueue", mid)
        self.assertNotIn("meter = connect()", mid)
        self.assertLess(mid.index("run_in_threadpool"), mid.index("open_request("))


if __name__ == "__main__":
    unittest.main()
