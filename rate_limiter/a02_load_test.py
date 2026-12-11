import asyncio
import time

import httpx

BASE_URL = "http://127.0.0.1:8080"
CLIENT_ID = "load_test_client"
RESOURCE_ID = "gpt-zo"


async def send_request(client: httpx.AsyncClient, request_id: int):
    headers = {
        "X-Client-ID": CLIENT_ID,
        "X-Resource-ID": RESOURCE_ID,
        "Content-Type": "application/json"
    }
    payload = {"model": "gpt-zo", "messages": [{"role": "user", "content": f"Request {request_id}"}]}

    try:
        response = await client.post(f"{BASE_URL}/api/v1/chat/completions", headers=headers, json=payload)
        return response.status_code
    except Exception as e:
        print(f"Request {request_id} failed with exception: {e}")
        return 0


async def run_load_test(num_requests: int, concurrency: int):
    print(f"Starting load test: {num_requests} requests, concurrency: {concurrency}")

    async with httpx.AsyncClient() as client:
        # 1. Get initial stats to calculate deltas later
        initial_stats = (await client.get(f"{BASE_URL}/api/v1/stats")).json()

        start_time = time.time()

        # 2. Use a semaphore to fire requests as concurrently as possible
        semaphore = asyncio.Semaphore(concurrency)

        async def bounded_request(req_id):
            async with semaphore:
                return await send_request(client, req_id)

        tasks = [bounded_request(i) for i in range(num_requests)]
        results = await asyncio.gather(*tasks)

        end_time = time.time()

        # 3. Get final stats
        final_stats = (await client.get(f"{BASE_URL}/api/v1/stats")).json()

    # 4. Analyze Results
    local_200 = results.count(200)
    local_429 = results.count(429)

    server_accepted_delta = final_stats["accepted_requests"] - initial_stats["accepted_requests"]
    server_rejected_delta = final_stats["rejected_requests"] - initial_stats["rejected_requests"]

    print("\n" + "=" * 40)
    print("LOAD TEST RESULTS")
    print("=" * 40)
    print(f"Time taken: {end_time - start_time:.2f} seconds")
    print(f"Local Client Counts  -> 200 OK: {local_200} | 429 Limited: {local_429}")
    print(f"Server Internal Stats -> Accepted: {server_accepted_delta} | Rejected: {server_rejected_delta}")

    print("\n" + "-" * 40)
    print("VALIDATION")
    print("-" * 40)

    # Validation 1: Do local counts match server counts?
    if local_200 == server_accepted_delta and local_429 == server_rejected_delta:
        print("PASS: Local client counts match server-side stats exactly.")
    else:
        print("FAIL: Mismatch between local client counts and server-side stats!")

    # Validation 2: Check against the configured limits
    # (Assuming Sliding Window limit=5 or Token Bucket limit=10 from Step 3)
    if server_accepted_delta <= 10:
        print(
            f"PASS: Server accepted exactly {server_accepted_delta} requests (No over-acceptance due to race conditions).")
    else:
        print(
            f"FAIL: Server accepted {server_accepted_delta} requests! This indicates a RACE CONDITION in the state store.")


if __name__ == "__main__":
    # Fire 50 requests all at once to stress the locks
    asyncio.run(run_load_test(num_requests=50, concurrency=50))
