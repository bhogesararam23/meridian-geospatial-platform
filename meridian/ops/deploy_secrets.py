"""Deploy-time secret strength checks (#19).

When ``MERIDIAN_DEPLOY_SECRET_GUARDS`` is enabled (set in
``docker-compose.deploy.yml``), the gateway and ``db migrate`` refuse
to start with short or example placeholder credentials.
"""
from __future__ import annotations

import os
import re

GUARDS_ENV = "MERIDIAN_DEPLOY_SECRET_GUARDS"
MIN_SECRET_LEN = 32

# Published examples and common unsafe defaults (case-insensitive).
KNOWN_WEAK_VALUES = frozenset({
    "change-me-local-dev",
    "change-me-admin-token",
    "change-me",
    "ci-only-not-a-secret",
})

_GENERATE_ME = re.compile(
    r"change[_-]?me[_-]?generate[_-]?with[_-]?openssl",
    re.IGNORECASE,
)


def guards_enabled() -> bool:
    return os.environ.get(GUARDS_ENV, "").strip().lower() in (
        "1", "true", "yes", "on",
    )


def secret_policy_violation(
        name: str,
        value: str | None,
        *,
        min_len: int = MIN_SECRET_LEN,
) -> str | None:
    """Return an error message, or None when the value is acceptable."""
    if not guards_enabled():
        return None
    if value is None or not str(value).strip():
        return f"{name} must be set when {GUARDS_ENV} is enabled"
    raw = str(value)
    norm = raw.strip().lower()
    if norm in KNOWN_WEAK_VALUES:
        return (
            f"{name} must not use a published example or placeholder value"
        )
    if _GENERATE_ME.search(raw):
        return (
            f"{name} still uses the .env.deploy.example marker; generate a "
            "real secret (e.g. openssl rand -hex 32)"
        )
    if len(raw) < min_len:
        return (
            f"{name} must be at least {min_len} characters for deployment"
        )
    return None


def check_admin_token_for_startup(token: str | None) -> str | None:
    return secret_policy_violation("MERIDIAN_ADMIN_TOKEN", token)


def check_pg_password_for_startup(password: str | None) -> str | None:
    return secret_policy_violation("MERIDIAN_PG_PASSWORD", password)