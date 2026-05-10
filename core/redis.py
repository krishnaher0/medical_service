"""
core/redis.py
aioredis connection pool + FastAPI dependency.
Provides get_redis() for injection into route handlers and services.
"""
from __future__ import annotations

import logging
from typing import AsyncGenerator, Optional

import redis.asyncio as aioredis
from redis.asyncio import Redis

from core.config import settings

logger = logging.getLogger(__name__)

# Module-level pool — initialised once during lifespan startup
_redis_pool: Optional[Redis] = None  # type: ignore[type-arg]


async def init_redis() -> None:
    """
    Create the aioredis connection pool.
    Called once from the FastAPI lifespan context manager.
    """
    global _redis_pool

    logger.info("Connecting to Redis at %s …", settings.REDIS_URL)

    _redis_pool = aioredis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
        socket_connect_timeout=5,
        socket_timeout=5,
        retry_on_timeout=True,
    )

    # Verify connectivity
    await _redis_pool.ping()
    logger.info("Redis connection pool established.")


async def close_redis() -> None:
    """Close the Redis connection pool. Called from lifespan shutdown."""
    global _redis_pool
    if _redis_pool is not None:
        await _redis_pool.aclose()
        logger.info("Redis connection pool closed.")


def get_redis_pool() -> Redis:  # type: ignore[type-arg]
    """Return the active Redis pool (for use outside FastAPI DI)."""
    if _redis_pool is None:
        raise RuntimeError("Redis not initialised. Call init_redis() first.")
    return _redis_pool


async def get_redis() -> AsyncGenerator[Redis, None]:  # type: ignore[type-arg]
    """
    FastAPI dependency that yields the shared Redis pool.

    Usage:
        @router.get("/")
        async def handler(redis: Redis = Depends(get_redis)):
            await redis.set("key", "value")
    """
    if _redis_pool is None:
        raise RuntimeError("Redis not initialised. Call init_redis() first.")
    yield _redis_pool


# ── Utility helpers ────────────────────────────────────────────────────────────

async def redis_set_json(key: str, value: str, ttl_seconds: int | None = None) -> None:
    """Set a JSON string value with optional TTL."""
    pool = get_redis_pool()
    if ttl_seconds:
        await pool.setex(key, ttl_seconds, value)
    else:
        await pool.set(key, value)


async def redis_get_json(key: str) -> str | None:
    """Get a value by key, returns None if missing."""
    pool = get_redis_pool()
    return await pool.get(key)


async def redis_delete(key: str) -> None:
    """Delete a key."""
    pool = get_redis_pool()
    await pool.delete(key)


async def redis_incr_with_ttl(key: str, ttl_seconds: int) -> int:
    """
    Atomically increment a counter and set TTL on first creation.
    Used for rate limiting (OTP, etc.).
    Returns the new counter value.
    """
    pool = get_redis_pool()
    pipe = pool.pipeline()
    pipe.incr(key)
    pipe.expire(key, ttl_seconds)
    results = await pipe.execute()
    return int(results[0])


async def publish_event(channel: str, message: str) -> None:
    """Publish a message to a Redis pub/sub channel."""
    pool = get_redis_pool()
    await pool.publish(channel, message)
