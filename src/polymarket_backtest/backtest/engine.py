from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from polymarket_backtest.audit.lookahead import LookaheadAuditor
from polymarket_backtest.backtest.clock import SimulationClock
from polymarket_backtest.backtest.context import ResearchContext
from polymarket_backtest.backtest.execution import FillModel
from polymarket_backtest.backtest.portfolio import Portfolio
from polymarket_backtest.data.calendar import MarketCalendar
from polymarket_backtest.strategy.base import Strategy


@dataclass
class BacktestResult:
    equity_curve: pd.DataFrame
    fills: pd.DataFrame
    final_cash: float
    metadata: dict = field(default_factory=dict)

    def summary(self) -> dict[str, float | int | None]:
        """Return compact performance metrics for reports and CLI output."""
        if self.equity_curve.empty:
            return {
                "ticks": 0,
                "fills": int(len(self.fills)),
                "initial_equity": None,
                "final_equity": None,
                "pnl": None,
                "return_pct": None,
                "max_drawdown": None,
            }
        equity = pd.to_numeric(self.equity_curve["equity"], errors="coerce").ffill()
        initial = float(equity.iloc[0])
        final = float(equity.iloc[-1])
        peak = equity.cummax()
        drawdown = peak - equity
        max_drawdown = float(drawdown.max()) if not drawdown.empty else 0.0
        pnl = final - initial
        return {
            "ticks": int(len(self.equity_curve)),
            "fills": int(len(self.fills)),
            "initial_equity": initial,
            "final_equity": final,
            "pnl": pnl,
            "return_pct": (pnl / initial * 100.0) if initial else None,
            "max_drawdown": max_drawdown,
        }


class BacktestEngine:
    def __init__(
        self,
        *,
        calendar: MarketCalendar,
        prices: pd.DataFrame,
        trades: pd.DataFrame | None = None,
        initial_cash: float = 10_000.0,
        fill_model: FillModel | None = None,
        audit: bool = True,
    ) -> None:
        self.calendar = calendar
        self.prices = prices.sort_values(["token_id", "ts"]).reset_index(drop=True)
        self.trades = trades
        self.initial_cash = initial_cash
        self.fill_model = fill_model or FillModel()
        self.audit = audit

    def run(
        self,
        strategy: Strategy,
        *,
        clock: SimulationClock | None = None,
        condition_ids: list[str] | None = None,
    ) -> BacktestResult:
        if self.audit:
            LookaheadAuditor.validate_price_panel(self.prices)
            if self.trades is not None:
                LookaheadAuditor.validate_trade_panel(self.trades)

        sim_clock = clock or SimulationClock.from_prices(self.prices)
        portfolio = Portfolio(cash=self.initial_cash)
        equity_rows: list[dict] = []
        all_fills: list[dict] = []

        for tick in sim_clock:
            ctx = ResearchContext(
                now_ts=tick,
                calendar=self.calendar,
                prices=self.prices,
                trades=self.trades,
            )
            universe = condition_ids
            if universe is None and self.calendar.market_meta is not None:
                universe = self.calendar.market_meta["condition_id"].dropna().tolist()
            universe = universe or []
            tradable = [c for c in universe if ctx.is_tradable(c)]
            intents = strategy.on_tick(ctx, portfolio, tradable_condition_ids=tradable)
            fills = self.fill_model.execute(
                intents,
                decision_ts=tick,
                prices=self.prices,
                portfolio=portfolio,
            )
            all_fills.extend(fills)
            portfolio.settle_resolved(self.calendar, tick)
            marks = ctx.last_prices()
            equity = portfolio.mark_to_market(marks)
            equity_rows.append({"ts": tick, "equity": equity, "cash": portfolio.cash})

        curve = pd.DataFrame(equity_rows)
        fills_df = pd.DataFrame(all_fills) if all_fills else pd.DataFrame()
        return BacktestResult(
            equity_curve=curve,
            fills=fills_df,
            final_cash=portfolio.cash,
            metadata={"ticks": len(sim_clock), "initial_cash": self.initial_cash},
        )
