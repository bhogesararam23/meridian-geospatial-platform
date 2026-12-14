"""Deploy secret guards (#19)."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from meridian.ops import deploy_secrets as ds


class DeploySecretsTests(unittest.TestCase):
    def test_guards_off_allows_placeholders(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(ds.GUARDS_ENV, None)
            self.assertIsNone(ds.check_admin_token_for_startup("change-me-admin-token"))

    def test_guards_on_rejects_placeholder(self):
        token = "a" * 40
        with patch.dict(os.environ, {ds.GUARDS_ENV: "1"}):
            self.assertIsNone(ds.check_admin_token_for_startup(token))
            bad = ds.check_admin_token_for_startup("change-me-admin-token")
            self.assertIsNotNone(bad)
            self.assertIn("placeholder", bad.lower())

    def test_guards_on_rejects_short(self):
        with patch.dict(os.environ, {ds.GUARDS_ENV: "true"}):
            bad = ds.check_admin_token_for_startup("short-but-not-example-value")
            self.assertIsNotNone(bad)
            self.assertIn("32", bad)

    def test_guards_on_rejects_generate_me_marker(self):
        with patch.dict(os.environ, {ds.GUARDS_ENV: "1"}):
            sample = "CHANGE_ME_GENERATE_WITH_openssl_rand_hex_32"
            bad = ds.check_pg_password_for_startup(sample)
            self.assertIsNotNone(bad)
            self.assertIn("openssl", bad.lower())