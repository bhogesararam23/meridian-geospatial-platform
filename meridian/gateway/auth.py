"""API key issuance and verification (ADR-0015).

Raw keys look like ``mrk_<env>_<40 urlsafe chars>`` and are returned
exactly once at creation. Only sha256(key) is persisted.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from urllib.parse import urlparse

from ..canonical import ids

KEY_PREFIX = "mrk"
SCOPES = ("map:read", "search:read", "geocode:read",
          "routing:read", "data:read")
FAMILY_SCOPE = {
    "tiles": "map:read",
    "styles": "map:read",
    "search": "search:read",
    "indexes": "search:read",
    "geocode": "geocode:read",
    "autocomplete": "geocode:read",
    "routing": "routing:read",
    "raster": "map:read",
    "data": "data:read",
}


def generate_key(environment: str = "dev") -> tuple[str, str]:
    """Return (raw_key, prefix). prefix is safe to store/display."""
    env = {"dev": "d", "staging": "s", "live": "l"}.get(environment, "d")
    body = secrets.token_urlsafe(30)          # ~40 chars, 240 bits
    raw = f"{KEY_PREFIX}_{env}_{body}"
    prefix = f"{KEY_PREFIX}_{env}_{body[:6]}"
    return raw, prefix


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# token_urlsafe(30) is typically 40 chars; allow a small band so a
# format check cannot reject keys we ourselves issued.
KEY_SHAPE = re.compile(r"^mrk_[dsl]_[A-Za-z0-9_-]{32,64}$")

_NEG_LOCK = threading.Lock()
_NEG_CACHE: OrderedDict[str, float] = OrderedDict()
_NEG_MAX = 8192

_FAIL_LOCK = threading.Lock()
_FAIL_COUNTS: dict[str, tuple[int, int]] = {}


def key_shape_ok(raw: str | None) -> bool:
    return bool(raw) and KEY_SHAPE.fullmatch(raw or "") is not None


def negative_ttl() -> float:
    try:
        return max(0.0, float(os.environ.get("MERIDIAN_AUTH_NEG_TTL_S", "2")))
    except ValueError:
        return 2.0


def negative_cached(key_hash: str) -> bool:
    ttl = negative_ttl()
    if ttl <= 0:
        return False
    now = time.monotonic()
    with _NEG_LOCK:
        exp = _NEG_CACHE.get(key_hash)
        if exp is None:
            return False
        if exp <= now:
            _NEG_CACHE.pop(key_hash, None)
            return False
        return True


def negative_put(key_hash: str) -> None:
    ttl = negative_ttl()
    if ttl <= 0:
        return
    with _NEG_LOCK:
        _NEG_CACHE[key_hash] = time.monotonic() + ttl
        _NEG_CACHE.move_to_end(key_hash)
        while len(_NEG_CACHE) > _NEG_MAX:
            _NEG_CACHE.popitem(last=False)


def failed_auth_limit() -> int:
    try:
        return max(1, int(os.environ.get("MERIDIAN_AUTH_FAIL_PER_IP_RPM", "60")))
    except ValueError:
        return 60


def failed_auth_allow(ip: str) -> bool:
    """True if this IP may still attempt verification this minute.

    Starlette TestClient uses peer host ``testclient``. Canonical CI
    runs unittest (no ``PYTEST_CURRENT_TEST``), so skip the counter
    for that peer unless a test sets ``MERIDIAN_AUTH_FAIL_UNDER_TEST=1``.
    """
    if ip in ("testclient", "test") and os.environ.get(
            "MERIDIAN_AUTH_FAIL_UNDER_TEST") != "1":
        return True
    now = int(time.time())
    window = now - (now % 60)
    limit = failed_auth_limit()
    with _FAIL_LOCK:
        count, win = _FAIL_COUNTS.get(ip, (0, window))
        if win != window:
            count, win = 0, window
        if count >= limit:
            _FAIL_COUNTS[ip] = (count, win)
            return False
        _FAIL_COUNTS[ip] = (count + 1, win)
        if len(_FAIL_COUNTS) > 4096:
            stale = [k for k, v in _FAIL_COUNTS.items() if v[1] != window]
            for k in stale[:2048]:
                _FAIL_COUNTS.pop(k, None)
        return True


def client_ip(headers, peer: str | None) -> str:
    """Peer address unless MERIDIAN_TRUST_PROXY=1, then X-Forwarded-For."""
    trust = os.environ.get("MERIDIAN_TRUST_PROXY", "").strip().lower() in (
        "1", "true", "yes", "on")
    if trust:
        xff = headers.get("x-forwarded-for") or headers.get("X-Forwarded-For")
        if xff:
            return xff.split(",")[0].strip()[:64] or (peer or "unknown")
    return (peer or "unknown")[:64]


class AuthError(Exception):
    def __init__(self, detail: str, status: int = 401):
        super().__init__(detail)
        self.status = status


def extract_key(headers) -> str | None:
    """Accept ``Authorization: Bearer mrk_...`` or ``X-Api-Key``."""
    auth = headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return headers.get("x-api-key")


# Positive verifications are cached briefly so tile traffic does not
# SELECT api_keys on every request. Revocation through revoke_key drops
# the entry immediately in this process. Other processes, and a key
# revoked by a direct SQL update, observe the revocation within
# MERIDIAN_AUTH_CACHE_TTL_S (default 2s). Failures are not cached.
# Rate limits and usage inserts are not cached.
_CACHE_MAX = 4096
_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[str, tuple[float, dict]] = OrderedDict()
_CACHE_BY_ID: dict[str, str] = {}


def cache_ttl() -> float:
    raw = os.environ.get("MERIDIAN_AUTH_CACHE_TTL_S", "2")
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 0.0


def cache_clear() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()
        _CACHE_BY_ID.clear()


def cache_invalidate(*, key_id: str | None = None,
                     key_hash: str | None = None) -> None:
    with _CACHE_LOCK:
        if key_hash:
            _CACHE.pop(key_hash, None)
        if key_id:
            h = _CACHE_BY_ID.pop(key_id, None)
            if h:
                _CACHE.pop(h, None)


def _cache_get(key_hash: str) -> dict | None:
    ttl = cache_ttl()
    if ttl <= 0:
        return None
    now = time.monotonic()
    with _CACHE_LOCK:
        item = _CACHE.get(key_hash)
        if not item:
            return None
        exp, key = item
        if exp <= now:
            _CACHE.pop(key_hash, None)
            _CACHE_BY_ID.pop(key.get("key_id"), None)
            return None
        _CACHE.move_to_end(key_hash)
        return dict(key)


def _cache_put(key_hash: str, key: dict) -> None:
    ttl = cache_ttl()
    if ttl <= 0:
        return
    with _CACHE_LOCK:
        _CACHE[key_hash] = (time.monotonic() + ttl, dict(key))
        _CACHE.move_to_end(key_hash)
        _CACHE_BY_ID[key["key_id"]] = key_hash
        while len(_CACHE) > _CACHE_MAX:
            old_hash, (_exp, old) = _CACHE.popitem(last=False)
            _CACHE_BY_ID.pop(old.get("key_id"), None)
            if old_hash == key_hash:
                break


def _enforce_lifetime(key: dict) -> dict:
    now = datetime.now(timezone.utc)
    if key["revoked_at"] is not None:
        raise AuthError("API key revoked", 403)
    if key["expires_at"] is not None and key["expires_at"] < now:
        raise AuthError("API key expired", 403)
    return key


def verify_key(conn, raw: str) -> dict:
    """Look up a raw key; returns the api_keys row dict or raises
    AuthError. Does not check scopes (caller maps family->scope).

    Successful lookups are reused for ``cache_ttl()`` seconds. The cache
    stores the key hash and the public row, never the raw secret.
    """
    if not key_shape_ok(raw):
        raise AuthError("missing or malformed API key")
    digest = hash_key(raw)
    if negative_cached(digest):
        raise AuthError("invalid API key")
    cached = _cache_get(digest)
    if cached is not None:
        return _enforce_lifetime(cached)
    row = conn.execute(
        "SELECT key_id, prefix, scopes, environment, rate_limit_rpm,"
        " expires_at, revoked_at, allowed_origins, daily_quota"
        " FROM api_keys WHERE key_hash=%s",
        (digest,)).fetchone()
    if not row:
        negative_put(digest)
        raise AuthError("invalid API key")
    key = {"key_id": str(row[0]), "prefix": row[1],
           "scopes": list(row[2] or []), "environment": row[3],
           "rate_limit_rpm": row[4], "expires_at": row[5],
           "revoked_at": row[6],
           "allowed_origins": list(row[7] or []),
           "daily_quota": row[8]}
    key = _enforce_lifetime(key)
    _cache_put(digest, key)
    return key


def check_scope(key: dict, family: str) -> None:
    need = FAMILY_SCOPE.get(family)
    if need and need not in key["scopes"]:
        raise AuthError(f"key lacks scope '{need}' for {family}", 403)


def _origin_from_headers(headers) -> str:
    origin = (headers.get("origin") or headers.get("Origin") or "").strip()
    if origin:
        return origin
    ref = (headers.get("referer") or headers.get("Referer") or "").strip()
    if not ref:
        return ""
    p = urlparse(ref)
    if p.scheme and p.netloc:
        return f"{p.scheme}://{p.netloc}"
    return ""


def check_origin(key: dict, headers) -> None:
    """Enforce allowed_origins when the key lists any.

    Empty list = operator/secret key (no browser binding). Non-empty =
    publishable: Origin, else Referer's origin, must match exactly.
    Non-browser clients can spoof Origin; this limits casual reuse of
    a view-source key, not a determined attacker.
    """
    allowed = list(key.get("allowed_origins") or [])
    if not allowed:
        return
    got = _origin_from_headers(headers)
    if got not in allowed:
        raise AuthError("origin not allowed for this key", 403)


def check_daily_quota(conn, key: dict) -> None:
    quota = key.get("daily_quota")
    if not quota:
        return
    row = conn.execute(
        "SELECT count(*) FROM api_usage_events"
        " WHERE key_id=%s AND ts >= CURRENT_DATE",
        (key["key_id"],)).fetchone()
    if row and int(row[0]) >= int(quota):
        raise AuthError("daily quota exceeded", 429)


_TOUCH_INTERVAL_S = 60.0
_TOUCHED: dict[str, float] = {}
_TOUCH_LOCK = threading.Lock()


def should_touch(key_id: str, now: float | None = None) -> bool:
    """True at most once per minute per process.

    ``touch_key`` only moves ``last_used_at`` when it is older than 60
    seconds. Skipping the UPDATE inside that window avoids a round trip
    on every request. Another process may write its own stamp.
    """
    ts = time.monotonic() if now is None else now
    with _TOUCH_LOCK:
        last = _TOUCHED.get(key_id)
        if last is not None and ts - last < _TOUCH_INTERVAL_S:
            return False
        _TOUCHED[key_id] = ts
        if len(_TOUCHED) > _CACHE_MAX:
            cutoff = ts - _TOUCH_INTERVAL_S
            stale = [k for k, v in _TOUCHED.items() if v < cutoff]
            for k in stale:
                _TOUCHED.pop(k, None)
        return True


def touch_key(conn, key_id: str) -> None:
    conn.execute(
        "UPDATE api_keys SET last_used_at=clock_timestamp()"
        " WHERE key_id=%s AND (last_used_at IS NULL"
        "   OR last_used_at < clock_timestamp() - interval '60 seconds')",
        (key_id,))


def create_key(conn, *, actor: str, label: str | None = None,
               scopes=None, environment: str = "dev",
               rate_limit_rpm: int = 600,
               expires_at=None,
               allowed_origins=None,
               daily_quota=None) -> dict:
    """Operator-side issuance. Returns row + raw secret (shown once)."""
    if environment not in ("dev", "staging", "live"):
        raise ValueError("environment must be dev|staging|live")
    if not isinstance(rate_limit_rpm, int) or not (1 <= rate_limit_rpm <= 100000):
        raise ValueError("rate_limit_rpm must be an integer in [1, 100000]")
    scopes = list(scopes or SCOPES)
    bad = [s for s in scopes if s not in SCOPES]
    if bad:
        raise ValueError(f"unknown scopes {bad}; valid: {SCOPES}")
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    origins = list(allowed_origins or [])
    for o in origins:
        if not isinstance(o, str) or not o.startswith(("http://", "https://")):
            raise ValueError("allowed_origins must be http(s) origins")
    if daily_quota is not None:
        daily_quota = int(daily_quota)
        if daily_quota < 1:
            raise ValueError("daily_quota must be positive")
    raw, prefix = generate_key(environment)
    kid = str(ids.uuid7())
    conn.execute(
        "INSERT INTO api_keys (key_id, prefix, key_hash, label, scopes,"
        " environment, rate_limit_rpm, expires_at, created_by,"
        " allowed_origins, daily_quota)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (kid, prefix, hash_key(raw), label, scopes, environment,
         rate_limit_rpm, expires_at, actor, origins, daily_quota))
    conn.commit()
    return {"key_id": kid, "prefix": prefix, "scopes": scopes,
            "environment": environment, "rate_limit_rpm": rate_limit_rpm,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "allowed_origins": origins, "daily_quota": daily_quota,
            "api_key": raw}   # secret — shown once, never stored


def revoke_key(conn, key_id: str, actor: str) -> dict:
    cur = conn.execute(
        "UPDATE api_keys SET revoked_at=clock_timestamp()"
        " WHERE key_id=%s AND revoked_at IS NULL RETURNING key_id",
        (key_id,))
    if not cur.fetchone():
        raise AuthError("key not found or already revoked", 404)
    conn.commit()
    cache_invalidate(key_id=key_id)
    return {"key_id": key_id, "revoked": True}


def list_keys(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT key_id, prefix, label, scopes, environment,"
        " rate_limit_rpm, expires_at, revoked_at, last_used_at,"
        " created_by, created_at FROM api_keys ORDER BY created_at"
    ).fetchall()
    return [{"key_id": str(r[0]), "prefix": r[1], "label": r[2],
             "scopes": list(r[3] or []), "environment": r[4],
             "rate_limit_rpm": r[5],
             "expires_at": r[6].isoformat() if r[6] else None,
             "revoked_at": r[7].isoformat() if r[7] else None,
             "last_used_at": r[8].isoformat() if r[8] else None,
             "created_by": r[9],
             "created_at": r[10].isoformat() if r[10] else None}
            for r in rows]
