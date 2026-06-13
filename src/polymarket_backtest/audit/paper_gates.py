from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np
import pandas as pd

GateStatus = Literal["pass", "warn", "fail"]


@dataclass(frozen=True)
class PaperGateConfig:
    min_windows: int = 10
    min_paired_rate_pct: float = 60.0
    min_median_net_edge_per_share: float = 0.0
    max_negative_net_window_pct: float = 35.0
    min_median_first_leg_gap_sec: float = 30.0
    max_median_first_leg_gap_sec: float = 120.0
    max_median_abs_final_imbalance: float = 25.0
    min_total_fills: int = 20


@dataclass(frozen=True)
class GateResult:
    gate: str
    status: GateStatus
    value: float
    threshold: str
    message: str


def build_summary(metrics: pd.DataFrame) -> dict:
    if metrics.empty:
        return {
            "windows": 0,
            "total_fills": 0,
            "paired_rate_pct": 0.0,
            "median_net_edge_per_share": None,
            "negative_net_window_pct": 0.0,
            "median_first_leg_gap_sec": None,
            "median_abs_final_imbalance": None,
            "net_edge_usd_total": 0.0,
        }

    frame = metrics.copy()
    paired = (
        frame["paired"].astype("boolean").fillna(False).astype(bool)
        if "paired" in frame
        else pd.Series(False, index=frame.index)
    )
    net = pd.to_numeric(frame.get("net_pair_edge_per_share"), errors="coerce")
    gaps = pd.to_numeric(frame.get("first_leg_gap_sec"), errors="coerce")
    final_up = pd.to_numeric(frame.get("final_up"), errors="coerce").fillna(0.0)
    final_down = pd.to_numeric(frame.get("final_down"), errors="coerce").fillna(0.0)
    net_usd = pd.to_numeric(frame.get("net_pair_edge_usd"), errors="coerce").fillna(0.0)
    fills = pd.to_numeric(frame.get("fills"), errors="coerce").fillna(0.0)

    paired_net = net[paired & net.notna()]
    paired_gaps = gaps[paired & gaps.notna()]
    return {
        "windows": int(len(frame)),
        "total_fills": int(fills.sum()),
        "paired_rate_pct": float(100.0 * paired.sum() / len(frame)) if len(frame) else 0.0,
        "median_net_edge_per_share": _maybe_float(paired_net.median()),
        "negative_net_window_pct": float(100.0 * (paired_net < 0).sum() / len(paired_net)) if len(paired_net) else 0.0,
        "median_first_leg_gap_sec": _maybe_float(paired_gaps.median()),
        "median_abs_final_imbalance": _maybe_float((final_up - final_down).abs().median()),
        "net_edge_usd_total": float(net_usd.sum()),
    }


def evaluate_paper_gates(metrics: pd.DataFrame, cfg: PaperGateConfig | None = None) -> dict:
    cfg = cfg or PaperGateConfig()
    summary = build_summary(metrics)
    gates = [
        _min_gate("min_windows", summary["windows"], cfg.min_windows, "replayed windows"),
        _min_gate("min_total_fills", summary["total_fills"], cfg.min_total_fills, "simulated fills"),
        _min_gate("paired_rate_pct", summary["paired_rate_pct"], cfg.min_paired_rate_pct, "paired window rate"),
        _min_gate(
            "median_net_edge_per_share",
            summary["median_net_edge_per_share"],
            cfg.min_median_net_edge_per_share,
            "fee-aware median net edge/share",
        ),
        _max_gate(
            "negative_net_window_pct",
            summary["negative_net_window_pct"],
            cfg.max_negative_net_window_pct,
            "paired windows with negative net edge",
        ),
        _between_gate(
            "median_first_leg_gap_sec",
            summary["median_first_leg_gap_sec"],
            cfg.min_median_first_leg_gap_sec,
            cfg.max_median_first_leg_gap_sec,
            "median gap between first Up/Down fills",
        ),
        _max_gate(
            "median_abs_final_imbalance",
            summary["median_abs_final_imbalance"],
            cfg.max_median_abs_final_imbalance,
            "median final unpaired shares",
        ),
    ]
    failed = [g for g in gates if g.status == "fail"]
    warned = [g for g in gates if g.status == "warn"]
    overall: GateStatus = "fail" if failed else ("warn" if warned else "pass")
    return {
        "overall": overall,
        "summary": summary,
        "gates": [asdict(g) for g in gates],
    }


def markdown_report(report: dict, *, title: str = "Paper Gate Report") -> str:
    summary = report.get("summary", {})
    lines = [
        f"# {title}",
        "",
        f"- Overall: **{str(report.get('overall', 'fail')).upper()}**",
        f"- Windows: **{summary.get('windows', 0)}**",
        f"- Total fills: **{summary.get('total_fills', 0)}**",
        f"- Paired rate: **{_fmt(summary.get('paired_rate_pct'))}%**",
        f"- Median net edge/share: **{_fmt(summary.get('median_net_edge_per_share'), 4)}**",
        f"- Net edge USD total: **${_fmt(summary.get('net_edge_usd_total'), 2)}**",
        "",
        "| gate | status | value | threshold | message |",
        "|------|--------|-------|-----------|---------|",
    ]
    for gate in report.get("gates", []):
        lines.append(
            "| {gate} | {status} | {value} | {threshold} | {message} |".format(
                gate=gate.get("gate", ""),
                status=str(gate.get("status", "")).upper(),
                value=_fmt(gate.get("value")),
                threshold=gate.get("threshold", ""),
                message=gate.get("message", ""),
            )
        )
    return "\n".join(lines) + "\n"


def _min_gate(name: str, value: float | int | None, threshold: float | int, message: str) -> GateResult:
    v = _finite_or_none(value)
    if v is None:
        return GateResult(name, "fail", float("nan"), f">= {threshold}", f"{message}: missing")
    status: GateStatus = "pass" if v >= threshold else "fail"
    return GateResult(name, status, float(v), f">= {threshold}", message)


def _max_gate(name: str, value: float | int | None, threshold: float | int, message: str) -> GateResult:
    v = _finite_or_none(value)
    if v is None:
        return GateResult(name, "warn", float("nan"), f"<= {threshold}", f"{message}: missing")
    status: GateStatus = "pass" if v <= threshold else "fail"
    return GateResult(name, status, float(v), f"<= {threshold}", message)


def _between_gate(
    name: str,
    value: float | int | None,
    lower: float | int,
    upper: float | int,
    message: str,
) -> GateResult:
    v = _finite_or_none(value)
    if v is None:
        return GateResult(name, "warn", float("nan"), f"{lower}..{upper}", f"{message}: missing")
    status: GateStatus = "pass" if lower <= v <= upper else "fail"
    return GateResult(name, status, float(v), f"{lower}..{upper}", message)


def _finite_or_none(value) -> float | None:
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if np.isfinite(out) else None


def _maybe_float(value) -> float | None:
    return _finite_or_none(value)


def _fmt(value, digits: int = 2) -> str:
    v = _finite_or_none(value)
    if v is None:
        return "n/a"
    return f"{v:.{digits}f}"
