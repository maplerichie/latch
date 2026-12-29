import threading
import time
from collections import defaultdict, deque

import redis
from fastapi import Request

from app.config import get_settings
from app.errors import api_error

_memory: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def rate_limit(request: Request, bucket: str, limit: int, window_seconds: int) -> None:
    identity = request.client.host if request.client else "unknown"
    key = f"rate:{bucket}:{identity}"
    try:
        client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.25)
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
        if count > limit:
            raise api_error(429, "rate_limited", "Too many attempts. Wait a moment and try again.")
        return
    except redis.RedisError:
        pass

    now = time.monotonic()
    with _lock:
        entries = _memory[key]
        while entries and entries[0] <= now - window_seconds:
            entries.popleft()
        if len(entries) >= limit:
            raise api_error(429, "rate_limited", "Too many attempts. Wait a moment and try again.")
        entries.append(now)
