"""Redis-backed rate limiter for multi-process deployments.

Falls back to in-memory limiting when Redis is unavailable.
"""
import asyncio
import time
from collections import defaultdict
from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from app.core.cache import get_redis
from app.core.deps import get_current_user
from app.core.logging import logger
from app.models.user import User


# ---------------------------------------------------------------------------
# Lua scripts for atomic Redis operations
# ---------------------------------------------------------------------------

# Sliding-window rate limiter: prune old entries, count, add if under limit.
# Returns 1 if allowed, 0 if denied.
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local cutoff = now - window
redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local count = redis.call('ZCARD', key)
if count >= limit then
    return 0
end
redis.call('ZADD', key, now, now .. '-' .. math.random(1000000))
redis.call('EXPIRE', key, window)
return 1
"""

# Login failure recorder: add timestamp, prune old, lock if threshold hit.
# Returns remaining attempts (0 = locked).
_LOGIN_FAILURE_LUA = """
local fail_key = KEYS[1]
local lock_key = KEYS[2]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local max_fail = tonumber(ARGV[3])
local cutoff = now - window
redis.call('ZREMRANGEBYSCORE', fail_key, '-inf', cutoff)
redis.call('ZADD', fail_key, now, now .. '-' .. math.random(1000000))
redis.call('EXPIRE', fail_key, window)
local count = redis.call('ZCARD', fail_key)
if count >= max_fail then
    redis.call('SET', lock_key, '1', 'EX', window)
