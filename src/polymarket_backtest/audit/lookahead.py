from __future__ import annotations

import pandas as pd

from polymarket_backtest.data.pit import LookaheadError, assert_no_future_rows


class LookaheadViolation(LookaheadError):
    pass


class LookaheadAuditor:
    """Static checks on panels before simulation."""

    @staticmethod
    def validate_price_panel(prices: pd.DataFrame, time_col: str = "ts") -> None:
        if prices.empty:
            return
        required = {"token_id", time_col, "price"}
        missing = required - set(prices.columns)
        if missing:
            raise LookaheadViolation(f"Price panel missing columns: {missing}")
        if prices.duplicated(subset=["token_id", time_col]).any():
            raise LookaheadViolation("Duplicate (token_id, ts) rows in price panel")
        if prices[time_col].isna().any() or prices["price"].isna().any():
            raise LookaheadViolation("NaN timestamps or prices in panel")

    @staticmethod
    def validate_trade_panel(trades: pd.DataFrame, time_col: str = "timestamp") -> None:
        if trades.empty:
            return
        if time_col not in trades.columns:
            raise LookaheadViolation(f"Trades missing {time_col}")
        if trades[time_col].isna().any():
            raise LookaheadViolation("NaN trade timestamps")

    @staticmethod
    def assert_context_clean(
        panel: pd.DataFrame,
        as_of_ts: int,
        time_col: str = "ts",
    ) -> None:
        """Runtime guard: call inside custom data loaders."""
        assert_no_future_rows(panel, as_of_ts, time_col=time_col)

    @staticmethod
    def warn_metadata_snapshot(ingested_at_ts: int, sim_start_ts: int) -> str | None:
        """
        Gamma bulk downloads are a *snapshot*: fields like `closed` reflect
        state at download time. Lifecycle events encode when that knowledge
        became available; prefer MarketCalendar over raw snapshot flags in sim.
        """
        if ingested_at_ts < sim_start_ts:
            return (
                "Market metadata snapshot predates simulation start — OK if you "
                "use event-sourced MarketCalendar, not raw `closed` flags."
            )
        return (
            "Metadata ingested after sim start — ensure lifecycle events, not "
            "snapshot fields, drive tradability/resolution in the loop."
        )
