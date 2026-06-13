from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from polymarket_backtest.backtest.portfolio import Portfolio
from polymarket_backtest.data.pit import last_observation


@dataclass(frozen=True)
class OrderIntent:
    token_id: str
    condition_id: str
    outcome_index: int
    side: str
    shares: float
    limit_price: float | None = None


@dataclass
class FillModel:
    """
    Conservative fill model: execute at next-bar mid/last with optional slippage.

    latency_bars=1 means fills use prices from the first observation strictly
    after the decision tick (avoids same-bar lookahead on OHLC-style series).
    """

    slippage_bps: float = 10.0
    fee_bps: float = 0.0
    latency_bars: int = 1
    enforce_cash: bool = True
    allow_short: bool = False
    min_shares: float = 1e-9

    def execute(
        self,
        intents: list[OrderIntent],
        *,
        decision_ts: int,
        prices: pd.DataFrame,
        portfolio: Portfolio,
    ) -> list[dict]:
        if not intents:
            return []
        future = prices[prices["ts"] > decision_ts].sort_values("ts")
        if future.empty:
            return []
        unique_future = sorted(future["ts"].unique().tolist())
        latency = max(1, int(self.latency_bars))
        lag = min(latency, len(unique_future)) - 1
        fill_ts = int(unique_future[lag])
        fill_prices = last_observation(prices, fill_ts, group_cols=["token_id"])
        fills: list[dict] = []
        slip = self.slippage_bps / 10_000.0
        fee_rate = self.fee_bps / 10_000.0
        for intent in intents:
            row = fill_prices[fill_prices["token_id"] == intent.token_id]
            if row.empty:
                continue
            px = float(row.iloc[-1]["price"])
            side = intent.side.upper()
            if side == "BUY":
                px *= 1.0 + slip
                if intent.limit_price is not None and px > intent.limit_price:
                    continue
            else:
                px *= 1.0 - slip
                if intent.limit_price is not None and px < intent.limit_price:
                    continue

            shares = float(intent.shares)
            if side == "BUY" and self.enforce_cash:
                max_affordable = portfolio.cash / (px * (1.0 + fee_rate))
                shares = min(shares, max_affordable)
            elif side == "SELL" and not self.allow_short:
                pos = portfolio.get(intent.token_id)
                max_sellable = pos.shares if pos is not None else 0.0
                shares = min(shares, max_sellable)

            if shares <= self.min_shares:
                continue
            portfolio.apply_fill(
                token_id=intent.token_id,
                condition_id=intent.condition_id,
                outcome_index=intent.outcome_index,
                side=intent.side,
                shares=shares,
                price=px,
                fee_bps=self.fee_bps,
            )
            fills.append(
                {
                    "decision_ts": decision_ts,
                    "fill_ts": fill_ts,
                    "token_id": intent.token_id,
                    "side": side,
                    "shares": shares,
                    "price": px,
                }
            )
        return fills