end
return math.max(0, max_fail - count)
"""


# ---------------------------------------------------------------------------
# Redis sliding-window rate limiter (keyed by user ID)
# ---------------------------------------------------------------------------

class RedisRateLimiter:
    """Sliding-window rate limiter backed by Redis sorted sets.

    Each user gets *max_tokens* requests per *window_seconds*.
    Works across multiple processes / gunicorn workers.
    """

    def __init__(self, max_tokens: int = 10, window_seconds: int = 60, prefix: str = "rl"):
        self.max_tokens = max_tokens
        self.window_seconds = window_seconds
        self.prefix = prefix
        # In-memory fallback when Redis is unavailable
        self._mem_buckets: dict[int, list[float]] = defaultdict(list)
        self._mem_lock = asyncio.Lock()

    def _key(self, user_id: int) -> str:
        return f"{self.prefix}:user:{user_id}"

    async def check(self, user_id: int) -> bool:
        r = await get_redis()
        if r is None:
            return await self._mem_check(user_id)
        try:
            now = time.time()
            result = await r.eval(
                _SLIDING_WINDOW_LUA, 1, self._key(user_id),
                now, self.window_seconds, self.max_tokens,
            )
            return result == 1
        except Exception as exc:
            logger.debug("Redis rate limiter error, using memory fallback: {}", exc)
            return await self._mem_check(user_id)

    async def _mem_check(self, user_id: int) -> bool:
        async with self._mem_lock:
            now = time.monotonic()
            cutoff = now - self.window_seconds
            self._mem_buckets[user_id] = [t for t in self._mem_buckets[user_id] if t > cutoff]
            if len(self._mem_buckets[user_id]) >= self.max_tokens:
                return False
            self._mem_buckets[user_id].append(now)
            return True


# ---------------------------------------------------------------------------
# Redis IP-based sliding-window rate limiter (for unauthenticated endpoints)
# ---------------------------------------------------------------------------

class RedisIPRateLimiter:
    """Sliding-window rate limiter keyed by client IP.

    Used for endpoints where the user is not yet authenticated (e.g. signup).
    """

    def __init__(self, max_tokens: int = 3, window_seconds: int = 3600, prefix: str = "rl:ip"):
        self.max_tokens = max_tokens
        self.window_seconds = window_seconds
        self.prefix = prefix
        self._mem_buckets: dict[str, list[float]] = defaultdict(list)
        self._mem_lock = asyncio.Lock()

    def _key(self, ip: str) -> str:
        return f"{self.prefix}:{ip}"

    async def check(self, ip: str) -> bool:
        r = await get_redis()
        if r is None:
            return await self._mem_check(ip)
        try:
            now = time.time()
            result = await r.eval(
                _SLIDING_WINDOW_LUA, 1, self._key(ip),
                now, self.window_seconds, self.max_tokens,
            )
            return result == 1
        except Exception as exc:
            logger.debug("Redis IP rate limiter error, using memory fallback: {}", exc)
            return await self._mem_check(ip)

    async def _mem_check(self, ip: str) -> bool:
        async with self._mem_lock:
            now = time.monotonic()
            cutoff = now - self.window_seconds
            self._mem_buckets[ip] = [t for t in self._mem_buckets[ip] if t > cutoff]
            if len(self._mem_buckets[ip]) >= self.max_tokens:
                return False
            self._mem_buckets[ip].append(now)
            return True


# ---------------------------------------------------------------------------
# Redis login failure limiter (keyed by IP)
# ---------------------------------------------------------------------------

class RedisLoginFailureLimiter:
    """Track failed login attempts per IP using Redis. Lock after max_failures."""

    def __init__(self, max_failures: int = 5, lockout_seconds: int = 900):
        self.max_failures = max_failures
        self.lockout_seconds = lockout_seconds
        # In-memory fallback
        self._mem_failures: dict[str, list[float]] = defaultdict(list)
        self._mem_locked: dict[str, float] = {}
        self._mem_lock = asyncio.Lock()

    def _fail_key(self, ip: str) -> str:
        return f"login:fail:{ip}"

    def _lock_key(self, ip: str) -> str:
        return f"login:lock:{ip}"

    async def is_locked(self, ip: str) -> bool:
        r = await get_redis()
        if r is None:
            return await self._mem_is_locked(ip)
        try:
            return bool(await r.exists(self._lock_key(ip)))
        except Exception as exc:
            logger.debug("Redis login limiter error: {}", exc)
            return await self._mem_is_locked(ip)

    async def record_failure(self, ip: str) -> int:
        """Record a failure. Returns remaining attempts (0 = locked)."""
        r = await get_redis()
        if r is None:
            await self._mem_record_failure(ip)
            return await self._mem_remaining(ip)
        try:
            now = time.time()
            remaining = await r.eval(
                _LOGIN_FAILURE_LUA, 2,
                self._fail_key(ip), self._lock_key(ip),
                now, self.lockout_seconds, self.max_failures,
            )
            if remaining == 0:
                logger.warning("IP {} locked out after {} failed logins", ip, self.max_failures)
            return remaining
        except Exception as exc:
            logger.debug("Redis login limiter error: {}", exc)
            await self._mem_record_failure(ip)
            return await self._mem_remaining(ip)

    async def record_success(self, ip: str) -> None:
        r = await get_redis()
        if r is None:
            async with self._mem_lock:
                self._mem_failures.pop(ip, None)
                self._mem_locked.pop(ip, None)
            return
        try:
            await r.delete(self._fail_key(ip), self._lock_key(ip))
        except Exception as exc:
            logger.debug("Redis login limiter error: {}", exc)

    async def remaining_attempts(self, ip: str) -> int:
        r = await get_redis()
        if r is None:
            return await self._mem_remaining(ip)
        try:
            now = time.time()
            cutoff = now - self.lockout_seconds
            count = await r.zcount(self._fail_key(ip), cutoff, now)
            return max(0, self.max_failures - count)
        except Exception as exc:
            logger.debug("Redis login limiter error: {}", exc)
            return await self._mem_remaining(ip)

    async def locked_count(self) -> int:
        """Return number of currently locked IPs (for stats endpoint)."""
        r = await get_redis()
        if r is None:
            return 0
        try:
            count = 0
            cursor = 0
            while True:
                cursor, keys = await r.scan(cursor, match="login:lock:*", count=100)
                count += len(keys)
                if cursor == 0:
                    break
            return count
        except Exception:
            return 0

    # --- In-memory fallbacks ---
    async def _mem_is_locked(self, ip: str) -> bool:
        async with self._mem_lock:
            now = time.monotonic()
            if ip in self._mem_locked:
                if now - self._mem_locked[ip] < self.lockout_seconds:
                    return True
                del self._mem_locked[ip]
                self._mem_failures.pop(ip, None)
            return False

    async def _mem_record_failure(self, ip: str) -> None:
        async with self._mem_lock:
            now = time.monotonic()
            self._mem_failures[ip].append(now)
            cutoff = now - self.lockout_seconds
            self._mem_failures[ip] = [t for t in self._mem_failures[ip] if t > cutoff]
            if len(self._mem_failures[ip]) >= self.max_failures:
                self._mem_locked[ip] = now

    async def _mem_remaining(self, ip: str) -> int:
        async with self._mem_lock:
            now = time.monotonic()
            cutoff = now - self.lockout_seconds
            recent = [t for t in self._mem_failures.get(ip, []) if t > cutoff]
            return max(0, self.max_failures - len(recent))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_client_ip(request: Request) -> str:
    """Extract real client IP from nginx proxy headers."""
    forwarded = request.headers.get("x-real-ip")
    if forwarded:
        return forwarded
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------------------
# Limiter instances
# ---------------------------------------------------------------------------

translate_limiter = RedisRateLimiter(max_tokens=10, window_seconds=60, prefix="rl:translate")
agent_limiter = RedisRateLimiter(max_tokens=20, window_seconds=60, prefix="rl:agent")
login_limiter = RedisLoginFailureLimiter(max_failures=5, lockout_seconds=900)
signup_limiter = RedisIPRateLimiter(max_tokens=3, window_seconds=3600, prefix="rl:signup")


def require_rate_limit(limiter: RedisRateLimiter):
    """FastAPI dependency that checks the rate limit for the current user."""

    async def _check(
        current_user: User = Depends(get_current_user),
    ) -> User:
        # Admins bypass rate limiting
        if current_user.role == "admin":
            return current_user
        if not await limiter.check(current_user.id):
            logger.warning(
                "Rate limit exceeded for user={} ({} per {}s)",
                current_user.id,
                limiter.max_tokens,
                limiter.window_seconds,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Try again in {limiter.window_seconds} seconds.",
            )
        return current_user

    return _check
