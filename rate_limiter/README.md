### Test Sliding Window (Default)

Behavior: You can make exactly 5 requests within 60 seconds. The 6th request will be rejected with a 429 Too Many
Requests and a Retry-After header indicating when the oldest request will expire.

### Test Token Bucket

Behavior: You can make a "burst" of 10 requests immediately. After that, you will be rate-limited, but you will see the
limit "refill" at a rate of 2 tokens per second. If you wait 1 second, you can make 2 more requests.
