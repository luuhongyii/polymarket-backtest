from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from polymarket_backtest.data.orderbook import merge_up_down_quotes
from polymarket_backtest.strategy.complete_set import (
    ActionKind,
    CompleteSetConfig,
    CompleteSetEngine,
    MarketInventory,
    TopOfBook,
    seconds_to_end_from_slug,
    target_shares,
)


@dataclass(frozen=True)
class ReplayConfig:
    """Conservative fill simulation for order-book replay."""

    min_opposite_leg_gap_sec: int = 40
    fill_cooldown_sec: int = 8
    max_fills_per_window: int = 60
    queue_participation: float = 0.12
    min_bid_depletion: float = 8.0
    one_fill_per_tick: bool = True
    aggregate_fills: bool = True
    charge_taker_fees: bool = True
    polymarket_taker_fee_rate: float = 0.07


@dataclass
class SimFill:
    ts_sec: int
    outcome: str
    side: str
    price: float
    size: float
    action: str
    slug: str
    fee_usd: float = 0.0


@dataclass
class WorkingOrderLite:
    outcome: str
    price: float
    remaining: float
    placed_ts: int


@dataclass
class ReplayState:
    inv: MarketInventory = field(default_factory=MarketInventory)
    orders: dict[str, WorkingOrderLite] = field(default_factory=dict)
    exposure_usd: float = 0.0
    first_fill_outcome: str | None = None
    first_fill_ts: int | None = None
    last_any_fill_ts: int | None = None
    fill_count: int = 0


def _row_tob(row: pd.Series, prefix: str) -> TopOfBook:
    return TopOfBook(
        best_bid=_f(row.get(f"{prefix}_best_bid")),
        best_bid_size=_f(row.get(f"{prefix}_best_bid_size")),
        best_ask=_f(row.get(f"{prefix}_best_ask")),
        best_ask_size=_f(row.get(f"{prefix}_best_ask_size")),
        last_trade_price=_f(row.get(f"{prefix}_last_trade_price")),
        ts_ms=int(row["ts"]),
    )


def _f(value) -> float | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return float(value)


def _is_lagging_leg(state: ReplayState, outcome: str) -> bool:
    if state.first_fill_outcome is None:
        return False
    return outcome != state.first_fill_outcome


def _can_fill_leg(state: ReplayState, outcome: str, ts_sec: int, replay: ReplayConfig) -> bool:
    if state.fill_count >= replay.max_fills_per_window:
        return False
    if state.last_any_fill_ts is not None and ts_sec - state.last_any_fill_ts < replay.fill_cooldown_sec:
        return False
    if (
        state.first_fill_outcome is not None
        and _is_lagging_leg(state, outcome)
        and state.first_fill_ts is not None
        and ts_sec - state.first_fill_ts < replay.min_opposite_leg_gap_sec
    ):
        return False
    return True


def _try_maker_fill(
    order: WorkingOrderLite,
    book: TopOfBook,
    prev_book: TopOfBook | None,
    replay: ReplayConfig,
    *,
    clip_size: float,
) -> float:
    if order.remaining <= 0:
        return 0.0
    if book.last_trade_price is not None and book.last_trade_price <= order.price + 1e-9:
        cap = book.best_bid_size if book.best_bid_size is not None else order.remaining
        raw = min(order.remaining, cap if cap > 0 else order.remaining, clip_size)
        return max(0.0, round(raw * max(replay.queue_participation, 0.25), 2))
    if (
        prev_book is not None
        and book.best_bid is not None
        and order.price >= book.best_bid - 1e-9
        and prev_book.best_bid_size is not None
        and book.best_bid_size is not None
    ):
        depleted = prev_book.best_bid_size - book.best_bid_size
        if depleted >= replay.min_bid_depletion:
            raw = min(order.remaining, clip_size, depleted * replay.queue_participation)
            if raw >= clip_size * 0.2:
                return max(0.0, round(raw, 2))
    return 0.0


def _record_fill_state(state: ReplayState, outcome: str, ts_sec: int) -> None:
    if state.first_fill_outcome is None:
        state.first_fill_outcome = outcome
        state.first_fill_ts = ts_sec
    state.last_any_fill_ts = ts_sec
    state.fill_count += 1


