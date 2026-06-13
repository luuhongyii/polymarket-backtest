from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal

Outcome = Literal["Up", "Down"]


@dataclass(frozen=True)
class CompleteSetConfig:
    """Configuration for two-sided complete-set market making decisions."""

    min_edge: float = 0.001
    improve_ticks: int = 0
    tick_size: float = 0.01
    max_skew_ticks: int = 1
    imbalance_for_max_skew: float = 200.0

    top_up_enabled: bool = True
    top_up_seconds_to_end: int = 120
    top_up_min_shares: float = 10.0

    fast_top_up_enabled: bool = True
    fast_top_up_min_shares: float = 10.0
    fast_top_up_min_sec_after_fill: int = 3
    fast_top_up_max_sec_after_fill: int = 120
    fast_top_up_cooldown_sec: float = 45.0
    fast_top_up_min_edge: float = 0.0

    taker_max_spread: float = 0.02
    refresh_millis: int = 500
    min_seconds_to_end: int = 0
    max_seconds_to_end: int = 900

    bankroll_usd: float | None = None
    max_order_bankroll_fraction: float = 0.0
    max_total_bankroll_fraction: float = 0.0

    # Optional profile-calibration knobs.
    use_profile_sizing: bool = False
    quote_at_best_bid: bool = False
    quote_lagging_only_threshold: float = 10.0
    top_up_min_hedged_edge: float = 0.0
    min_replace_millis: int = 5000


@dataclass
class TopOfBook:
    best_bid: float | None = None
    best_bid_size: float | None = None
    best_ask: float | None = None
    best_ask_size: float | None = None
    last_trade_price: float | None = None
    ts_ms: int = 0

    @property
    def is_valid(self) -> bool:
        return (
            self.best_bid is not None
            and self.best_bid > 0
            and self.best_ask is not None
            and self.best_ask > 0
        )

    @property
    def mid(self) -> float | None:
        if not self.is_valid:
            return None
        return (self.best_bid + self.best_ask) / 2.0

    @property
    def spread(self) -> float | None:
        if not self.is_valid:
            return None
        return self.best_ask - self.best_bid


@dataclass
class MarketInventory:
    up_shares: float = 0.0
    down_shares: float = 0.0
    last_up_fill_ts: int | None = None
    last_down_fill_ts: int | None = None
    last_up_fill_price: float | None = None
    last_down_fill_price: float | None = None
    last_top_up_ts: int | None = None

    @property
    def imbalance(self) -> float:
        return self.up_shares - self.down_shares

    def record_fill(self, outcome: Outcome, shares: float, price: float, ts_sec: int) -> None:
        if outcome == "Up":
            self.up_shares += shares
            self.last_up_fill_ts = ts_sec
            self.last_up_fill_price = price
        else:
            self.down_shares += shares
            self.last_down_fill_ts = ts_sec
            self.last_down_fill_price = price


@dataclass
class WorkingOrder:
    outcome: Outcome
    price: float
    size: float
    remaining: float


class ActionKind(str, Enum):
    QUOTE = "QUOTE"
    TOP_UP = "TOP_UP"
    FAST_TOP_UP = "FAST_TOP_UP"
    CANCEL = "CANCEL"


@dataclass
class StrategyAction:
    kind: ActionKind
    outcome: Outcome
    price: float
    size: float
    reason: str = ""


def classify_series(slug: str) -> str:
    rules = [
        ("btc-updown-5m-", "btc-5m"),
        ("btc-updown-15m-", "btc-15m"),
        ("eth-updown-5m-", "eth-5m"),
        ("eth-updown-15m-", "eth-15m"),
        ("bitcoin-up-or-down-", "btc-1h"),
        ("ethereum-up-or-down-", "eth-1h"),
    ]
    for prefix, label in rules:
        if slug.startswith(prefix):
            return label
    return "other"


def max_seconds_for_slug(slug: str) -> int:
    if "-5m-" in slug:
        return 300
    if "-15m-" in slug:
        return 900
    return 3600


