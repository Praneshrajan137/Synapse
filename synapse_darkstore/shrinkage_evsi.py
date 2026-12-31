"""Persistent phantom-stock EVSI ranker with aisle-batched walk cost amortization."""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Final

import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from collections.abc import Sequence

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
_EPS_PHI: Final[float] = 1e-9
_DEFAULT_PRIOR: Final[float] = 0.08


@dataclasses.dataclass(frozen=True)
class AuditCandidate:
    """Ranked ``(store, sku)`` physical-count audit candidate."""

    store: int
    sku: int
    aisle: str
    zero_streak_days: int
    expected_rate: float
    p_phantom: float
    survival_prob: float
    evsi_margin: float
    walk_cost: float
    net_evsi: float
    reason: str


def zero_streak_log_survival(
    streak_days: int, rate_per_day: float, overdispersion: float = 0.0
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


def compute_phantom_posterior(
    streak_days: int,
    expected_rate: float,
    *,
    prior: float = _DEFAULT_PRIOR,
    overdispersion: float = 0.15,
    flag_contradiction: bool = False,
) -> tuple[float, float]:
    """Return ``(p_phantom, survival_prob)`` via Bayes update on zero-streak survival."""
    log_s = zero_streak_log_survival(streak_days, expected_rate, overdispersion)
    surv = math.exp(log_s) if log_s > -745.0 else 0.0
    p0 = min(max(float(prior), 1e-6), 1.0 - 1e-6)
    p_ph = p0 / (p0 + (1.0 - p0) * surv) if streak_days > 0 else p0
    if flag_contradiction:
        odds = (p_ph / max(1.0 - p_ph, 1e-9)) * 2.0
        p_ph = odds / (1.0 + odds)
    return p_ph, surv


def trailing_zero_sales_streak(sales_row: I64) -> int:
    """Count consecutive trailing zero-sale days ending at the latest observed tick."""
    streak = 0
    for idx in range(int(sales_row.shape[0]) - 1, -1, -1):
        if int(sales_row[idx]) > 0:
            break
        streak += 1
    return streak


def compute_audit_walk_cost(
    audits: Sequence[tuple[int, int]],
    aisles: Sequence[str],
    walk_cost_per_sku: float,
    aisle_batch_discount: float = 0.5,
) -> float:
    """Aisle-batched walk cost: first SKU in ``(store, aisle)`` pays full cost."""
    seen: set[tuple[int, str]] = set()
    base = max(0.0, float(walk_cost_per_sku))
    disc = min(max(aisle_batch_discount, 0.0), 1.0)
    total = 0.0
    for store, sku in audits:
        key = (int(store), aisles[int(sku)])
        total += base * disc if key in seen else base
        seen.add(key)
    return total


def rank_evsi_audits(
    *,
    book_on_hand: I64,
    sales_history: I64,
    stockout_flags: BoolArr,
    aisles: tuple[str, ...],
    unit_price: F64,
    unit_cost: F64,
    intentional_zero_mask: BoolArr,
    expired_to_zero_mask: BoolArr,
    expected_rates: F64,
    audit_budget_skus: int,
    walk_cost_per_sku: float,
    horizon_cycles: int = 5,
    prior: float = _DEFAULT_PRIOR,
    overdispersion: float = 0.15,
    min_streak_days: int = 2,
    aisle_batch_discount: float = 0.5,
) -> list[AuditCandidate]:
    """Greedily pick up to ``audit_budget_skus`` audits maximizing EVSI minus walk cost."""
    if audit_budget_skus <= 0 or sales_history.shape[2] == 0:
        return []
    n_s, n_k = int(book_on_hand.shape[0]), int(book_on_hand.shape[1])
    h_c, base = float(max(1, horizon_cycles)), max(0.0, float(walk_cost_per_sku))
    disc = min(max(float(aisle_batch_discount), 0.0), 1.0)
    pool: list[tuple[int, int, str, int, float, float, float, float, str]] = []
    for s in range(n_s):
        for k in range(n_k):
            if (bool(intentional_zero_mask[s, k]) or bool(expired_to_zero_mask[s, k])
                    or int(book_on_hand[s, k]) <= 0):
                continue
            streak, rate = trailing_zero_sales_streak(sales_history[s, k]), max(
                0.0, float(expected_rates[s, k]))
            if streak < min_streak_days or rate <= 0.0:
                continue
            fc = bool(stockout_flags[s, k, -1]) if stockout_flags.shape[2] > 0 else False
            p_ph, surv = compute_phantom_posterior(
                streak, rate, prior=prior, overdispersion=overdispersion, flag_contradiction=fc)
            evsi = p_ph * rate * h_c * max(0.0, float(unit_price[k]) - float(unit_cost[k]))
            rs = f"LI_CHEN_AUDIT({streak}d,r={rate:.2f},p={p_ph:.2f}{',fc' if fc else ''})"
            pool.append((s, k, aisles[k], streak, rate, p_ph, surv, evsi, rs))
    out: list[AuditCandidate] = []
    visited: set[tuple[int, str]] = set()
    while len(out) < int(audit_budget_skus) and pool:
        best_i, best_net, best_w = -1, 0.0, 0.0
        for idx, (s, _k, aisle, _st, _rt, _pp, _sv, evsi, _rs) in enumerate(pool):
            walk = base * disc if (s, aisle) in visited else base
            if evsi - walk > best_net:
                best_i, best_net, best_w = idx, evsi - walk, walk
        if best_i < 0:
            break
        s, k, aisle, streak, rate, p_ph, surv, evsi, rs = pool.pop(best_i)
        visited.add((s, aisle))
        out.append(
            AuditCandidate(s, k, aisle, streak, rate, p_ph, surv, evsi, best_w, best_net, rs)
        )
    return out


def apply_audit_corrections(
    book_on_hand: I64, physical_on_hand: I64, audits: Sequence[tuple[int, int]]
) -> tuple[I64, int, int]:
    """Write physical counts straight into ``book_on_hand`` copy; return counts."""
    upd = np.array(book_on_hand, dtype=np.int64, copy=True)
    n_found, units = 0, 0
    seen: set[tuple[int, int]] = set()
    for s, k in audits:
        key = (int(s), int(k))
        if key in seen:
            continue
        seen.add(key)
        old_b, phys = int(upd[key]), int(physical_on_hand[key])
        if old_b > phys:
            n_found += 1
            units += old_b - phys
        upd[key] = phys
    return upd, n_found, units
