from __future__ import annotations

import time
from typing import Any

import httpx

from polymarket_backtest.config import DEFAULT_REQUEST_DELAY_SEC


class RateLimitedClient:
    """Thin HTTP wrapper with polite rate limiting."""

    def __init__(
        self,
        base_url: str,
        delay_sec: float = DEFAULT_REQUEST_DELAY_SEC,
        timeout_sec: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout_sec,
            headers={"Accept": "application/json"},
        )
        self._last_request = 0.0

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)
        response = self._client.get(path, params=params)
        self._last_request = time.monotonic()
        response.raise_for_status()
        return response.json()

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> RateLimitedClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
