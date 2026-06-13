from __future__ import annotations

from polymarket_backtest.backtest.context import ResearchContext
from polymarket_backtest.backtest.execution import OrderIntent
from polymarket_backtest.backtest.portfolio import Portfolio
from polymarket_backtest.strategy.base import Strategy


class HoldToResolutionExample(Strategy):
    """
    Toy strategy: buy YES once when price < threshold, only on tradable markets.
    Demonstrates PIT context usage — not meant to be profitable.
    """

    def __init__(self, entry_threshold: float = 0.45, size: float = 10.0) -> None:
        self.entry_threshold = entry_threshold
        self.size = size
        self._entered: set[str] = set()

    def on_tick(
        self,
        ctx: ResearchContext,
        portfolio: Portfolio,
        tradable_condition_ids: list[str],
    ) -> list[OrderIntent]:
        intents: list[OrderIntent] = []
        marks = ctx.last_prices()
        if marks.empty:
            return intents
        for condition_id in tradable_condition_ids:
            if condition_id in self._entered:
                continue
            state = ctx.market_state(condition_id)
            if not state.token_ids:
                continue
            token_yes = state.token_ids[0]
            row = marks[marks["token_id"] == token_yes]
            if row.empty:
                continue
            price = float(row.iloc[-1]["price"])
            if price < self.entry_threshold:
                intents.append(
                    OrderIntent(
                        token_id=token_yes,
                        condition_id=condition_id,
                        outcome_index=0,
                        side="BUY",
                        shares=self.size,
                    )
                )
                self._entered.add(condition_id)
        return intents
