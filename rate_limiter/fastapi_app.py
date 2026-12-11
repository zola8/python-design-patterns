import logging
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
from rate_limiter.rate_lim import rate_limiter

logger = logging.getLogger("llm_gateway")

# ==========================================
# 3. FastAPI App & State
# ==========================================
app = FastAPI(title="LLM API Gateway Rate Limiter")

# Initialize our thread-safe components
state_store = ThreadSafeStateStore()
stats_manager = StatsManager()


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
    # Note: In a real app, you might pass payload size as 'cost' (e.g., token count)
    result = rate_limiter.allow(x_client_id, x_resource_id)

    if not result.allowed:
        stats_manager.record_request(accepted=False)
        logger.warning(f"RATE LIMITED | client={x_client_id} retry_after={result.retry_after}s")
        raise HTTPException(
            status_code=429,
            detail="Too Many Requests",
            headers={"Retry-After": str(int(result.retry_after))}
        )

    # 2. Record Success & Process
    stats_manager.record_request(accepted=True)
    logger.info(f"ACCEPTED | client={x_client_id} remaining={result.remaining}")

    # Simulate LLM latency
    time.sleep(0.05)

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
