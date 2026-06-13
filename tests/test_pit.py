import pandas as pd
import pytest

from polymarket_backtest.data.pit import (
    LookaheadError,
    as_of_slice,
    assert_no_future_rows,
    last_observation,
    merge_asof_pit,
)


def test_as_of_slice_filters():
    frame = pd.DataFrame({"ts": [1, 2, 3], "price": [0.4, 0.5, 0.6]})
    out = as_of_slice(frame, 2)
    assert list(out["ts"]) == [1, 2]

    with pytest.raises(LookaheadError):
        assert_no_future_rows(frame, 1)


def test_last_observation_per_token():
    frame = pd.DataFrame(
        {
            "token_id": ["a", "a", "b", "b"],
            "ts": [1, 3, 2, 4],
            "price": [0.1, 0.2, 0.3, 0.4],
        }
    )
    out = last_observation(frame, 3, group_cols=["token_id"])
    assert len(out) == 2
    a_row = out[out["token_id"] == "a"].iloc[0]
    assert a_row["ts"] == 3
    assert a_row["price"] == 0.2


def test_merge_asof_backward_only():
    left = pd.DataFrame({"ts": [10], "x": [1]})
    right = pd.DataFrame({"ts": [5, 15], "y": [100, 200]})
    merged = merge_asof_pit(left, right, on="ts")
    assert merged["y"].iloc[0] == 100
