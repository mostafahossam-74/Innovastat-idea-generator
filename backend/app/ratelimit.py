"""Small in-memory rate limiter for the public endpoints (sign-in, sign-up, password reset, reply links).

Counts are kept per process, so with several API processes each has its own count. That is enough to
stop password guessing and form spam on one server; behind several servers, add a limit at the proxy too.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .config import get_settings

_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _hits.clear()


def _prune(q: deque, window: int, now: float) -> None:
    while q and q[0] <= now - window:
        q.popleft()


def check(bucket: str, key: str, limit: int, window: int, record: bool = True) -> None:
    """Raise 429 if `key` already used `bucket` `limit` times in the last `window` seconds."""
    if not get_settings().rate_limit_enabled:
        return
    now = time.monotonic()
    with _lock:
        q = _hits[(bucket, key)]
        _prune(q, window, now)
        if len(q) >= limit:
            wait = max(1, int(q[0] + window - now))
            minutes = max(1, round(wait / 60))
            raise HTTPException(429, f"Too many attempts. Please try again in about {minutes} minute{'s' if minutes != 1 else ''}.",
                                headers={"Retry-After": str(wait)})
        if record:
            q.append(now)


def record(bucket: str, key: str) -> None:
    with _lock:
        _hits[(bucket, key)].append(time.monotonic())


def clear(bucket: str, key: str) -> None:
    with _lock:
        _hits.pop((bucket, key), None)


def client_ip(request: Request) -> str:
    # Behind a proxy, run uvicorn with --proxy-headers so this is the visitor's address, not the proxy's.
    return request.client.host if request.client else "unknown"


def limit(bucket: str, limit_: int, window: int):
    """FastAPI dependency: at most `limit_` requests per `window` seconds from one address."""
    def dep(request: Request) -> None:
        check(bucket, client_ip(request), limit_, window)
    return dep
