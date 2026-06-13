from __future__ import annotations

from typing import Any, Iterator

from polymarket_backtest.clients.http import RateLimitedClient
from polymarket_backtest.config import CLOB_BASE, DEFAULT_REQUEST_DELAY_SEC
from polymarket_backtest.timeutil import to_unix_millis

DEFAULT_PAGE_LIMIT = 500


class OrderbookHistoryClient:
    """
    Polymarket CLOB /orderbook-history (undocumented but public).

    Timestamps must be unix **milliseconds**.
    """

    def __init__(self, delay_sec: float | None = None) -> None:
        self._http = RateLimitedClient(CLOB_BASE, delay_sec=delay_sec or DEFAULT_REQUEST_DELAY_SEC)

    def fetch_page(
        self,
        asset_id: str,
        *,
        start_ts: int,
        end_ts: int,
        limit: int = DEFAULT_PAGE_LIMIT,
        offset: int = 0,
    ) -> dict[str, Any]:
        start_ms = to_unix_millis(start_ts)
        end_ms = to_unix_millis(end_ts)
        return self._http.get(
            "/orderbook-history",
            params={
                "asset_id": asset_id,
                "startTs": start_ms,
                "endTs": end_ms,
                "limit": limit,
                "offset": offset,
            },
        )

    def iter_snapshots(
        self,
        asset_id: str,
        *,
        start_ts: int,
        end_ts: int,
        page_limit: int = DEFAULT_PAGE_LIMIT,
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        offset = 0
        pages = 0
        while True:
            payload = self.fetch_page(
                asset_id,
                start_ts=start_ts,
                end_ts=end_ts,
                limit=page_limit,
                offset=offset,
            )
            batch = payload.get("data") or []
            if not batch:
                break
            yield from batch
            offset += len(batch)
            pages += 1
            total = int(payload.get("count") or 0)
            if offset >= total or len(batch) < page_limit:
                break
            if max_pages is not None and pages >= max_pages:
                break

    def fetch_all(
        self,
        asset_id: str,
        *,
        start_ts: int,
        end_ts: int,
        page_limit: int = DEFAULT_PAGE_LIMIT,
        max_pages: int | None = None,
    ) -> list[dict[str, Any]]:
        return list(
            self.iter_snapshots(
                asset_id,
                start_ts=start_ts,
                end_ts=end_ts,
                page_limit=page_limit,
                max_pages=max_pages,
            )
        )

    def close(self) -> None:
        self._http.close()