def seconds_to_end_from_slug(slug: str, ts_sec: int) -> int | None:
    if "-5m-" in slug:
        bucket = int(slug.rsplit("-", 1)[-1])
        return bucket + 300 - ts_sec
    if "-15m-" in slug:
        bucket = int(slug.rsplit("-", 1)[-1])
        return bucket + 900 - ts_sec
    return None


def profile_replica_shares(slug: str, seconds_to_end: int) -> float:
    """Example size ladder for calibrated strategy profiles."""
    s = int(seconds_to_end)
    if slug.startswith("btc-updown-15m-"):
        if s < 60:
            return 20.0
        if s < 180:
            return 28.0
        if s < 300:
            return 38.0
        if s < 600:
            return 45.0
        return 48.0
    if slug.startswith("eth-updown-15m-"):
        if s < 60:
            return 14.0
        if s < 180:
            return 16.0
        if s < 300:
            return 18.0
        if s < 600:
            return 20.0
        return 22.0
    return replica_shares(slug, seconds_to_end)


def target_shares(cfg: CompleteSetConfig, slug: str, seconds_to_end: int) -> float:
    if cfg.use_profile_sizing:
        return profile_replica_shares(slug, seconds_to_end)
    return replica_shares(slug, seconds_to_end)


def replica_shares(slug: str, seconds_to_end: int) -> float:
    s = int(seconds_to_end)
    if slug.startswith("btc-updown-15m-"):
        if s < 60:
            return 11.0
        if s < 180:
            return 13.0
        if s < 300:
            return 17.0
        if s < 600:
            return 19.0
        return 20.0
    if slug.startswith("eth-updown-15m-"):
        if s < 60:
            return 8.0
        if s < 180:
            return 10.0
        if s < 300:
            return 12.0
        if s < 600:
            return 13.0
        return 14.0
    if slug.startswith("btc-updown-5m-"):
        if s < 30:
            return 40.0
        if s < 60:
            return 50.0
        if s < 120:
            return 54.0
        if s < 180:
            return 60.0
        return 65.0
    return 15.0


def round_to_tick(value: float, tick_size: float) -> float:
    if tick_size <= 0:
        return value
    ticks = round(value / tick_size)
    return ticks * tick_size


def calculate_skew_ticks(inv: MarketInventory, cfg: CompleteSetConfig) -> tuple[int, int]:
    imbalance = inv.imbalance
    skew_up = skew_down = 0
    if cfg.imbalance_for_max_skew <= 0 or cfg.max_skew_ticks <= 0:
        return skew_up, skew_down
    ratio = min(1.0, abs(imbalance) / cfg.imbalance_for_max_skew)
    skew = int(round(ratio * cfg.max_skew_ticks))
    if imbalance > 0:
        skew_down = skew
        skew_up = -skew
    elif imbalance < 0:
        skew_up = skew
        skew_down = -skew
    return skew_up, skew_down


def calculate_entry_price(
    book: TopOfBook,
    cfg: CompleteSetConfig,
    skew_ticks: int,
) -> float | None:
    if not book.is_valid:
        return None
    assert book.best_bid is not None and book.best_ask is not None
    if cfg.quote_at_best_bid:
        entry = book.best_bid
        entry = round_to_tick(entry, cfg.tick_size)
        if entry < 0.01 or entry > 0.99:
            return None
        return entry
    mid = book.mid
    spread = book.spread
    assert mid is not None and spread is not None
    effective_improve = cfg.improve_ticks + skew_ticks
    if spread >= 0.06:
        entry = mid - cfg.tick_size * max(0, cfg.improve_ticks - skew_ticks)
    else:
        improved_bid = book.best_bid + cfg.tick_size * effective_improve
        entry = min(improved_bid, mid)
    entry = round_to_tick(entry, cfg.tick_size)
    if entry < 0.01 or entry > 0.99:
        return None
    if entry >= book.best_ask:
        entry = book.best_ask - cfg.tick_size
        if entry < 0.01:
            return None
    return entry


