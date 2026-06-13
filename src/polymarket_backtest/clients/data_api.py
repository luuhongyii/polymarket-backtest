from __future__ import annotations

from typing import Any

import httpx
import pandas as pd

from polymarket_backtest.config import DATA_API_BASE

DATA_API = DATA_API_BASE
PAGE_LIMIT = 1000
MAX_OFFSET = 3000


class DataApiClient:
    """Thin client for Polymarket data-api.polymarket.com."""

    def __init__(self, *, base_url: str = DATA_API_BASE, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            headers={"User-Agent": "polymarket-backtest/0.1", "Accept": "application/json"},
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def fetch_trades(
        self,
        *,
        user: str | None = None,
        market: str | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if user:
            params["user"] = user.lower()
        if market:
            params["market"] = market
        r = self._client.get(f"{self.base_url}/trades", params=params)
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []

    def fetch_trades_df(
        self,
        *,
        user: str | None = None,
        market: str | None = None,
        max_rows: int = 10_000,
    ) -> pd.DataFrame:
        rows: list[dict[str, Any]] = []
        offset = 0
        page = min(500, max_rows)
        while len(rows) < max_rows and offset <= MAX_OFFSET:
            batch = self.fetch_trades(user=user, market=market, limit=page, offset=offset)
            if not batch:
                break
            rows.extend(batch)
            if len(batch) < page:
                break
            offset += page
        if not rows:
            return pd.DataFrame()
        frame = pd.DataFrame(rows[:max_rows])
        if "timestamp" in frame.columns:
            frame["ts"] = pd.to_datetime(frame["timestamp"], unit="s", utc=True)
        return frame

    def fetch_activity_page(
        self,
        user: str,
        *,
        offset: int = 0,
        end: int | None = None,
        start: int | None = None,
        activity_type: str = "TRADE",
        limit: int = PAGE_LIMIT,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "user": user.lower(),
            "limit": limit,
            "offset": offset,
            "type": activity_type,
            "sortBy": "TIMESTAMP",
            "sortDirection": "DESC",
        }
        if end is not None:
            params["end"] = end
        if start is not None:
            params["start"] = start
        r = self._client.get(f"{self.base_url}/activity", params=params)
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []
