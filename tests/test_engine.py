from polymarket_backtest.backtest import BacktestEngine, FillModel, OrderIntent
from polymarket_backtest.examples.synthetic import build_synthetic_dataset
from polymarket_backtest.strategy.base import Strategy


class BuyOnceStrategy(Strategy):
    def __init__(self, *, shares: float = 1.0, limit_price: float | None = None) -> None:
        self.done = False
        self.shares = shares
        self.limit_price = limit_price

    def on_tick(self, ctx, portfolio, tradable_condition_ids):
        if self.done or not tradable_condition_ids:
            return []
        state = ctx.market_state(tradable_condition_ids[0])
        if not state.token_ids:
            return []
        self.done = True
        return [
            OrderIntent(
                token_id=state.token_ids[0],
                condition_id=tradable_condition_ids[0],
                outcome_index=0,
                side="BUY",
                shares=self.shares,
                limit_price=self.limit_price,
            )
        ]


def test_engine_no_lookahead_on_synthetic_prices():
    calendar, prices = build_synthetic_dataset()
    engine = BacktestEngine(
        calendar=calendar,
        prices=prices,
        initial_cash=100.0,
        fill_model=FillModel(latency_bars=1, slippage_bps=0),
        audit=True,
    )
    result = engine.run(BuyOnceStrategy(), condition_ids=["0xsynthetic"])
    assert not result.equity_curve.empty
    assert result.fills.iloc[0]["decision_ts"] == 100
    assert result.fills.iloc[0]["fill_ts"] == 200
    assert result.fills.iloc[0]["price"] == 0.42
    assert result.summary()["fills"] == 1


def test_fill_model_respects_limit_price_and_cash():
    calendar, prices = build_synthetic_dataset()
    engine = BacktestEngine(
        calendar=calendar,
        prices=prices,
        initial_cash=1.0,
        fill_model=FillModel(latency_bars=1, slippage_bps=0),
    )
    blocked = engine.run(BuyOnceStrategy(shares=10, limit_price=0.41), condition_ids=["0xsynthetic"])
    assert blocked.fills.empty

    capped = engine.run(BuyOnceStrategy(shares=10, limit_price=0.43), condition_ids=["0xsynthetic"])
    assert capped.fills.iloc[0]["shares"] < 10
    assert capped.final_cash >= -1e-9
