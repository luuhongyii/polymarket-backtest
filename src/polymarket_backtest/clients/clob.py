from __future__ import annotations

from typing import Any

import pandas as pd

from polymarket_backtest.clients.http import RateLimitedClient
from polymarket_backtest.config import CLOB_BASE


class ClobClient:
  def __init__(self, delay_sec: float | None = None) -> None:
    self._http = RateLimitedClient(CLOB_BASE, delay_sec=delay_sec or 0.35)

  def fetch_price_history(
      self,
      token_id: str,
      *,
      start_ts: int | None = None,
      end_ts: int | None = None,
      interval: str | None = None,
      fidelity: int | None = None,
  ) -> pd.DataFrame:
    params: dict[str, Any] = {"market": token_id}
    if start_ts is not None:
      params["startTs"] = start_ts
    if end_ts is not None:
      params["endTs"] = end_ts
    if interval is not None:
      params["interval"] = interval
    if fidelity is not None:
      params["fidelity"] = fidelity

    payload = self._http.get("/prices-history", params=params)
    history = payload.get("history") or []
    if not history:
      return pd.DataFrame(columns=["token_id", "ts", "price"])

    frame = pd.DataFrame(history).rename(columns={"t": "ts", "p": "price"})
    frame["token_id"] = token_id
    frame["ts"] = frame["ts"].astype("int64")
    frame["price"] = pd.to_numeric(frame["price"], errors="coerce")
    return frame[["token_id", "ts", "price"]].sort_values("ts").reset_index(drop=True)

  def close(self) -> None:
    self._http.close()
