from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from polymarket_backtest.backtest.context import ResearchContext
    from polymarket_backtest.backtest.execution import OrderIntent
    from polymarket_backtest.backtest.portfolio import Portfolio


class Strategy(ABC):
    @abstractmethod
    def on_tick(
        self,
        ctx: ResearchContext,
        portfolio: Portfolio,
        tradable_condition_ids: list[str],
    ) -> list[OrderIntent]:
        """Return order intents; engine applies latency + slippage model."""
