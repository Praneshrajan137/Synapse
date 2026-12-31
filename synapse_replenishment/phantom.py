"""Explainable Phantom-Stock Anomaly Ranker for grocery replenishment.

Grounded in Rekik, Oliva, Glock, and Syntetos (2025, ``arXiv:2506.05357``),
*"Inventory record inaccuracy in grocery retailing: Impact of promotions and product
perishability, and targeted effect of audits"* (Journal of Business Logistics), which finds
that targeted audits across ~24,000 SKUs in 11 stores yielded an ~11% sales lift concentrated
on negative inventory record inaccuracy (book stock > physical stock -> phantom stockouts).

Uses only stdlib + numpy/pandas; requires ``date``, ``sku``, ``store``, ``sales``, ``on_hand``
(optional: ``price``, ``cost``, ``stockout_flag``). No expiry timestamps or ``available_at``.
"""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

REQUIRED_COLUMNS: Final[tuple[str, ...]] = ("date", "sku", "store", "sales", "on_hand")
_EPS_PHI: Final[float] = 1e-9
_EPS_STOCK: Final[float] = 1e-9
_MIN_STREAK_FLAT_ZERO: Final[int] = 3


@dataclasses.dataclass(frozen=True)
class PhantomCandidate:
    """Single ranked phantom-stock / inventory-record-inaccuracy candidate."""

    sku: str
    store: str
    zero_streak_days: int
    expected_rate_per_day: float
    survival_prob: float
    anomaly_score: float
    dollars_at_risk_per_day: float
    on_hand: float
    reason: str


def _zero_streak_log_survival(
    streak_days: int, rate_per_day: float, overdispersion: float
) -> float:
    """Exact ``log P(all T days have 0 sales | rate, phi)`` with smooth Poisson limit."""
    if streak_days <= 0 or rate_per_day <= 0.0 or not math.isfinite(rate_per_day):
        return 0.0
    phi = max(0.0, float(overdispersion))
    if phi <= _EPS_PHI:
        return -float(streak_days) * float(rate_per_day)
    x = phi * float(rate_per_day)
    if x < 1e-7:
        return -float(streak_days) * float(rate_per_day) * (1.0 - 0.5 * x)
    return -float(streak_days) * math.log1p(x) / phi


