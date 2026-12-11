import time
from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple
from typing import Optional
from typing import Protocol

from rate_limiter.core import ThreadSafeStateStore


# ==========================================
# 1. Rate Limiter Interface
# ==========================================
class RateLimitResult(NamedTuple):
    """Standardized response for all rate limit checks."""
    allowed: bool
    remaining: int
    limit: int
    retry_after: float  # Seconds until the client can retry (0 if allowed)


class RateLimiter(Protocol):
    """
    Interface for rate limiting strategies (Sliding Window, Token Bucket, etc.).
    """

    def allow(self, client_id: str, resource_id: str, cost: int = 1) -> RateLimitResult:
        ...


class Strategy(str, Enum):
    SLIDING_WINDOW = "sliding_window"
    TOKEN_BUCKET = "token_bucket"


@dataclass
class RateLimitConfig:
    strategy: Strategy
    limit: int  # Sliding Window: max requests. Token Bucket: max capacity.
    window_seconds: float = 60.0  # Sliding Window: time window.
    refill_rate: float = 1.0  # Token Bucket: tokens added per second.


class ConfigProvider(Protocol):
    def get_config(self, client_id: str, resource_id: str) -> RateLimitConfig: ...


class DefaultConfigProvider:
    def __init__(self, default_config: RateLimitConfig):
        self.default_config = default_config

    def get_config(self, client_id: str, resource_id: str) -> RateLimitConfig:
        # In a real app, you might look up specific overrides for client_id/resource_id here
        return self.default_config


# ==========================================
# 2. Dummy Rate Limiter
# ==========================================
class DummyRateLimiter:
    """Placeholder to test the flow before implementing real algorithms."""

    def allow(self, client_id: str, resource_id: str, cost: int = 1) -> RateLimitResult:
        # For now, just allow everything and return dummy data
        return RateLimitResult(allowed=True, remaining=100, limit=100, retry_after=0.0)


# ==========================================
# 3. Sliding Window Log Algorithm
# ==========================================
class SlidingWindowLogLimiter:
    """
    Maintains a log of timestamps for each request.
    Highly accurate, but memory usage grows with the number of requests.
    """

    def __init__(self, state_store: ThreadSafeStateStore, config_provider: ConfigProvider):
        self.state_store = state_store
        self.config_provider = config_provider

    def allow(self, client_id: str, resource_id: str, cost: int = 1) -> RateLimitResult:
        key = f"{client_id}:{resource_id}"
        config = self.config_provider.get_config(client_id, resource_id)
        now = time.time()
        window_start = now - config.window_seconds

        # We use a list to capture the result from inside the closure
        result_holder: list[RateLimitResult] = []

        def update_state(current_state: Optional[list]) -> list:
            # State is a list of tuples: [(timestamp, cost), ...]
            timestamps = current_state if current_state is not None else []

            # 1. Prune expired timestamps
            valid_timestamps = [(t, c) for t, c in timestamps if t > window_start]
            current_cost = sum(c for _, c in valid_timestamps)

            # 2. Check if we have capacity
            if current_cost + cost <= config.limit:
                # ALLOWED
                valid_timestamps.append((now, cost))
                remaining = config.limit - (current_cost + cost)
                result_holder.append(RateLimitResult(True, remaining, config.limit, 0.0))
            else:
                # DENIED
                # Calculate when enough tokens will expire to allow this request
                tokens_to_free = (current_cost + cost) - config.limit
                freed = 0
                retry_time = now

                for t, c in valid_timestamps:
                    freed += c
                    if freed >= tokens_to_free:
                        retry_time = t + config.window_seconds
                        break

                retry_after = max(0.0, retry_time - now)
                remaining = max(0, config.limit - current_cost)
                result_holder.append(RateLimitResult(False, remaining, config.limit, retry_after))

            return valid_timestamps

        self.state_store.execute(key, update_state)
        return result_holder[0]


# ==========================================
# 4. Token Bucket Algorithm
# ==========================================
class TokenBucketLimiter:
    """
    Tokens are added at a constant rate up to a maximum capacity.
    Great for allowing bursts of traffic while enforcing an average rate.
    """

    def __init__(self, state_store: ThreadSafeStateStore, config_provider: ConfigProvider):
        self.state_store = state_store
        self.config_provider = config_provider

    def allow(self, client_id: str, resource_id: str, cost: int = 1) -> RateLimitResult:
        key = f"{client_id}:{resource_id}"
        config = self.config_provider.get_config(client_id, resource_id)
        now = time.time()

        result_holder: list[RateLimitResult] = []

        def update_state(current_state: Optional[dict]) -> dict:
            # State is a dict: {"tokens": float, "last_refill": float}
            if current_state is None:
                tokens = float(config.limit)  # Start with a full bucket
                last_refill = now
            else:
                tokens = current_state["tokens"]
                last_refill = current_state["last_refill"]

            # 1. Refill tokens based on elapsed time
            elapsed = now - last_refill
            tokens = min(float(config.limit), tokens + (elapsed * config.refill_rate))
            last_refill = now

            # 2. Check if we have enough tokens
            if tokens >= cost:
                # ALLOWED
                tokens -= cost
                remaining = int(tokens)
                result_holder.append(RateLimitResult(True, remaining, config.limit, 0.0))
            else:
                # DENIED
                tokens_needed = cost - tokens
                # Calculate time to wait for enough tokens to regenerate
                retry_after = tokens_needed / config.refill_rate if config.refill_rate > 0 else float('inf')
                remaining = int(tokens)
                result_holder.append(RateLimitResult(False, remaining, config.limit, retry_after))

            return {"tokens": tokens, "last_refill": last_refill}

        self.state_store.execute(key, update_state)
        return result_holder[0]
