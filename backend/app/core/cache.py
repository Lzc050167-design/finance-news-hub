"""Redis cache layer for frequently accessed data."""
import json
from datetime import datetime
from typing import Any, Optional

import redis.asyncio as aioredis

from app.core.config import settings
from app.core.logging import logger

# Global Redis client (initialized on first use)
_redis_client: Optional[aioredis.Redis] = None


async def get_redis() -> Optional[aioredis.Redis]:
    """Get or create the Redis client. Returns None if Redis is not configured.
    Automatically retries connection if previous attempt failed."""
    global _redis_client
    if _redis_client is None and settings.REDIS_URL:
        try:
            _redis_client = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=3,
                retry_on_timeout=True,
            )
            # Test connection
            await _redis_client.ping()
            logger.info("Redis cache connected: {}", settings.REDIS_URL)
        except Exception as exc:
            logger.warning("Redis connection failed, caching disabled: {}", exc)
            _redis_client = None
    return _redis_client


async def cache_get(key: str) -> Optional[Any]:
    """Get a value from cache. Returns None if not found or cache unavailable."""
    global _redis_client
    r = await get_redis()
    if r is None:
        return None
    try:
        raw = await r.get(key)
        if raw is not None:
            return json.loads(raw)
    except aioredis.ConnectionError:
        logger.warning("Redis connection lost, resetting client for reconnect")
        _redis_client = None
    except Exception as exc:
        logger.debug("Cache get failed for key={}: {}", key, exc)
    return None


async def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> None:
    """Set a value in cache with TTL. Silently fails if cache unavailable."""
    global _redis_client
    r = await get_redis()
    if r is None:
        return
    try:
        await r.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except aioredis.ConnectionError:
        logger.warning("Redis connection lost, resetting client for reconnect")
        _redis_client = None
    except Exception as exc:
        logger.debug("Cache set failed for key={}: {}", key, exc)


async def cache_delete(key: str) -> None:
    """Delete a cache key. Silently fails if cache unavailable."""
    r = await get_redis()
    if r is None:
        return
    try:
        await r.delete(key)
    except Exception as exc:
        logger.debug("Cache delete failed for key={}: {}", key, exc)


async def cache_delete_pattern(pattern: str) -> None:
    """Delete all keys matching a pattern. Silently fails if cache unavailable."""
    r = await get_redis()
    if r is None:
        return
    try:
        cursor = 0
        while True:
            cursor, keys = await r.scan(cursor, match=pattern, count=100)
            if keys:
                await r.delete(*keys)
            if cursor == 0:
                break
    except Exception as exc:
        logger.debug("Cache delete pattern failed for pattern={}: {}", pattern, exc)


# Cache key helpers
def news_list_key(page: int, page_size: int, category: str = None, source_id: int = None, sort: str = "published_desc") -> str:
    parts = [f"news:list:{page}:{page_size}:{sort}"]
    if category:
        parts.append(f"cat:{category}")
    if source_id:
        parts.append(f"src:{source_id}")
    return ":".join(parts)


def recommendations_key(user_id: int, limit: int = 10) -> str:
    return f"rec:user:{user_id}:limit:{limit}"


def news_detail_key(news_id: int) -> str:
    return f"news:detail:{news_id}"
