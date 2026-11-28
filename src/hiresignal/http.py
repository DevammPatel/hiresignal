"""Polite HTTP client: retries with exponential backoff + jitter, honours Retry-After,
caps concurrency per host. Public job-board APIs are free because people use them nicely."""

from __future__ import annotations

import random
import threading
import time
from collections import defaultdict
from urllib.parse import urlparse

import httpx

from hiresignal import config

RETRY_STATUSES = {429, 500, 502, 503, 504}


class PoliteClient:
    def __init__(self, per_host_limit: int = 4, max_retries: int = 4, backoff_base: float = 1.5):
        self._client = httpx.Client(
            timeout=config.HTTP_TIMEOUT_S,
            headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
        )
        self._sems: dict[str, threading.BoundedSemaphore] = defaultdict(
            lambda: threading.BoundedSemaphore(per_host_limit)
        )
        self._lock = threading.Lock()
        self.max_retries = max_retries
        self.backoff_base = backoff_base

    def _sem(self, url: str) -> threading.BoundedSemaphore:
        host = urlparse(url).netloc
        with self._lock:
            return self._sems[host]

    def get(self, url: str, params: dict | None = None) -> httpx.Response:
        """GET with retries. Returns the final response (caller inspects status)."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with self._sem(url):
                    resp = self._client.get(url, params=params)
                if resp.status_code not in RETRY_STATUSES:
                    return resp
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else None
            except (httpx.TransportError, httpx.TimeoutException) as exc:  # network blips
                last_exc, wait, resp = exc, None, None
            if attempt == self.max_retries:
                break
            time.sleep(wait if wait is not None else self.backoff_base**attempt + random.uniform(0, 0.5))
        if resp is not None:
            return resp
        raise RuntimeError(f"GET {url} failed after retries: {last_exc}")

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
