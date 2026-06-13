from polymarket_backtest.data.calendar import (
    MarketCalendar,
    build_lifecycle_events,
    infer_winning_outcome_index,
)


def test_resolution_not_visible_before_close():
    market = {
        "conditionId": "0xabc",
        "id": "1",
        "slug": "test-market",
        "createdAt": "2024-01-01T00:00:00Z",
        "startDate": "2024-01-01T00:00:00Z",
        "endDate": "2024-12-31T00:00:00Z",
        "closed": True,
        "closedTime": "2024-06-01T12:00:00Z",
        "outcomePrices": '["0.01", "0.99"]',
        "clobTokenIds": '["111", "222"]',
        "outcomes": '["Yes", "No"]',
    }
    events = build_lifecycle_events(market)
    cal = MarketCalendar.from_gamma_markets([market])

    before = cal.state_at("0xabc", "2024-05-01T00:00:00Z")
    assert events
    assert before.listed is True
    assert before.closed is False
    assert before.resolved is False
    assert before.winning_outcome_index is None

    after = cal.state_at("0xabc", "2024-07-01T00:00:00Z")
    assert after.closed is True
    assert after.resolved is True
    assert after.winning_outcome_index == 1

    assert cal.settlement_price("0xabc", 1, "2024-05-01") is None
    assert cal.settlement_price("0xabc", 1, "2024-07-01") == 1.0
    assert cal.settlement_price("0xabc", 0, "2024-07-01") == 0.0


def test_infer_winner():
    assert infer_winning_outcome_index([0.02, 0.98]) == 1
    assert infer_winning_outcome_index([0.6, 0.4]) == 0
