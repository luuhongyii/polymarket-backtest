import pandas as pd
import pytest

from polymarket_backtest.backtest.orderbook_replay import OrderbookReplayEngine, ReplayConfig


def test_replay_metrics_charge_taker_top_up_fees():
    fills = pd.DataFrame(
        [
            {
                "ts_sec": 100,
                "outcome": "Up",
                "side": "BUY",
                "price": 0.45,
                "size": 10.0,
                "action": "QUOTE",
                "slug": "btc-updown-15m-1",
                "fee_usd": 0.0,
            },
            {
                "ts_sec": 110,
                "outcome": "Down",
                "side": "BUY",
                "price": 0.50,
                "size": 10.0,
                "action": "FAST_TOP_UP",
                "slug": "btc-updown-15m-1",
                "fee_usd": 10.0 * 0.07 * 0.50 * 0.50,
            },
        ]
    )

    engine = OrderbookReplayEngine(replay=ReplayConfig(polymarket_taker_fee_rate=0.07))
    metrics = engine._metrics(fills, "btc-updown-15m-1")

    assert metrics["pair_cost_vwap"] == pytest.approx(0.95)
    assert metrics["gross_pair_edge_per_share"] == pytest.approx(0.05)
    assert metrics["taker_fee_usd"] == pytest.approx(0.175)
    assert metrics["net_pair_edge_usd"] == pytest.approx(0.325)
    assert metrics["net_pair_edge_per_share"] == pytest.approx(0.0325)
