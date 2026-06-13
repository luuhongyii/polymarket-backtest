from __future__ import annotations

import pandas as pd

from polymarket_backtest.data.calendar import MarketCalendar, lifecycle_events_to_frame
from polymarket_backtest.data.schema import MarketEvent


def build_synthetic_dataset() -> tuple[MarketCalendar, pd.DataFrame]:
    """Small deterministic market for smoke tests and CLI demos."""
    condition_id = "0xsynthetic"
    events = lifecycle_events_to_frame(
        [
            MarketEvent(condition_id=condition_id, event_type="listed", ts=100, market_id="1"),
            MarketEvent(condition_id=condition_id, event_type="closed", ts=500, market_id="1"),
            MarketEvent(
                condition_id=condition_id,
                event_type="resolved",
                ts=500,
                market_id="1",
                winning_outcome_index=0,
            ),
        ]
    )
    meta = pd.DataFrame(
        [
            {
                "condition_id": condition_id,
                "market_id": "1",
                "slug": "synthetic-market",
                "question": "Will the synthetic outcome resolve yes?",
                "token_yes": "yes-token",
                "token_no": "no-token",
                "outcomes": ["Yes", "No"],
                "end_date_ts": 500,
            }
        ]
    )
    prices = pd.DataFrame(
        [
            {"token_id": "yes-token", "ts": 100, "price": 0.40},
            {"token_id": "yes-token", "ts": 200, "price": 0.42},
            {"token_id": "yes-token", "ts": 300, "price": 0.55},
            {"token_id": "yes-token", "ts": 400, "price": 0.82},
            {"token_id": "no-token", "ts": 100, "price": 0.60},
            {"token_id": "no-token", "ts": 200, "price": 0.58},
            {"token_id": "no-token", "ts": 300, "price": 0.45},
            {"token_id": "no-token", "ts": 400, "price": 0.18},
        ]
    )
    return MarketCalendar(events, meta), prices
