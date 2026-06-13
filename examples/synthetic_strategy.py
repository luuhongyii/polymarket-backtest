from polymarket_backtest.backtest import BacktestEngine, FillModel
from polymarket_backtest.examples.synthetic import build_synthetic_dataset
from polymarket_backtest.strategy.examples import HoldToResolutionExample


calendar, prices = build_synthetic_dataset()
engine = BacktestEngine(
    calendar=calendar,
    prices=prices,
    initial_cash=100.0,
    fill_model=FillModel(slippage_bps=0.0),
)
result = engine.run(HoldToResolutionExample(entry_threshold=0.45, size=10.0))
print(result.summary())