def _apply_fill(
    state: ReplayState,
    *,
    outcome: str,
    price: float,
    size: float,
    ts_sec: int,
    slug: str,
    action: str,
    replay: ReplayConfig,
) -> SimFill | None:
    if size <= 0:
        return None
    state.inv.record_fill(outcome, size, price, ts_sec)  # type: ignore[arg-type]
    if action in (ActionKind.TOP_UP.value, ActionKind.FAST_TOP_UP.value):
        state.inv.last_top_up_ts = ts_sec
    state.exposure_usd = abs(state.inv.imbalance) * 0.5
    _record_fill_state(state, outcome, ts_sec)
    return SimFill(
        ts_sec,
        outcome,
        "BUY",
        price,
        size,
        action,
        slug,
        fee_usd=_polymarket_fee_usd(action, price, size, replay),
    )


def _polymarket_fee_usd(action: str, price: float, size: float, replay: ReplayConfig) -> float:
    if not replay.charge_taker_fees:
        return 0.0
    if action not in (ActionKind.TOP_UP.value, ActionKind.FAST_TOP_UP.value):
        return 0.0
    if price <= 0 or size <= 0 or replay.polymarket_taker_fee_rate <= 0:
        return 0.0
    return float(size * replay.polymarket_taker_fee_rate * price * (1.0 - price))


def _should_replace(
    existing: WorkingOrderLite | None,
    price: float,
    size: float,
    ts_sec: int,
    min_replace_sec: int,
) -> bool:
    if existing is None:
        return True
    if ts_sec - existing.placed_ts < min_replace_sec:
        return False
    return abs(existing.price - price) > 1e-9 or abs(existing.remaining - size) > 0.5