def has_minimum_edge(up_price: float, down_price: float, cfg: CompleteSetConfig) -> bool:
    return (1.0 - (up_price + down_price)) >= cfg.min_edge


def complete_set_edge(up_book: TopOfBook, down_book: TopOfBook) -> float | None:
    if not up_book.is_valid or not down_book.is_valid:
        return None
    assert up_book.best_bid is not None and down_book.best_bid is not None
    return 1.0 - up_book.best_bid - down_book.best_bid


def _cap_shares(
    shares: float,
    price: float,
    cfg: CompleteSetConfig,
    exposure_usd: float,
) -> float | None:
    if price <= 0:
        return None
    out = shares
    if cfg.bankroll_usd and cfg.max_order_bankroll_fraction > 0:
        cap = cfg.bankroll_usd * cfg.max_order_bankroll_fraction / price
        out = min(out, cap)
    if cfg.bankroll_usd and cfg.max_total_bankroll_fraction > 0:
        remaining = cfg.bankroll_usd * cfg.max_total_bankroll_fraction - exposure_usd
        if remaining <= 0:
            return None
        out = min(out, remaining / price)
    if out < 0.01:
        return None
    return round(out, 2)


@dataclass
class CompleteSetEngine:
    """Gabagool-style complete-set maker decisions for one market."""

    cfg: CompleteSetConfig = field(default_factory=CompleteSetConfig)

    def evaluate(
        self,
        *,
        slug: str,
        up_book: TopOfBook,
        down_book: TopOfBook,
        inv: MarketInventory,
        now_sec: int,
        exposure_usd: float = 0.0,
    ) -> list[StrategyAction]:
        tte = seconds_to_end_from_slug(slug, now_sec)
        if tte is None:
            return []
        max_tte = max_seconds_for_slug(slug)
        if tte < self.cfg.min_seconds_to_end or tte > min(self.cfg.max_seconds_to_end, max_tte):
            return [StrategyAction(ActionKind.CANCEL, "Up", 0.0, 0.0, "OUTSIDE_TIME_WINDOW")]

        if not up_book.is_valid or not down_book.is_valid:
            return [StrategyAction(ActionKind.CANCEL, "Up", 0.0, 0.0, "BOOK_INVALID")]

        actions: list[StrategyAction] = []
        skew_up, skew_down = calculate_skew_ticks(inv, self.cfg)

        top_up = self._maybe_top_up(
            slug=slug,
            up_book=up_book,
            down_book=down_book,
            inv=inv,
            tte=tte,
            now_sec=now_sec,
            exposure_usd=exposure_usd,
            end_of_window=True,
        )
        if top_up:
            actions.append(top_up)
            return actions

        fast = self._maybe_fast_top_up(
            slug=slug,
            up_book=up_book,
            down_book=down_book,
            inv=inv,
            tte=tte,
            now_sec=now_sec,
            exposure_usd=exposure_usd,
        )
        if fast:
            actions.append(fast)
            return actions

        up_px = calculate_entry_price(up_book, self.cfg, skew_up)
        down_px = calculate_entry_price(down_book, self.cfg, skew_down)
        if up_px is None or down_px is None:
            return [StrategyAction(ActionKind.CANCEL, "Up", 0.0, 0.0, "NO_QUOTE_PRICE")]

        if not has_minimum_edge(up_px, down_px, self.cfg):
            return [StrategyAction(ActionKind.CANCEL, "Up", 0.0, 0.0, "INSUFFICIENT_EDGE")]

        up_size = _cap_shares(target_shares(self.cfg, slug, tte), up_px, self.cfg, exposure_usd)
        down_size = _cap_shares(target_shares(self.cfg, slug, tte), down_px, self.cfg, exposure_usd)

        abs_imb = abs(inv.imbalance)
        quote_both = abs_imb < self.cfg.quote_lagging_only_threshold
        lag: Outcome | None = None
        if not quote_both:
            lag = "Down" if inv.imbalance > 0 else "Up"

        if quote_both or lag == "Up":
            if up_size:
                actions.append(
                    StrategyAction(ActionKind.QUOTE, "Up", up_px, up_size, "MAKER_QUOTE")
                )
        if quote_both or lag == "Down":
            if down_size:
                actions.append(
                    StrategyAction(ActionKind.QUOTE, "Down", down_px, down_size, "MAKER_QUOTE")
                )
        return actions

    def _maybe_top_up(
        self,
        *,
        slug: str,
        up_book: TopOfBook,
        down_book: TopOfBook,
        inv: MarketInventory,
        tte: int,
        now_sec: int,
        exposure_usd: float,
        end_of_window: bool,
    ) -> StrategyAction | None:
        if not self.cfg.top_up_enabled:
            return None
        if end_of_window and tte > self.cfg.top_up_seconds_to_end:
            return None
        abs_imb = abs(inv.imbalance)
        if abs_imb < self.cfg.top_up_min_shares:
            return None
        lag: Outcome = "Down" if inv.imbalance > 0 else "Up"
        book = up_book if lag == "Up" else down_book
        lead_price = inv.last_up_fill_price if lag == "Down" else inv.last_down_fill_price
        if lead_price is not None and book.best_ask is not None:
            hedged = 1.0 - (lead_price + book.best_ask)
            if hedged < self.cfg.top_up_min_hedged_edge:
                return None
        return self._build_top_up(slug, lag, book, abs_imb, tte, exposure_usd, ActionKind.TOP_UP)

    def _maybe_fast_top_up(
        self,
        *,
        slug: str,
        up_book: TopOfBook,
        down_book: TopOfBook,
        inv: MarketInventory,
        tte: int,
        now_sec: int,
        exposure_usd: float,
    ) -> StrategyAction | None:
        if not self.cfg.fast_top_up_enabled:
            return None
        abs_imb = abs(inv.imbalance)
        if abs_imb < self.cfg.fast_top_up_min_shares:
            return None
        if inv.last_top_up_ts is not None:
            if now_sec - inv.last_top_up_ts < self.cfg.fast_top_up_cooldown_sec:
                return None
        lag: Outcome = "Down" if inv.imbalance > 0 else "Up"
        lead_ts = inv.last_up_fill_ts if lag == "Down" else inv.last_down_fill_ts
        lag_ts = inv.last_down_fill_ts if lag == "Down" else inv.last_up_fill_ts
        if lead_ts is None:
            return None
        if lag_ts is not None and lag_ts >= lead_ts:
            return None
        since = now_sec - lead_ts
        if since < self.cfg.fast_top_up_min_sec_after_fill:
            return None
        if since > self.cfg.fast_top_up_max_sec_after_fill:
            return None
        lag_book = down_book if lag == "Down" else up_book
        lead_price = inv.last_up_fill_price if lag == "Down" else inv.last_down_fill_price
        if lead_price is not None and lag_book.best_ask is not None:
            hedged = 1.0 - (lead_price + lag_book.best_ask)
            if hedged < self.cfg.fast_top_up_min_edge:
                return None
        return self._build_top_up(slug, lag, lag_book, abs_imb, tte, exposure_usd, ActionKind.FAST_TOP_UP)

    def _build_top_up(
        self,
        slug: str,
        outcome: Outcome,
        book: TopOfBook,
        imbalance: float,
        tte: int,
        exposure_usd: float,
        kind: ActionKind,
    ) -> StrategyAction | None:
        if not book.is_valid or book.best_ask is None:
            return None
        spread = book.spread
        if spread is not None and spread > self.cfg.taker_max_spread + 1e-9:
            return None
        size = min(imbalance, target_shares(self.cfg, slug, tte))
        if book.best_ask_size is not None:
            size = min(size, book.best_ask_size)
        capped = _cap_shares(size, book.best_ask, self.cfg, exposure_usd)
        if not capped:
            return None
        return StrategyAction(kind, outcome, book.best_ask, capped, kind.value)
