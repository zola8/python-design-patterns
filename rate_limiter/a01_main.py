# https://leetcode.com/project/?detail=rate-limiter

import logging
import sys

import uvicorn

from rate_limiter.fastapi_app import app

# ==========================================
# 1. Logging Configuration
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)-15s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    stream=sys.stdout
)
logger = logging.getLogger(__name__)

if __name__ == '__main__':
    print("http://localhost:8080/docs")
    uvicorn.run(app, port=8080)
