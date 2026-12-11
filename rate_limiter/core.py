import threading
from typing import Any
from typing import Callable
from typing import Optional


# ==========================================
# 2. Thread-Safe In-Memory State Store
# ==========================================
class ThreadSafeStateStore:
    """
    A high-performance, thread-safe state store.
    Uses a global lock ONLY to protect the dictionary of per-key locks,
    and per-key locks to protect the actual state. This prevents a global bottleneck.
    """

    def __init__(self):
        self._global_lock = threading.Lock()
        self._key_locks: dict[str, threading.Lock] = {}
        self._state: dict[str, Any] = {}

    def _get_key_lock(self, key: str) -> threading.Lock:
        with self._global_lock:
            if key not in self._key_locks:
                self._key_locks[key] = threading.Lock()
            return self._key_locks[key]

    def execute(self, key: str, func: Callable[[Optional[Any]], Any]) -> Any:
        """
        Atomically updates the state for a given key.
        """
        lock = self._get_key_lock(key)
        with lock:
            current_state = self._state.get(key)
            new_state = func(current_state)
            self._state[key] = new_state
            return new_state


# ==========================================
# 3. Thread-Safe Stats Manager
# ==========================================
class StatsManager:
    """Thread-safe manager for gateway statistics."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stats = {
            "total_requests": 0,
            "accepted_requests": 0,
            "rejected_requests": 0
        }

    def record_request(self, accepted: bool):
        with self._lock:
            self._stats["total_requests"] += 1
            if accepted:
                self._stats["accepted_requests"] += 1
            else:
                self._stats["rejected_requests"] += 1

    def get_stats(self) -> dict:
        with self._lock:
            return self._stats.copy()
