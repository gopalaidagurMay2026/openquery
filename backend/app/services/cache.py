"""
In-memory TTL cache for query deduplication and response caching.
No Redis dependency — works standalone.
"""

import time
import hashlib
import json
from typing import Optional, Any
from dataclasses import dataclass, field


@dataclass
class CacheEntry:
    value: Any
    created_at: float
    ttl: int  # seconds
    hits: int = 0

    @property
    def is_expired(self) -> bool:
        return time.time() - self.created_at > self.ttl


class QueryCache:
    """TTL-based in-memory cache for query results."""

    def __init__(self, default_ttl: int = 3600, max_size: int = 1000):
        self._cache: dict[str, CacheEntry] = {}
        self._default_ttl = default_ttl
        self._max_size = max_size
        self._hits = 0
        self._misses = 0

    def _make_key(self, query: str, provider: str = "", context_key: str = "") -> str:
        """Create a deterministic cache key from query + provider + conversation context."""
        raw = f"{query.strip().lower()}|{provider}|{context_key}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def get(self, query: str, provider: str = "", context_key: str = "") -> Optional[Any]:
        """Get a cached result. Returns None if expired or missing."""
        key = self._make_key(query, provider, context_key)
        entry = self._cache.get(key)

        if entry is None:
            self._misses += 1
            return None

        if entry.is_expired:
            del self._cache[key]
            self._misses += 1
            return None

        entry.hits += 1
        self._hits += 1
        return entry.value

    def set(self, query: str, value: Any, provider: str = "", ttl: Optional[int] = None, context_key: str = ""):
        """Store a result in the cache."""
        # Evict oldest if at capacity
        if len(self._cache) >= self._max_size:
            oldest_key = min(self._cache, key=lambda k: self._cache[k].created_at)
            del self._cache[oldest_key]

        key = self._make_key(query, provider, context_key)
        self._cache[key] = CacheEntry(
            value=value,
            created_at=time.time(),
            ttl=ttl or self._default_ttl,
        )

    def invalidate(self, query: str, provider: str = "", context_key: str = "") -> bool:
        """Remove a specific entry from cache."""
        key = self._make_key(query, provider, context_key)
        if key in self._cache:
            del self._cache[key]
            return True
        return False

    def clear(self):
        """Clear all cached entries."""
        self._cache.clear()
        self._hits = 0
        self._misses = 0

    def stats(self) -> dict:
        """Return cache statistics."""
        total_requests = self._hits + self._misses
        hit_rate = (self._hits / total_requests * 100) if total_requests > 0 else 0
        return {
            "entries": len(self._cache),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate_pct": round(hit_rate, 1),
            "max_size": self._max_size,
        }


# Singleton
_cache: Optional[QueryCache] = None

def get_cache() -> QueryCache:
    global _cache
    if _cache is None:
        _cache = QueryCache(default_ttl=3600, max_size=1000)
    return _cache
