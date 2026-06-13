from __future__ import annotations

import json
from typing import Any, Iterator

from polymarket_backtest.clients.http import RateLimitedClient
from polymarket_backtest.config import DEFAULT_PAGE_LIMIT, GAMMA_BASE


class GammaClient:
  def __init__(self, delay_sec: float | None = None) -> None:
    self._http = RateLimitedClient(GAMMA_BASE, delay_sec=delay_sec or 0.35)

  def iter_markets(
      self,
      *,
      active: bool | None = None,
      closed: bool | None = None,
      limit: int = DEFAULT_PAGE_LIMIT,
      max_pages: int | None = None,
  ) -> Iterator[dict[str, Any]]:
    offset = 0
    pages = 0
    while True:
      params: dict[str, Any] = {"limit": limit, "offset": offset}
      if active is not None:
        params["active"] = str(active).lower()
      if closed is not None:
        params["closed"] = str(closed).lower()
      batch = self._http.get("/markets", params=params)
      if not batch:
        break
      yield from batch
      offset += limit
      pages += 1
      if len(batch) < limit:
        break
      if max_pages is not None and pages >= max_pages:
        break

  def get_market_by_slug(self, slug: str) -> dict[str, Any] | None:
    try:
      market = self._http.get(f"/markets/slug/{slug}")
      if isinstance(market, dict) and market.get("slug"):
        return market
    except Exception:
      pass
    rows = self._http.get("/markets", params={"slug": slug, "limit": 1})
    if isinstance(rows, list):
      return rows[0] if rows else None
    return None

  def close(self) -> None:
    self._http.close()


def parse_token_ids(market: dict[str, Any]) -> list[str]:
  raw = market.get("clobTokenIds") or "[]"
  if isinstance(raw, str):
    return json.loads(raw)
  return list(raw)


def parse_outcomes(market: dict[str, Any]) -> list[str]:
  raw = market.get("outcomes") or "[]"
  if isinstance(raw, str):
    return json.loads(raw)
  return list(raw)
