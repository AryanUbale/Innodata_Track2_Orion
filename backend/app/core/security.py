"""Lightweight write protection, identifier validation, and abuse throttling."""

from __future__ import annotations

import re
import secrets
import threading
import time
from collections import deque

from fastapi import Header, HTTPException, Request, status

from app.core.config import get_settings


_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def ensure_safe_identifier(value: str, label: str = "identifier") -> str:
    """Reject path segments that could escape the dataset workspace.

    Dataset/scene/run identifiers are interpolated into filesystem paths, so
    allow only a conservative alphanumeric/underscore/dash alphabet.
    """
    if not value or not _IDENTIFIER_RE.fullmatch(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid {label} '{value}'. Use 1-64 characters: letters, digits, "
                "underscore or dash (must start with a letter or digit)."
            ),
        )
    return value


def require_write_access(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Require an API key for mutating endpoints when one is configured.

    Read-only dashboard endpoints stay open so the lab remains explorable; set
    ``SITEGUARD_API_KEY`` to protect expensive POST endpoints in shared setups.
    """
    configured = get_settings().api_key
    if not configured:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid X-API-Key header is required for this operation.",
            headers={"WWW-Authenticate": "ApiKey"},
        )


_rate_buckets: dict[str, deque[float]] = {}
_rate_lock = threading.Lock()
_RATE_WINDOW_SECONDS = 60.0


def enforce_rate_limit(request: Request) -> None:
    """Apply a per-client, per-endpoint sliding-window rate limit.

    This intentionally lives in-process: it is a safety valve for accidental
    double-clicks and runaway polling, not a distributed quota system.
    """
    limit = get_settings().rate_limit_per_minute
    if limit <= 0:
        return

    client = request.client.host if request.client else "unknown"
    key = f"{client}:{request.url.path}"
    now = time.monotonic()

    with _rate_lock:
        if len(_rate_buckets) > 10_000:
            _rate_buckets.clear()
        bucket = _rate_buckets.setdefault(key, deque())
        while bucket and now - bucket[0] >= _RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(_RATE_WINDOW_SECONDS - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({limit}/minute). Retry in {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)
