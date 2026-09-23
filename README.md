# polymarket-backtest

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-pytest-green)](tests)
[![License](https://img.shields.io/badge/license-MIT-black)](LICENSE)
[![Polymarket](https://img.shields.io/badge/data-Polymarket%20public%20APIs-purple)](https://docs.polymarket.com/)

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

Point-in-time backtesting framework for Polymarket strategy research.

Build, replay, and audit prediction-market strategies using public Polymarket data, local parquet datasets, and a strategy API that avoids common lookahead mistakes.

## What It Does

`polymarket-backtest` is a standalone Python toolkit for offline strategy research. It is not a live trading bot and it does not require private keys.

Use it to:

- download public Polymarket market metadata and CLOB price history
- replay strategies with only as-of-visible data
- simulate fills with latency, slippage, fees, cash, and position constraints
- mark portfolios to market and settle resolved binary outcomes
- replay order-book snapshots for complete-set strategy research
- write reproducible local datasets before running experiments

## Why It Matters

Prediction-market research is easy to get wrong. API snapshots often contain fields that were not known at the historical decision time, and naive same-bar execution can quietly overstate returns.

This project focuses on the mundane but important layer: clean datasets, point-in-time context, conservative fills, and testable strategy interfaces.

## Feature Overview

| Area | Included |
| --- | --- |
| Data ingestion | Gamma metadata, CLOB price history, Data API trades |
| Point-in-time safety | lifecycle event calendar, as-of context, lookahead audits |
| Backtesting | discrete simulation clock, strategy hooks, portfolio ledger |
| Fill modeling | latency bars, slippage, fees, cash caps, no-short default |
| Analytics | equity curve, fills, PnL, return, max drawdown summary |
| Order-book research | binary Up/Down merge, complete-set scans, replay metrics |
| Packaging | CLI, examples, pytest suite, MIT license |

## Project Structure

```text
polymarket-backtest/
├── src/polymarket_backtest/
│   ├── backtest/       # engine, portfolio, fills, order-book replay
│   ├── data/           # market calendar, PIT helpers, parquet store
│   ├── clients/        # public Polymarket API clients
│   ├── strategy/       # strategy interface and examples
│   ├── audit/          # lookahead and paper-gate helpers
│   └── examples/       # synthetic local datasets
├── examples/           # runnable scripts
├── tests/              # unit tests
└── README.md
```

## Install

```bash
git clone https://github.com/luuhongyii/polymarket-backtest.git
cd polymarket-backtest
python -m pip install -e ".[dev]"
```

Run the smoke example:

```bash
pm-backtest example
```

## Quick Start

```python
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
```

Example output:

```json
{
  "fills": 1,
  "final_equity": 104.0,
  "initial_equity": 99.8,
  "max_drawdown": 0.0,
  "pnl": 4.2,
  "return_pct": 4.21,
  "ticks": 4
}
```

## Download Public Market Data

Polymarket's public APIs expose market metadata through Gamma and price/order-book data through CLOB.

```bash
pm-backtest download-market btc-updown-15m-1770000000 --data-dir data/btc-demo
pm-backtest run-prices --data-dir data/btc-demo
```

The command writes:

- `market_events.parquet`
- `markets_meta.parquet`
- `prices.parquet`
- `equity_curve.parquet` after a run
- `fills.parquet` when simulated fills exist

## Strategy API

Strategies implement one method:

```python
from polymarket_backtest.backtest.execution import OrderIntent
from polymarket_backtest.strategy.base import Strategy

class MyStrategy(Strategy):
    def on_tick(self, ctx, portfolio, tradable_condition_ids):
        marks = ctx.last_prices()
        # Only data with timestamp <= ctx.now_ts is visible here.
        return [
            OrderIntent(
                token_id="...",
                condition_id="...",
                outcome_index=0,
                side="BUY",
                shares=10,
                limit_price=0.45,
            )
        ]
```

The engine applies latency and fill assumptions after the strategy decision. By default, buy orders are capped by cash and sell orders are capped by current position.

## Data Sources

| Source | Purpose | Auth |
| --- | --- | --- |
| Gamma API | market metadata, slugs, outcomes, lifecycle fields | public |
| CLOB API | price history, order books, spreads, midpoint data | public for research endpoints |
| Data API | public trades and account-level public activity | public |
| Local files | CSV/parquet datasets for reproducible experiments | local |

## Correctness Principles

- Do not use raw Gamma `closed` or `outcomePrices` fields inside a simulation loop.
- Convert metadata snapshots into lifecycle events first.
- At tick `t`, strategies should only read observations with event time `<= t`.
- Model fill latency explicitly; same-bar fills are a common source of lookahead.
- Store downloaded datasets locally before research runs so results are reproducible.

## Roadmap

- richer order-book queue models
- WebSocket capture schema
- multi-market portfolio constraints
- settlement adapters for on-chain resolution data
- benchmark datasets for reproducible examples
- dashboard-ready report exports

## Contributing

Issues and pull requests are welcome. Good first contributions include:

- new strategy examples
- additional performance metrics
- cleaner public dataset loaders
- order-book replay tests
- documentation fixes in any supported language

## License

MIT. See [LICENSE](LICENSE).

## Star The Repo

If this helps your Polymarket research, consider starring the repository so other researchers can find it.

Not financial advice. This software is for research and education.
