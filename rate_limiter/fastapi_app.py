import asyncio
import logging
import os
import sys
import time
import uuid

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.params import Header
from fastapi.requests import Request

from rate_limiter.core import StatsManager
from rate_limiter.core import ThreadSafeStateStore
from rate_limiter.models import ChatRequest
from rate_limiter.models import ChatResponse
from rate_limiter.rate_lim import DefaultConfigProvider
from rate_limiter.rate_lim import RateLimitConfig
from rate_limiter.rate_lim import SlidingWindowLogLimiter
from rate_limiter.rate_lim import Strategy
from rate_limiter.rate_lim import TokenBucketLimiter

# ==========================================
# 1. Logging & App Setup
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)-15s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    stream=sys.stdout
)
logger = logging.getLogger("llm_gateway")

app = FastAPI(title="LLM API Gateway Rate Limiter")

# ==========================================
# 2. Configuration & Initialization
# ==========================================
state_store = ThreadSafeStateStore()
stats_manager = StatsManager()

# Read strategy from environment variable (default to sliding_window)
chosen_strategy = os.getenv("RATE_LIMIT_STRATEGY", "sliding_window").lower()

if chosen_strategy == Strategy.TOKEN_BUCKET:
    # Token Bucket Config: 10 tokens max, refills at 2 tokens per second
    config = RateLimitConfig(
        strategy=Strategy.TOKEN_BUCKET,
        limit=10,
        refill_rate=2.0
    )
    rate_limiter = TokenBucketLimiter(state_store, DefaultConfigProvider(config))
    logger.info("Initialized Rate Limiter: TOKEN BUCKET (Capacity: 10, Refill: 2/sec)")
else:
    # Sliding Window Config: 5 requests per 60 seconds
    config = RateLimitConfig(
        strategy=Strategy.SLIDING_WINDOW,
        limit=5,
        window_seconds=60.0
    )
    rate_limiter = SlidingWindowLogLimiter(state_store, DefaultConfigProvider(config))
    logger.info("Initialized Rate Limiter: SLIDING WINDOW (Limit: 5, Window: 60s)")


# ==========================================
# 4. Middleware for Centralized Logging
# ==========================================
@app.middleware("http")
async def log_requests_middleware(request: Request, call_next):
    start_time = time.time()
    client_id = request.headers.get("X-Client-ID", "unknown_client")
    resource_id = request.headers.get("X-Resource-ID", "unknown_resource")

    logger.info(f"INCOMING | path={request.url.path} client={client_id} resource={resource_id}")
    response = await call_next(request)

    process_time = time.time() - start_time
    logger.info(f"OUTGOING | path={request.url.path} status={response.status_code} time={process_time:.4f}s")
    return response


# ==========================================
# 5. Endpoints
# ==========================================
@app.post("/api/v1/chat/completions", response_model=ChatResponse)
async def chat_completions(
    payload: ChatRequest,
    x_client_id: str = Header(..., alias="X-Client-ID"),
    x_resource_id: str = Header(..., alias="X-Resource-ID")
):
    # 1. Check Rate Limit
    result = rate_limiter.allow(x_client_id, x_resource_id)

    if not result.allowed:
        stats_manager.record_request(accepted=False)
        logger.warning(
            f"RATE LIMITED | client={x_client_id} retry_after={result.retry_after:.2f}s remaining={result.remaining}")
        raise HTTPException(
            status_code=429,
            detail="Too Many Requests",
            headers={"Retry-After": str(int(result.retry_after) + 1)}  # +1 to be safe with rounding
        )

    # 2. Record Success & Process
    stats_manager.record_request(accepted=True)
    logger.info(f"ACCEPTED | client={x_client_id} remaining={result.remaining}/{result.limit}")

    await asyncio.sleep(0.05)  # Simulate LLM latency

    return ChatResponse(
        id=f"chatcmpl-{uuid.uuid4().hex[:8]}",
        object="chat.completion",
        created=int(time.time()),
        model=payload.model,
        choices=[
            {"index": 0, "message": {"role": "assistant", "content": "Simulated response."}, "finish_reason": "stop"}]
    )


@app.get("/api/v1/stats")
async def get_stats():
    return stats_manager.get_stats()
