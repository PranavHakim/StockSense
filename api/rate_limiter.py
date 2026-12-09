"""Thread-safe token bucket rate limiter for NVIDIA API.

Implements a rolling-window token bucket with configurable RPM limit
(default 35 RPM to stay under NVIDIA's 40 RPM ceiling).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass(slots=True)
class RateLimitConfig:
    """Configuration for rate limiting."""

    requests_per_minute: int = 35
    """Maximum requests allowed in any rolling 60-second window."""

    burst_allowance: int = 5
    """Additional tokens available for burst (allows brief exceeding of RPM)."""


class TokenBucketRateLimiter:
    """Thread-safe token bucket rate limiter with rolling window.

    Uses a token bucket algorithm where tokens are added at a steady rate
    (RPM/60 per second) up to a maximum capacity. Each request consumes
    one token. If no tokens are available, the caller blocks until one
    becomes available.

    The bucket capacity is RPM + burst_allowance to allow brief bursts
    while maintaining the long-term RPM limit.
    """

    def __init__(self, config: RateLimitConfig | None = None):
        self._config = config or RateLimitConfig()
        self._tokens: float = float(self._config.requests_per_minute + self._config.burst_allowance)
        self._last_refill = time.monotonic()
        self._lock = threading.RLock()
        self._request_timestamps: list[float] = []  # For rolling window verification

    @property
    def rpm_limit(self) -> int:
        return self._config.requests_per_minute

    @property
    def capacity(self) -> int:
        return self._config.requests_per_minute + self._config.burst_allowance

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        # Tokens per second = RPM / 60
        refill_rate = self._config.requests_per_minute / 60.0
        self._tokens = min(self.capacity, self._tokens + elapsed * refill_rate)
        self._last_refill = now

        # Clean old timestamps (older than 60 seconds)
        cutoff = now - 60.0
        self._request_timestamps = [ts for ts in self._request_timestamps if ts > cutoff]

    def acquire(self, timeout: float = 60.0) -> bool:
        """Acquire a token, blocking until available or timeout.

        Args:
            timeout: Maximum seconds to wait for a token.

        Returns:
            True if token acquired, False if timeout.
        """
        deadline = time.monotonic() + timeout

        while True:
            with self._lock:
                self._refill()

                # Check rolling window: count requests in last 60 seconds
                recent_count = len(self._request_timestamps)
                if recent_count >= self._config.requests_per_minute:
                    # At RPM limit, need to wait for oldest request to expire
                    if self._request_timestamps:
                        oldest = self._request_timestamps[0]
                        wait_time = max(0.0, (oldest + 60.0) - time.monotonic())
                        if wait_time > 0:
                            # Release lock and wait
                            pass
                        else:
                            # Oldest already expired, will be cleaned on next refill
                            continue
                    # No timestamps but at limit - shouldn't happen, but handle
                    wait_time = 1.0
                elif self._tokens >= 1.0:
                    # Token available
                    self._tokens -= 1.0
                    self._request_timestamps.append(time.monotonic())
                    return True
                else:
                    # No tokens, wait for refill
                    wait_time = (1.0 - self._tokens) / (self._config.requests_per_minute / 60.0)

            # Wait outside the lock
            if wait_time <= 0:
                wait_time = 0.01
            wait_time = min(wait_time, deadline - time.monotonic())
            if wait_time <= 0:
                return False
            time.sleep(wait_time)

    def try_acquire(self) -> bool:
        """Try to acquire a token without blocking.

        Returns:
            True if token acquired, False if at limit.
        """
        with self._lock:
            self._refill()
            recent_count = len(self._request_timestamps)
            if recent_count >= self._config.requests_per_minute:
                return False
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                self._request_timestamps.append(time.monotonic())
                return True
            return False

    def get_stats(self) -> dict:
        """Get current limiter statistics."""
        with self._lock:
            self._refill()
            return {
                "tokens_available": round(self._tokens, 2),
                "capacity": self.capacity,
                "rpm_limit": self.rpm_limit,
                "recent_requests": len(self._request_timestamps),
                "utilization_percent": round(
                    (len(self._request_timestamps) / self._config.requests_per_minute) * 100, 1
                ),
            }

    def reset(self) -> None:
        """Reset the limiter to full capacity (for testing)."""
        with self._lock:
            self._tokens = float(self.capacity)
            self._last_refill = time.monotonic()
            self._request_timestamps.clear()


# Global singleton instance
_GLOBAL_LIMITER: Optional[TokenBucketRateLimiter] = None
_LIMITER_LOCK = threading.Lock()


def get_global_limiter(config: RateLimitConfig | None = None) -> TokenBucketRateLimiter:
    """Get or create the global rate limiter instance."""
    global _GLOBAL_LIMITER
    with _LIMITER_LOCK:
        if _GLOBAL_LIMITER is None:
            _GLOBAL_LIMITER = TokenBucketRateLimiter(config)
        return _GLOBAL_LIMITER


def reset_global_limiter() -> None:
    """Reset the global limiter (for testing)."""
    global _GLOBAL_LIMITER
    with _LIMITER_LOCK:
        _GLOBAL_LIMITER = None