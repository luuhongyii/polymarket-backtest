# polymarket-backtest

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

Point-in-time backtesting framework for Polymarket strategy research.

This repository is a clean Python extraction from a larger research workspace. It is not a trading bot and it does not require private keys. The focus is reproducible offline research:

- point-in-time market calendars, so closed/resolved fields are not leaked into earlier simulation ticks
- CLOB price-history ingestion for public Polymarket token prices
- strategy interface that receives only as-of data
- latency, slippage, fee, cash, and position-aware fill simulation
- portfolio marking and resolution settlement
- order-book replay utilities for binary complete-set strategies

## Why This Exists

Polymarket research code often mixes notebooks, API snapshots, account analysis, and paper-trading services. That is useful internally but hard to reuse. This package keeps the reusable backtesting layer separate from execution systems and private research artifacts.

The scope is deliberately narrow: a standalone Python backtest library that can run from public market data and local parquet files.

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

## Quickstart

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

## Download Public Market Data

Polymarket's public market data APIs expose market metadata through Gamma and price/order-book data through CLOB. For example:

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

## Correctness Principles

- Never use raw Gamma `closed` or `outcomePrices` fields inside a simulation loop.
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

Not financial advice. This software is for research and education.
