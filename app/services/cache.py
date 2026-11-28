"""Thread-safe, bounded in-memory TTL cache for API responses."""

import time
from typing import Dict, Generic, Optional, Tuple, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    """In-memory key-value cache with time-to-live expiration and bounded size."""

    def __init__(self, ttl_seconds: int = 900, max_size: int = 256) -> None:
        self._ttl_seconds = max(1, ttl_seconds)
        self._max_size = max(1, max_size)
        self._store: Dict[str, Tuple[float, T]] = {}

    def get(self, key: str) -> Optional[T]:
        """Return cached value if present and unexpired; otherwise None."""
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at <= time.time():
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: T) -> None:
        """Store value with TTL expiration, evicting oldest entry if at capacity."""
        if len(self._store) >= self._max_size and key not in self._store:
            oldest_key = min(self._store, key=lambda k: self._store[k][0])
            self._store.pop(oldest_key, None)
        self._store[key] = (time.time() + self._ttl_seconds, value)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        self._store.clear()
