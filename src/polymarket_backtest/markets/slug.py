from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Literal

Coin = Literal["btc", "eth", "sol", "xrp"]
PeriodMinutes = Literal[5, 15, 60, 240, 1440]


@dataclass(frozen=True)
class TimeBucket:
    slug_suffix: str
    start_ts: int
    end_ts: int


def _bucket_5m(now_sec: int) -> TimeBucket:
    interval = 5 * 60
    start = (now_sec // interval) * interval
    return TimeBucket(slug_suffix=str(start), start_ts=start, end_ts=start + interval)


def _bucket_15m(now_sec: int) -> TimeBucket:
    interval = 15 * 60
    start = (now_sec // interval) * interval
    return TimeBucket(slug_suffix=str(start), start_ts=start, end_ts=start + interval)


def generate_market_slug(coin: Coin, minutes: PeriodMinutes, now_sec: int | None = None) -> TimeBucket:
    from polymarket_backtest.timeutil import utc_now_seconds

    now = now_sec if now_sec is not None else utc_now_seconds()
    if minutes == 5:
        bucket = _bucket_5m(now)
    elif minutes == 15:
        bucket = _bucket_15m(now)
    else:
        raise ValueError(f"Period {minutes}m slug helper only supports 5 and 15 for now")
    return TimeBucket(
        slug_suffix=bucket.slug_suffix,
        start_ts=bucket.start_ts,
        end_ts=bucket.end_ts,
    )


def full_slug(coin: Coin, minutes: PeriodMinutes, bucket: TimeBucket) -> str:
    if minutes == 5:
        return f"{coin}-updown-5m-{bucket.slug_suffix}"
    if minutes == 15:
        return f"{coin}-updown-15m-{bucket.slug_suffix}"
    raise ValueError(f"Unsupported minutes: {minutes}")


def iter_recent_buckets(
    coin: Coin,
    minutes: PeriodMinutes,
    *,
    count: int,
    now_sec: int | None = None,
) -> Iterator[tuple[str, TimeBucket]]:
    from polymarket_backtest.timeutil import utc_now_seconds

    interval = minutes * 60
    now = now_sec if now_sec is not None else utc_now_seconds()
    start_cursor = (now // interval) * interval
    for i in range(count):
        ts = start_cursor - i * interval
        bucket = TimeBucket(
            slug_suffix=str(ts),
            start_ts=ts,
            end_ts=ts + interval,
        )
        yield full_slug(coin, minutes, bucket), bucket
