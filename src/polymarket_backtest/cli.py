from __future__ import annotations

import argparse
import json
from pathlib import Path

from polymarket_backtest.backtest import BacktestEngine, FillModel
from polymarket_backtest.clients.gamma import GammaClient, parse_token_ids
from polymarket_backtest.data.calendar import MarketCalendar
from polymarket_backtest.data.ingest import DataIngester
from polymarket_backtest.data.store import ParquetStore
from polymarket_backtest.examples.synthetic import build_synthetic_dataset
from polymarket_backtest.strategy.examples import HoldToResolutionExample
from polymarket_backtest.timeutil import to_unix_seconds


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="polymarket-backtest",
        description="Point-in-time backtesting tools for Polymarket research.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    example = sub.add_parser("example", help="Run a local synthetic backtest.")
    example.add_argument("--initial-cash", type=float, default=100.0)

    download = sub.add_parser(
        "download-market",
        help="Download public market metadata and CLOB price history by slug.",
    )
    download.add_argument("slug", help="Polymarket market slug.")
    download.add_argument("--data-dir", default="data", help="Output parquet directory.")
    download.add_argument("--start-ts", default=None, help="Start timestamp, unix seconds or ISO.")
    download.add_argument("--end-ts", default=None, help="End timestamp, unix seconds or ISO.")
    download.add_argument("--fidelity", type=int, default=1, help="Price history fidelity in minutes.")
    download.add_argument("--interval", default="max", help="CLOB history interval.")

    run_prices = sub.add_parser(
        "run-prices",
        help="Run the example strategy against parquet files from download-market.",
    )
    run_prices.add_argument("--data-dir", default="data")
    run_prices.add_argument("--initial-cash", type=float, default=10_000.0)
    run_prices.add_argument("--entry-threshold", type=float, default=0.45)
    run_prices.add_argument("--size", type=float, default=10.0)

    args = parser.parse_args(argv)
    if args.command == "example":
        return _example(args.initial_cash)
    if args.command == "download-market":
        return _download_market(args)
    if args.command == "run-prices":
        return _run_prices(args)
    parser.error(f"unknown command: {args.command}")
    return 2


def _example(initial_cash: float) -> int:
    calendar, prices = build_synthetic_dataset()
    engine = BacktestEngine(
        calendar=calendar,
        prices=prices,
        initial_cash=initial_cash,
        fill_model=FillModel(slippage_bps=0.0),
    )
    result = engine.run(HoldToResolutionExample(entry_threshold=0.45, size=10.0))
    print(json.dumps(result.summary(), indent=2, sort_keys=True))
    return 0


def _download_market(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir)
    store = ParquetStore(data_dir)
    gamma = GammaClient()
    ingester = DataIngester(data_dir)
    try:
        market = gamma.get_market_by_slug(args.slug)
        if not market:
            raise SystemExit(f"market not found: {args.slug}")
        calendar = MarketCalendar.from_gamma_markets([market])
        tokens = parse_token_ids(market)
        if not tokens:
            raise SystemExit(f"market has no CLOB token ids: {args.slug}")
        store.write("market_events", calendar.events)
        if calendar.market_meta is not None:
            store.write("markets_meta", calendar.market_meta)
        prices = ingester.ingest_price_history(
            tokens,
            start_ts=to_unix_seconds(args.start_ts) if args.start_ts else None,
            end_ts=to_unix_seconds(args.end_ts) if args.end_ts else None,
            fidelity=args.fidelity,
            interval=args.interval,
        )
    finally:
        gamma.close()
        ingester.close()

    payload = {
        "slug": args.slug,
        "tokens": len(tokens),
        "price_rows": int(len(prices)),
        "data_dir": str(data_dir),
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def _run_prices(args: argparse.Namespace) -> int:
    store = ParquetStore(args.data_dir)
    events = store.read("market_events")
    meta = store.read("markets_meta")
    prices = store.read("prices")
    calendar = MarketCalendar(events, meta)
    engine = BacktestEngine(
        calendar=calendar,
        prices=prices,
        initial_cash=args.initial_cash,
        fill_model=FillModel(slippage_bps=10.0),
    )
    result = engine.run(
        HoldToResolutionExample(
            entry_threshold=args.entry_threshold,
            size=args.size,
        )
    )
    print(json.dumps(result.summary(), indent=2, sort_keys=True))
    if not result.fills.empty:
        fills_path = Path(args.data_dir) / "fills.parquet"
        result.fills.to_parquet(fills_path, index=False)
    curve_path = Path(args.data_dir) / "equity_curve.parquet"
    result.equity_curve.to_parquet(curve_path, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