def _normalize_records(records: pd.DataFrame | Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    if isinstance(records, pd.DataFrame):
        df = records.copy()
    else:
        rows = list(records)
        if not rows:
            return pd.DataFrame(columns=list(REQUIRED_COLUMNS))
        df = pd.DataFrame(rows)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required phantom-audit columns: {missing}")
    if df.empty:
        return df

    df["sku"] = df["sku"].astype(str)
    df["store"] = df["store"].astype(str)
    df["date"] = pd.to_datetime(df["date"], errors="raise")
    df["sales"] = np.maximum(
        pd.to_numeric(df["sales"], errors="coerce").fillna(0.0).to_numpy(dtype=np.float64), 0.0
    )
    df["on_hand"] = pd.to_numeric(df["on_hand"], errors="coerce").fillna(0.0).astype(np.float64)
    if "stockout_flag" in df.columns:
        raw_flag = df["stockout_flag"]
        df["stockout_flag"] = (
            raw_flag.fillna(False).astype(bool)
            if pd.api.types.is_bool_dtype(raw_flag)
            else pd.to_numeric(raw_flag, errors="coerce").fillna(0.0) > 0.0
        )
    else:
        df["stockout_flag"] = False
    for col in ("price", "cost"):
        df[col] = (
            pd.to_numeric(df[col], errors="coerce").astype(np.float64)
            if col in df.columns
            else np.nan
        )

    df = df.sort_values(["store", "sku", "date"], kind="stable")
    return (
        df.groupby(["store", "sku", "date"], sort=True, as_index=False)
        .agg(
            sales=("sales", "sum"),
            on_hand=("on_hand", "last"),
            stockout_flag=("stockout_flag", "max"),
            price=("price", "last"),
            cost=("cost", "last"),
        )
        .sort_values(["store", "sku", "date"], kind="stable")
    )


def _unit_margin(group: pd.DataFrame, default_unit_margin: float) -> float:
    prices, costs = group["price"].dropna(), group["cost"].dropna()
    if not prices.empty and not costs.empty:
        p, c = float(prices.iloc[-1]), float(costs.iloc[-1])
        if math.isfinite(p) and math.isfinite(c):
            return max(p - c, 0.0)
    return max(float(default_unit_margin), 0.0)


def _trailing_zero_streak(sales: np.ndarray[Any, Any], flagged: np.ndarray[Any, Any]) -> int:
    streak = 0
    for idx in range(len(sales) - 1, -1, -1):
        if float(sales[idx]) > 0.0 or bool(flagged[idx]):
            break
        streak += 1
    return streak


def _estimate_baseline_rate(
    sales: np.ndarray[Any, Any], flagged: np.ndarray[Any, Any], streak: int
) -> float:
    pre_end = len(sales) - streak
    if pre_end <= 0:
        return 0.0
    pre_sales = sales[:pre_end]
    pre_unflagged = pre_sales[~flagged[:pre_end]]
    return max(float(pre_unflagged.mean() if pre_unflagged.size > 0 else pre_sales.mean()), 0.0)


def _peer_velocity_ratios(stats: list[dict[str, Any]]) -> dict[tuple[str, str], tuple[float, bool]]:
    by_sku: dict[str, list[dict[str, Any]]] = {}
    for row in stats:
        by_sku.setdefault(str(row["sku"]), []).append(row)
    result: dict[tuple[str, str], tuple[float, bool]] = {}
    for rows in by_sku.values():
        for row in rows:
            key = (str(row["store"]), str(row["sku"]))
            peers = [
                float(o["rel_recent"]) for o in rows if o is not row and float(o["base_rate"]) > 0.0
            ]
            if len(rows) < 2 or not peers or float(row["base_rate"]) <= 0.0:
                result[key] = (0.0, False)
            else:
                drop = max(
                    0.0,
                    float(np.median(np.asarray(peers, dtype=np.float64)))
                    - float(row["rel_recent"]),
                )
                result[key] = (min(drop, 1.0), True)
    return result


def _build_reason(
    *,
    zero_streak: int,
    expected_rate: float,
    survival_prob: float,
    peer_drop: float,
    has_peers: bool,
    negative_oh: bool,
    flat_sales_oh: bool,
    flat_zero_oh: bool,
    flag_contradiction: bool,
    latest_oh: float,
) -> str:
    parts: list[str] = []
    if zero_streak > 0 and expected_rate > 0.0 and latest_oh > 0.0:
        parts.append(
            f"{zero_streak}d zero sales vs {expected_rate:.2f}/d expected (p={survival_prob:.2g})"
        )
    if has_peers and peer_drop >= 0.25:
        parts.append(f"velocity dropped {peer_drop:.0%} vs peer stores")
    elif not has_peers and zero_streak > 0 and expected_rate > 0.0 and latest_oh > 0.0:
        parts.append("single-store mode (no peer comparison)")
    if negative_oh:
        parts.append(f"negative book on_hand ({latest_oh:.1f})")
    if flat_sales_oh:
        parts.append("unchanged on_hand across sales days")
    elif flat_zero_oh:
        parts.append(f"book on_hand frozen at {latest_oh:.1f} during zero streak")
    if flag_contradiction:
        parts.append("positive book stock contradicts stockout_flag=1")
    return "; ".join(parts) if parts else "no anomaly"


def rank_phantom_anomalies(
    records: pd.DataFrame | Sequence[Mapping[str, Any]],
    *,
    top_k: int = 10,
    overdispersion: float = 0.0,
    default_unit_margin: float = 1.0,
) -> list[dict[str, Any]]:
    """Rank top-K phantom-stock and inventory-record-inaccuracy candidates.

    Unit margin is ``max(price - cost, 0.0)`` when both ``price`` and ``cost`` are finite,
    else ``default_unit_margin`` (no assumed markup ratio when ``cost`` is absent).
    """
    if isinstance(top_k, bool) or int(top_k) < 0:
        raise ValueError(f"top_k must be an integer >= 0, got {top_k!r}")
    if not math.isfinite(overdispersion) or float(overdispersion) < 0.0:
        raise ValueError(f"overdispersion must be finite and >= 0, got {overdispersion!r}")
    if not math.isfinite(default_unit_margin) or float(default_unit_margin) < 0.0:
        raise ValueError(
            f"default_unit_margin must be finite and >= 0, got {default_unit_margin!r}"
        )
    if int(top_k) == 0:
        return []
    df = _normalize_records(records)
    if df.empty:
        return []

    phi = float(overdispersion)
    series_stats: list[dict[str, Any]] = []
    for (store_key, sku_key), grp in df.groupby(["store", "sku"], sort=True):
        sales = grp["sales"].to_numpy(dtype=np.float64)
        on_hand = grp["on_hand"].to_numpy(dtype=np.float64)
        flagged = grp["stockout_flag"].to_numpy(dtype=bool)
        streak = _trailing_zero_streak(sales, flagged)
        base_rate = _estimate_baseline_rate(sales, flagged, streak)
        recent_win = min(len(sales), max(3, streak) if streak > 0 else min(7, len(sales)))
        rel_recent = (
            float(sales[-recent_win:].mean()) / base_rate
            if (recent_win > 0 and base_rate > 0.0)
            else 0.0
        )
        series_stats.append(
            {
                "store": str(store_key),
                "sku": str(sku_key),
                "sales": sales,
                "on_hand": on_hand,
                "flagged": flagged,
                "latest_oh": float(on_hand[-1]),
                "streak": streak,
                "base_rate": base_rate,
                "rel_recent": rel_recent,
                "margin": _unit_margin(grp, default_unit_margin),
            }
        )

    # Borrow peer-store baseline rate for SKUs that recorded zero across all rows.
    peer_rates: dict[str, list[float]] = {}
    for row in series_stats:
        if float(row["base_rate"]) > 0.0:
            peer_rates.setdefault(str(row["sku"]), []).append(float(row["base_rate"]))
    for row in series_stats:
        if float(row["base_rate"]) <= 0.0 and str(row["sku"]) in peer_rates:
            row["expected_rate"] = float(np.median(peer_rates[str(row["sku"])]))
            row["rel_recent"] = 0.0
            row["base_rate"] = row["expected_rate"]
        else:
            row["expected_rate"] = float(row["base_rate"])

    peer_drops = _peer_velocity_ratios(series_stats)
    ranked: list[tuple[tuple[Any, ...], PhantomCandidate]] = []
    for row in series_stats:
        store, sku = str(row["store"]), str(row["sku"])
        sales, on_hand, flagged = row["sales"], row["on_hand"], row["flagged"]
        latest_oh, streak, expected_rate = (
            float(row["latest_oh"]),
            int(row["streak"]),
            float(row["expected_rate"]),
        )
        peer_drop, has_peers = peer_drops[(store, sku)]
        negative_oh, positive_oh = latest_oh < -_EPS_STOCK, latest_oh > _EPS_STOCK
        sale_days = sales > 0.0
        flat_sales_oh = (
            positive_oh
            and int(sale_days.sum()) >= 2
            and float(np.ptp(on_hand[sale_days])) <= _EPS_STOCK
        )
        flat_zero_oh = (
            positive_oh
            and streak >= _MIN_STREAK_FLAT_ZERO
            and expected_rate > 0.0
            and float(np.ptp(on_hand[-streak:])) <= _EPS_STOCK
        )
        flag_contradiction = positive_oh and bool(flagged[-1])
        log_surv = _zero_streak_log_survival(streak, expected_rate, phi)
        survival_prob = math.exp(log_surv) if log_surv > -745.0 else 0.0
        surprisal = max(0.0, -log_surv)

        streak_score = (
            65.0 * (surprisal / (surprisal + 4.0))
            if (positive_oh and streak > 0 and expected_rate > 0.0)
            else 0.0
        )
        peer_score = (
            20.0 * peer_drop if (has_peers and (positive_oh or negative_oh) and streak > 0) else 0.0
        )
        stock_score = (
            (15.0 if negative_oh else 0.0)
            + (10.0 if flat_sales_oh else 0.0)
            + (5.0 if flat_zero_oh else 0.0)
            + (5.0 if flag_contradiction else 0.0)
        )
        anomaly_score = min(100.0, streak_score + peer_score + stock_score)
        if anomaly_score <= 0.0:
            continue
        dollars_at_risk = (
            expected_rate * float(row["margin"])
            if ((positive_oh and streak > 0) or negative_oh or flag_contradiction)
            else 0.0
        )
        cand = PhantomCandidate(
            sku=sku,
            store=store,
            zero_streak_days=streak,
            expected_rate_per_day=expected_rate,
            survival_prob=survival_prob,
            anomaly_score=anomaly_score,
            dollars_at_risk_per_day=dollars_at_risk,
            on_hand=latest_oh,
            reason=_build_reason(
                zero_streak=streak,
                expected_rate=expected_rate,
                survival_prob=survival_prob,
                peer_drop=peer_drop,
                has_peers=has_peers,
                negative_oh=negative_oh,
                flat_sales_oh=flat_sales_oh,
                flat_zero_oh=flat_zero_oh,
                flag_contradiction=flag_contradiction,
                latest_oh=latest_oh,
            ),
        )
        ranked.append(
            ((-round(anomaly_score, 6), -surprisal, -dollars_at_risk, -streak, store, sku), cand)
        )

    ranked.sort(key=lambda item: item[0])
    return [dataclasses.asdict(cand) for _, cand in ranked[: int(top_k)]]
