from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from polymarket_backtest.data.calendar import MarketCalendar, MarketState
from polymarket_backtest.data.pit import last_observation


@dataclass
class ResearchContext:
    """
    Everything a strategy may read at the current simulation tick.

    All accessors enforce as-of semantics relative to `now_ts`.
    """

    now_ts: int
    calendar: MarketCalendar
    prices: pd.DataFrame
    trades: pd.DataFrame | None = None
    extra: dict = field(default_factory=dict)

    def market_state(self, condition_id: str) -> MarketState:
        return self.calendar.state_at(condition_id, self.now_ts)

    def is_tradable(self, condition_id: str) -> bool:
        return self.calendar.is_tradable(condition_id, self.now_ts)

    def last_prices(self, token_ids: list[str] | None = None) -> pd.DataFrame:
        visible = self.prices
        if token_ids is not None:
            visible = visible[visible["token_id"].isin(token_ids)]
        return last_observation(visible, self.now_ts, time_col="ts", group_cols=["token_id"])

    def last_trades(self, asset: str | None = None) -> pd.DataFrame:
        if self.trades is None or self.trades.empty:
            return pd.DataFrame()
        visible = self.trades[self.trades["timestamp"] <= self.now_ts]
        if asset is not None:
            visible = visible[visible["asset"] == asset]
        if visible.empty:
            return visible
        group = ["asset"] if "asset" in visible.columns else None
        if group:
            return (
                visible.sort_values("timestamp")
                .groupby(group, as_index=False)
                .tail(1)
                .reset_index(drop=True)
            )
        return visible.sort_values("timestamp").tail(1).reset_index(drop=True)
