"""Fast thread-safe TTL + LRU response cache for repetitive informational queries."""

from __future__ import annotations

import hashlib
import re
import threading
import time
from collections import OrderedDict
from typing import Any

_DYNAMIC_KEYWORDS = re.compile(
    r"\b(now|today|time|date|weather|cpu|ram|memory|disk|battery|telemetry|"
    r"open|launch|close|click|type|press|hotkey|scroll|screen|screenshot|"
    r"file|folder|pdf|create|write|edit|delete|move|copy|rename|organize|"
    r"run|execute|git|docker|npm|pip|python|terminal|powershell|cmd|build|test|"
    r"search|browse|website|url|download|task|reminder|note|remember|forget|routine)\b",
    re.IGNORECASE,
)


class ResponseCache:
    def __init__(self, max_entries: int = 128, ttl_seconds: int = 300) -> None:
        self._lock = threading.Lock()
        self._data: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._max = max_entries
        self._ttl = ttl_seconds
        self.hits = 0
        self.misses = 0

    @staticmethod
    def is_cacheable(prompt: str) -> bool:
        clean = prompt.strip()
        if not clean or len(clean) > 280:
            return False
        if _DYNAMIC_KEYWORDS.search(clean):
            return False
        return True

    @staticmethod
    def _key(prompt: str, route_tier: str) -> str:
        norm = re.sub(r"\s+", " ", prompt.strip().lower())
        return hashlib.sha256(f"{route_tier}::{norm}".encode("utf-8")).hexdigest()

    def get(self, prompt: str, route_tier: str) -> dict[str, Any] | None:
        if not self.is_cacheable(prompt):
            return None
        key = self._key(prompt, route_tier)
        now = time.time()
        with self._lock:
            item = self._data.get(key)
            if not item:
                self.misses += 1
                return None
            ts, payload = item
            if now - ts > self._ttl:
                del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return dict(payload)

    def set(self, prompt: str, route_tier: str, payload: dict[str, Any]) -> None:
        if not self.is_cacheable(prompt):
            return
        if payload.get("actions"):
            return
        key = self._key(prompt, route_tier)
        with self._lock:
            self._data[key] = (time.time(), dict(payload))
            self._data.move_to_end(key)
            while len(self._data) > self._max:
                self._data.popitem(last=False)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "entries": len(self._data),
                "hits": self.hits,
                "misses": self.misses,
            }

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


RESPONSE_CACHE = ResponseCache()
