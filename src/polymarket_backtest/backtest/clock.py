from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

import pandas as pd

from polymarket_backtest.timeutil import to_unix_seconds


@dataclass(frozen=True)
class SimulationClock:
    """
    Discrete simulation timeline.

    Bars are observation timestamps from price history. The engine runs the
    strategy at each tick using only data with event time <= tick.
    """

    ticks: tuple[int, ...]

    @classmethod
    def from_prices(
        cls,
        prices: pd.DataFrame,
        *,
        time_col: str = "ts",
        freq: str | None = None,
        start_ts: int | None = None,
        end_ts: int | None = None,
    ) -> SimulationClock:
        if prices.empty:
            return cls(ticks=())
        series = prices[time_col].astype("int64")
        if start_ts is not None:
            series = series[series >= to_unix_seconds(start_ts)]
        if end_ts is not None:
            series = series[series <= to_unix_seconds(end_ts)]
        if freq:
            idx = pd.to_datetime(series, unit="s", utc=True)
            frame = pd.DataFrame({"ts": series.values}, index=idx)
            resampled = frame.resample(freq).last().dropna()
            ticks = tuple(int(t) for t in resampled["ts"].astype("int64").tolist())
        else:
            ticks = tuple(sorted(series.unique().tolist()))
        return cls(ticks=ticks)

    def __iter__(self) -> Iterator[int]:
        yield from self.ticks

    def __len__(self) -> int:
        return len(self.ticks)
