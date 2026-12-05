"""Exceptions raised by the Meridian client."""
from __future__ import annotations


class MeridianError(Exception):
    """The gateway answered with an error status (or a refused redirect)."""

    def __init__(self, status: int, code: str, message: str,
                 request_id: str | None = None):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id


class MeridianTimeoutError(MeridianError):
    def __init__(self, timeout: float):
        super().__init__(0, "timeout", f"request timed out after {timeout}s")


class MeridianChecksumError(MeridianError):
    """A downloaded artifact did not match its published SHA-256."""

    def __init__(self, expected: str, actual: str):
        super().__init__(0, "checksum_mismatch",
                         f"expected sha256 {expected}, got {actual}")
        self.expected, self.actual = expected, actual
