from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Position:
    token_id: str
    condition_id: str
    outcome_index: int
    shares: float = 0.0
    avg_cost: float = 0.0


@dataclass
class Portfolio:
    cash: float
    positions: dict[str, Position] = field(default_factory=dict)

    def get(self, token_id: str) -> Position | None:
        return self.positions.get(token_id)

    def apply_fill(
        self,
        *,
        token_id: str,
        condition_id: str,
        outcome_index: int,
        side: str,
        shares: float,
        price: float,
        fee_bps: float = 0.0,
    ) -> None:
        notional = shares * price
        fee = notional * (fee_bps / 10_000.0)
        pos = self.positions.get(token_id)
        if pos is None:
            pos = Position(
                token_id=token_id,
                condition_id=condition_id,
                outcome_index=outcome_index,
            )
            self.positions[token_id] = pos

        if side.upper() == "BUY":
            self.cash -= notional + fee
            new_shares = pos.shares + shares
            if new_shares > 0:
                pos.avg_cost = (pos.avg_cost * pos.shares + price * shares) / new_shares
            pos.shares = new_shares
        elif side.upper() == "SELL":
            self.cash += notional - fee
            pos.shares -= shares
            if pos.shares <= 1e-12:
                pos.shares = 0.0
                pos.avg_cost = 0.0
        else:
            raise ValueError(f"Unknown side: {side}")

    def mark_to_market(self, marks: pd.DataFrame) -> float:
        """marks: token_id, price columns from last observable quotes."""
        equity = self.cash
        if marks.empty:
            return equity
        price_map = dict(zip(marks["token_id"], marks["price"]))
        for token_id, pos in self.positions.items():
            px = price_map.get(token_id)
            if px is not None:
                equity += pos.shares * px
        return equity

    def settle_resolved(
        self,
        calendar,
        as_of_ts: int,
    ) -> float:
        """Cash out resolved positions using calendar (PIT resolution only)."""
        payout = 0.0
        to_remove: list[str] = []
        for token_id, pos in self.positions.items():
            settle_px = calendar.settlement_price(
                pos.condition_id, pos.outcome_index, as_of_ts
            )
            if settle_px is None:
                continue
            payout += pos.shares * settle_px
            to_remove.append(token_id)
        for token_id in to_remove:
            del self.positions[token_id]
        self.cash += payout
        return payout
