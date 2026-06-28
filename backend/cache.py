"""
CACHING LAYER (v3.0.0)
========================
Provides two complementary caching mechanisms:

    1. LRU cache for the FAISS retriever
       - identical queries don't re-encode or re-search.
       - keyed by (query, top_k).

    2. Flask-Caching for HTTP responses
       - whole /chat responses are memoised for short TTL.
       - automatically uses Redis if REDIS_URL is set, otherwise
         falls back to the in-process SimpleCache (works on
         every free-tier deploy with zero setup).

Backwards compatibility:
    - Default backend is unchanged (SimpleCache).
    - To enable Redis: set `REDIS_URL=redis://...` or `CACHE_TYPE=RedisCache`.
    - Missing Redis server falls back to SimpleCache with a warning.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from flask_caching import Cache


log = logging.getLogger("netflix-rag.cache")


# ---------------------------------------------------------------------------
# 1. Retriever-level LRU cache (in-process)
# ---------------------------------------------------------------------------
class LRURetrieverCache:
    """
    Bounded LRU cache for FAISS search results.

    Why we need this:
        - Sentence-Transformers encodes in ~30-80 ms per query.
        - On a popular demo, the same question is asked many times.
        - We can short-circuit identical (query, top_k) calls.
    """

    def __init__(self, maxsize: int = 512):
        self.maxsize = maxsize
        self._cache: Dict[Any, Any] = {}
        self._hits = 0
        self._misses = 0

    def get(self, query: str, top_k: int):
        key = (query.strip().lower(), int(top_k))
        if key in self._cache:
            self._hits += 1
            return self._cache[key]
        self._misses += 1
        return None

    def set(self, query: str, top_k: int, value: Any) -> None:
        key = (query.strip().lower(), int(top_k))
        if len(self._cache) >= self.maxsize:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = value

    def stats(self) -> Dict[str, int]:
        return {
            "hits":    self._hits,
            "misses":  self._misses,
            "size":    len(self._cache),
            "maxsize": self.maxsize,
        }

    def clear(self) -> None:
        self._cache.clear()
        self._hits = self._misses = 0


_retriever_cache: Optional[LRURetrieverCache] = None


def get_retriever_cache() -> LRURetrieverCache:
    global _retriever_cache
    if _retriever_cache is None:
        _retriever_cache = LRURetrieverCache(
            maxsize=int(os.getenv("RETRIEVER_CACHE_SIZE", 512))
        )
    return _retriever_cache


# ---------------------------------------------------------------------------
# 2. Flask-Caching (HTTP response cache)
# ---------------------------------------------------------------------------
_cache: Optional[Cache] = None


def _redis_host(url: str) -> str:
    if not url:
        return "localhost"
    try:
        return url.split("://", 1)[1].split(":", 1)[0].split("/", 1)[0]
    except Exception:  # noqa: BLE001
        return "localhost"


def _redis_port(url: str) -> int:
    if not url:
        return 6379
    try:
        return int(url.split(":", 2)[2].split("/", 1)[0])
    except Exception:  # noqa: BLE001
        return 6379


def init_cache(app) -> Cache:
    """Attach Flask-Caching to the Flask app.

    Selection order:
        1. If REDIS_URL or CACHE_TYPE=RedisCache → try RedisCache; fall
           back to SimpleCache if Redis is unreachable.
        2. Otherwise SimpleCache (zero-config, in-memory).
    """
    global _cache
    if _cache is not None:
        return _cache

    ttl = int(os.getenv("CACHE_TTL", 300))

    redis_url = os.getenv("REDIS_URL", "").strip()
    want_redis = bool(redis_url) or os.getenv("CACHE_TYPE", "").lower() == "rediscache"

    if want_redis:
        try:
            import redis  # noqa: F401
            config = {
                "CACHE_TYPE":           "RedisCache",
                "CACHE_REDIS_HOST":     _redis_host(redis_url),
                "CACHE_REDIS_PORT":     _redis_port(redis_url),
                "CACHE_REDIS_URL":      redis_url,
                "CACHE_DEFAULT_TIMEOUT": ttl,
                "CACHE_KEY_PREFIX":     "nflxrag_",
            }
            cache = Cache(config=config)
            cache.init_app(app)
            # Probe — if Redis isn't actually reachable, fall back.
            try:
                with app.app_context():
                    cache.set("__nflx_health__", "1", timeout=5)
                    cache.get("__nflx_health__")
            except Exception as exc:  # noqa: BLE001
                log.warning("Redis unreachable (%s). Falling back to SimpleCache.", exc)
                cache = _simple_cache(ttl)
            _cache = cache
            log.info("Flask-Cache initialised: RedisCache (ttl=%ss)", ttl)
            return _cache
        except Exception as exc:  # noqa: BLE001
            log.warning("Redis setup failed (%s). Falling back to SimpleCache.", exc)

    _cache = _simple_cache(ttl)
    log.info("Flask-Cache initialised: SimpleCache (ttl=%ss)", ttl)
    return _cache


def _simple_cache(ttl: int) -> Cache:
    return Cache(config={
        "CACHE_TYPE":            "SimpleCache",
        "CACHE_DEFAULT_TIMEOUT": ttl,
        "CACHE_KEY_PREFIX":      "nflxrag_",
    })


def get_cache() -> Optional[Cache]:
    return _cache


# ---------------------------------------------------------------------------
# Decorator helpers
# ---------------------------------------------------------------------------
def cached_search(retriever_method):
    """Decorator: cache `retriever.search(query, top_k)` calls."""
    def wrapper(self, query: str, top_k: int = 5, *args, **kwargs):
        cache = get_retriever_cache()
        cached = cache.get(query, top_k)
        if cached is not None:
            return cached
        result = retriever_method(self, query, top_k, *args, **kwargs)
        cache.set(query, top_k, result)
        return result
    wrapper.__name__ = retriever_method.__name__
    return wrapper