class OrderbookReplayEngine:
    def __init__(
        self,
        cfg: CompleteSetConfig | None = None,
        replay: ReplayConfig | None = None,
    ) -> None:
        self.cfg = cfg or CompleteSetConfig()
        self.replay = replay or ReplayConfig()
        self.engine = CompleteSetEngine(self.cfg)

    def run(self, merged: pd.DataFrame, *, slug: str) -> tuple[pd.DataFrame, dict]:
        if merged.empty:
            return pd.DataFrame(), {"error": "empty merged book"}

        frame = merged.sort_values("ts").copy()
        frame["ts_sec"] = (frame["ts"] // 1000).astype(int)
        refresh_sec = max(1, self.cfg.refresh_millis // 1000)
        tick_times = sorted(frame["ts_sec"].unique())
        if refresh_sec > 1:
            bucketed: list[int] = []
            last: int | None = None
            for t in tick_times:
                if last is None or t - last >= refresh_sec:
                    bucketed.append(t)
                    last = t
            tick_times = bucketed

        state = ReplayState()
        fills: list[SimFill] = []
        prev_row: pd.Series | None = None
        min_replace_sec = max(1, self.cfg.min_replace_millis // 1000)

        for ts_sec in tick_times:
            visible = frame[frame["ts_sec"] <= ts_sec]
            if visible.empty:
                continue
            row = visible.iloc[-1]
            up_book = _row_tob(row, "up")
            down_book = _row_tob(row, "down")
            prev_up = _row_tob(prev_row, "up") if prev_row is not None else None
            prev_down = _row_tob(prev_row, "down") if prev_row is not None else None

            tick_fills: list[tuple[str, float, float, str]] = []
            tte = seconds_to_end_from_slug(slug, ts_sec) or 0
            clip = target_shares(self.cfg, slug, tte)
            for key, order in list(state.orders.items()):
                if not _can_fill_leg(state, order.outcome, ts_sec, self.replay):
                    continue
                book = up_book if order.outcome == "Up" else down_book
                prev = prev_up if order.outcome == "Up" else prev_down
                filled = _try_maker_fill(order, book, prev, self.replay, clip_size=clip)
                if filled > 0:
                    order.remaining -= filled
                    tick_fills.append((order.outcome, order.price, filled, ActionKind.QUOTE.value))
                if order.remaining <= 1e-9:
                    del state.orders[key]
                if self.replay.one_fill_per_tick and tick_fills:
                    break

            if self.replay.one_fill_per_tick and tick_fills:
                tick_fills = tick_fills[:1]

            for outcome, price, size, action in tick_fills:
                fill = _apply_fill(
                    state,
                    outcome=outcome,
                    price=price,
                    size=size,
                    ts_sec=ts_sec,
                    slug=slug,
                    action=action,
                    replay=self.replay,
                )
                if fill:
                    fills.append(fill)

            actions = self.engine.evaluate(
                slug=slug,
                up_book=up_book,
                down_book=down_book,
                inv=state.inv,
                now_sec=ts_sec,
                exposure_usd=state.exposure_usd,
            )

            desired: dict[str, WorkingOrderLite] = {}
            for act in actions:
                if act.kind == ActionKind.CANCEL:
                    continue
                if act.kind in (ActionKind.TOP_UP, ActionKind.FAST_TOP_UP):
                    if not _can_fill_leg(state, act.outcome, ts_sec, self.replay):
                        continue
                    fill = _apply_fill(
                        state,
                        outcome=act.outcome,
                        price=act.price,
                        size=act.size,
                        ts_sec=ts_sec,
                        slug=slug,
                        action=act.kind.value,
                        replay=self.replay,
                    )
                    if fill:
                        fills.append(fill)
                    continue
                if act.kind == ActionKind.QUOTE:
                    existing = state.orders.get(act.outcome)
                    if _should_replace(existing, act.price, act.size, ts_sec, min_replace_sec):
                        desired[act.outcome] = WorkingOrderLite(
                            outcome=act.outcome,
                            price=act.price,
                            remaining=act.size,
                            placed_ts=ts_sec if existing is None else existing.placed_ts,
                        )
                    elif existing is not None:
                        desired[act.outcome] = existing

            state.orders = desired
            prev_row = row

        fills_df = _aggregate_fills(fills) if self.replay.aggregate_fills and fills else (
            pd.DataFrame([f.__dict__ for f in fills]) if fills else pd.DataFrame()
        )
        metrics = self._metrics(fills_df, slug)
        return fills_df, metrics

    def _metrics(self, fills: pd.DataFrame, slug: str) -> dict:
        if fills.empty:
            return {"fills": 0, "slug": slug}
        ups = fills[fills["outcome"] == "Up"]
        dns = fills[fills["outcome"] == "Down"]
        paired = not ups.empty and not dns.empty
        gap = None
        pair_cost = None
        paired_shares = 0.0
        gross_pair_edge_per_share = None
        net_pair_edge_per_share = None
        gross_pair_edge_usd = 0.0
        net_pair_edge_usd = 0.0
        fee_usd = float(fills.get("fee_usd", pd.Series(dtype=float)).fillna(0.0).sum())
        if paired:
            gap = abs(int(ups["ts_sec"].min()) - int(dns["ts_sec"].min()))
            vu = (ups["price"] * ups["size"]).sum() / ups["size"].sum()
            vd = (dns["price"] * dns["size"]).sum() / dns["size"].sum()
            pair_cost = float(vu + vd)
            paired_shares = float(min(ups["size"].sum(), dns["size"].sum()))
            gross_pair_edge_per_share = 1.0 - pair_cost
            gross_pair_edge_usd = paired_shares * gross_pair_edge_per_share
            net_pair_edge_usd = gross_pair_edge_usd - fee_usd
            net_pair_edge_per_share = net_pair_edge_usd / paired_shares if paired_shares > 0 else None
        return {
            "slug": slug,
            "fills": int(len(fills)),
            "up_fills": int(len(ups)),
            "down_fills": int(len(dns)),
            "paired": paired,
            "first_leg_gap_sec": gap,
            "pair_cost_vwap": pair_cost,
            "paired_shares": paired_shares,
            "gross_pair_edge_per_share": gross_pair_edge_per_share,
            "net_pair_edge_per_share": net_pair_edge_per_share,
            "gross_pair_edge_usd": gross_pair_edge_usd,
            "net_pair_edge_usd": net_pair_edge_usd,
            "taker_fee_usd": fee_usd,
            "median_size": float(fills["size"].median()),
            "top_up_fills": int(fills["action"].isin(["TOP_UP", "FAST_TOP_UP"]).sum()),
            "quote_fills": int((fills["action"] == "QUOTE").sum()),
            "final_up": float(ups["size"].sum()) if not ups.empty else 0.0,
            "final_down": float(dns["size"].sum()) if not dns.empty else 0.0,
        }


def _aggregate_fills(fills: list[SimFill]) -> pd.DataFrame:
    """Merge consecutive same-outcome fills into fewer clip-sized events."""
    if not fills:
        return pd.DataFrame()
    rows: list[dict] = []
    cur: SimFill | None = None
    for f in fills:
        if (
            cur is not None
            and cur.outcome == f.outcome
            and cur.action == f.action
            and abs(cur.price - f.price) < 0.011
            and f.ts_sec - cur.ts_sec <= 30
        ):
            total_size = cur.size + f.size
            cur = SimFill(
                ts_sec=f.ts_sec,
                outcome=f.outcome,
                side=f.side,
                price=(cur.price * cur.size + f.price * f.size) / total_size,
                size=total_size,
                action=f.action,
                slug=f.slug,
                fee_usd=cur.fee_usd + f.fee_usd,
            )
        else:
            if cur is not None:
                rows.append(cur.__dict__)
            cur = f
    if cur is not None:
        rows.append(cur.__dict__)
    return pd.DataFrame(rows)


def prepare_merged_book(
    up: pd.DataFrame,
    down: pd.DataFrame,
    *,
    tolerance_ms: int = 500,
) -> pd.DataFrame:
    return merge_up_down_quotes(up, down, tolerance_ms=tolerance_ms)


def compare_to_reference_trades(
    sim: pd.DataFrame,
    reference: pd.DataFrame,
    *,
    slug: str,
) -> dict:
    ref = reference[reference["slug"] == slug].copy()
    if sim.empty or ref.empty:
        return {"error": "missing sim or reference rows", "slug": slug}

    def leg_gap(frame: pd.DataFrame, ts_col: str) -> float | None:
        ups = frame[frame["outcome"] == "Up"]
        dns = frame[frame["outcome"] == "Down"]
        if ups.empty or dns.empty:
            return None
        return abs(int(ups[ts_col].min()) - int(dns[ts_col].min()))

    def pair_cost(frame: pd.DataFrame) -> float | None:
        ups = frame[frame["outcome"] == "Up"]
        dns = frame[frame["outcome"] == "Down"]
        if ups.empty or dns.empty:
            return None
        vu = (ups["price"] * ups["size"]).sum() / ups["size"].sum()
        vd = (dns["price"] * dns["size"]).sum() / dns["size"].sum()
        return float(vu + vd)

    ref_gap = leg_gap(ref, "timestamp")
    s_gap = leg_gap(sim, "ts_sec")
    ref_pc = pair_cost(ref)
    s_pc = pair_cost(sim)

    scores: list[float] = []
    if ref_gap is not None and s_gap is not None:
        scores.append(max(0.0, 1.0 - abs(ref_gap - s_gap) / max(ref_gap, 1)))
    if ref_pc is not None and s_pc is not None:
        scores.append(max(0.0, 1.0 - abs(ref_pc - s_pc) / 0.2))
    ref_med = float(ref["size"].median())
    s_med = float(sim["size"].median())
    scores.append(max(0.0, 1.0 - abs(ref_med - s_med) / max(ref_med, 1.0)))

    ref_paired = (ref["outcome"] == "Up").any() and (ref["outcome"] == "Down").any()
    s_paired = (sim["outcome"] == "Up").any() and (sim["outcome"] == "Down").any()
    scores.append(1.0 if ref_paired and s_paired else 0.0)

    ref_n = int(len(ref))
    s_n = int(len(sim))
    scores.append(max(0.0, 1.0 - abs(ref_n - s_n) / max(ref_n, 1)))

    return {
        "slug": slug,
        "replication_score": float(np.mean(scores)) if scores else 0.0,
        "score_breakdown": {
            "leg_gap": scores[0] if len(scores) > 0 else None,
            "pair_cost": scores[1] if len(scores) > 1 else None,
            "median_size": scores[2] if len(scores) > 2 else None,
            "paired": scores[3] if len(scores) > 3 else None,
            "trade_count": scores[4] if len(scores) > 4 else None,
        },
        "reference": {
            "trades": ref_n,
            "first_leg_gap_sec": ref_gap,
            "pair_cost_vwap": ref_pc,
            "median_size": ref_med,
        },
        "simulated": {
            "fills": s_n,
            "first_leg_gap_sec": s_gap,
            "pair_cost_vwap": s_pc,
            "median_size": s_med,
        },
    }
