from __future__ import annotations

from datetime import datetime, timezone
from typing import Union

import pandas as pd

TimestampLike = Union[int, float, datetime, pd.Timestamp, str]

_MS_THRESHOLD = 10**12


def to_unix_seconds(ts: TimestampLike) -> int:
    """Normalize timestamps to UTC unix seconds (int)."""
    if isinstance(ts, (int, float)):
        value = int(ts)
        if value >= _MS_THRESHOLD:
            return value // 1000
        return value
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    if isinstance(ts, pd.Timestamp):
        return int(ts.tz_convert("UTC").timestamp())
    if isinstance(ts, str):
        parsed = pd.to_datetime(ts, utc=True)
        return int(parsed.timestamp())
    raise TypeError(f"Unsupported timestamp type: {type(ts)!r}")


def to_unix_millis(ts: TimestampLike) -> int:
    """Normalize timestamps to UTC unix milliseconds (int)."""
    if ts in (None, "", 0, "0"):
        return 0
    if isinstance(ts, str):
        try:
            value = int(float(ts.strip()))
            if value >= _MS_THRESHOLD:
                return value
            return value * 1000
        except ValueError:
            return to_unix_seconds(ts) * 1000
    if isinstance(ts, (int, float)):
        value = int(ts)
        if value >= _MS_THRESHOLD:
            return value
        return value * 1000
    return to_unix_seconds(ts) * 1000


def utc_now_seconds() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def utc_now_millis() -> int:
    return utc_now_seconds() * 1000
