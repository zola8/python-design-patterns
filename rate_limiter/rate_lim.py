from typing import NamedTuple
from typing import Protocol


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


# ==========================================
# 4. Dummy Rate Limiter (Placeholder for Step 3)
# ==========================================
class DummyRateLimiter:
    """Placeholder to test the flow before implementing real algorithms."""

    def allow(self, client_id: str, resource_id: str, cost: int = 1) -> RateLimitResult:
        # For now, just allow everything and return dummy data
        return RateLimitResult(allowed=True, remaining=100, limit=100, retry_after=0.0)


rate_limiter = DummyRateLimiter()
