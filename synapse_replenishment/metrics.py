"""Evaluation metrics, paired store bootstrap, and Session 2 Go/No-Go gate.

Reuses ``synapse_kernel.release.objective.{PRIMARY, Weights}`` directly so the
raw per-store-day cost matches PREREG-1 bit-for-bit (summed in item order via
``math.fsum``):

``J_raw = sum_i p_i [ (m + g) L_i + (1 - m) W_i + r (1 - m) / (365 * 48) H2_i ] / D``

**Terminal-stock accounting:**
By mass conservation over the run (``received - sold - wasted = end_on_hand - initial``),
charging purchase cost ``(1 - m) * received`` and COGS ``(1 - m) * sold`` while
salvaging ``end_on_hand`` at unit cost ``(1 - m)`` collapses to ``(1 - m) * wasted``
plus the fixed ``initial`` offset. Therefore ``J_raw`` *already* equals the
**unit-cost salvage** convention (``terminal_adj_cost_salvage_unit == total_cost_per_day``),
avoiding the double-crediting flaw that makes stuffing excess unexpired stock
right before the horizon appear free. Alongside it, ``terminal_adj_cost_zero_salvage``
reports ``J_raw + sum_i p_i * (1 - m) * end_on_hand_i / D`` (every leftover unit
written off with zero salvage value).
"""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.proof.analysis import bootstrap as _bca_bootstrap
from synapse_kernel.proof.analysis import endpoint as _bca_endpoint
from synapse_kernel.proof.analysis import holm as _holm_step_down
from synapse_kernel.release.objective import PRIMARY, Weights

try:
    from uplift.interval import IntervalUnavailableError
except ModuleNotFoundError:

    class IntervalUnavailableError(Exception):  # type: ignore[no-redef]
        """No admissible interval could be estimated. Never substituted with a bound."""

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from synapse_replenishment.env import V2Outcome
    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "PRIMARY",
    "IntervalUnavailableError",
    "StoreMetrics",
    "Weights",
    "evaluate_outcome",
    "holm_adjust",
    "monotone_age_salvage_cost",
    "paired_store_bootstrap",
    "session2_gate",
    "terminal_sensitivity_triple",
]

F64 = npt.NDArray[np.float64]


def _safe_waste_share(wasted: int, sold: int, zero_sold_policy: str) -> float:
    if sold > 0:
        return wasted / sold
    if wasted == 0:
        return 0.0
    if zero_sold_policy == "nan":
        return float("nan")
    if zero_sold_policy == "inf":
        return float("inf")
    if zero_sold_policy == "zero":
        return 0.0
    raise ValueError(
        f"unknown zero_sold_policy {zero_sold_policy!r}; expected one of ('nan', 'inf', 'zero')"
    )


def _cvar_upper(values: F64, alpha: float = 0.95) -> float:
    arr = np.asarray(values, dtype=np.float64)
    finite = arr[np.isfinite(arr)]
    if finite.size == 0:
        return 0.0
    cutoff = float(np.quantile(finite, alpha))
    tail = finite[finite >= cutoff]
    return float(tail.mean()) if tail.size > 0 else cutoff


@dataclasses.dataclass(frozen=True)
class StoreMetrics:
    """Aggregate and per-store evaluation metrics for one arm on one tape."""

    arm: str
    censoring_mode: str
    case_pack: int
    total_cost_per_day: float
    terminal_adj_cost_salvage_unit: float
    terminal_adj_cost_zero_salvage: float
    waste_units: int
    waste_share: float
    waste_cost_per_day: float
    lost_units: int
    lost_cost_per_day: float
    holding_cost_per_day: float
    fill_rate: float
    osa_rate: float
    turnover: float
    fresh_case_cover_mean: float
    fcc_gt_1_share: float
    fallback_count: int
    clipped_count: int
    constraint_violations: int
    per_store_cost: dict[int, float]
    per_store_fill: dict[int, float]
    per_store_waste: dict[int, float]
    end_on_hand: int = 0
    end_on_order: int = 0
    ordered_total: int = 0
    drain_cost: float | None = None
    zs_cost: float = 0.0
    waste_cvar95: float = 0.0
    waste_cost_ratio_cvar95: float = 0.0
    waste_cvar95_note: str = ""
    per_store_waste_cost: dict[int, float] = dataclasses.field(default_factory=dict)
    per_store_waste_cost_ratio: dict[int, float] = dataclasses.field(default_factory=dict)


def _fresh_case_cover_stats(
    tape: ScenarioTape,
    outcome: V2Outcome,
    measured_days: float,
    expected_daily_rate: F64 | None,
) -> tuple[float, float]:
    n_items = tape.demand.shape[1]
    if expected_daily_rate is not None:
        rates = np.asarray(expected_daily_rate, dtype=np.float64)
        if rates.shape != (n_items,):
            raise ValueError(f"expected_daily_rate must have shape ({n_items},), got {rates.shape}")
    else:
        rates = outcome.demanded.astype(np.float64) / measured_days

    fccs: list[float] = []
    for i in range(n_items):
        rate_i = float(rates[i])
        shelf_days = float(tape.shelf_life_hours[i]) / 24.0
        if math.isfinite(rate_i) and rate_i > 0.0 and shelf_days > 0.0:
            fccs.append(float(tape.case_pack[i]) / (rate_i * shelf_days))
    if not fccs:
        return 0.0, 0.0
    mean_fcc = math.fsum(fccs) / len(fccs)
    gt_1 = sum(1 for v in fccs if v > 1.0) / len(fccs)
    return mean_fcc, gt_1


def _count_constraint_violations(tape: ScenarioTape, outcome: V2Outcome) -> int:
    n_items = tape.demand.shape[1]
    cutoff_sets = [set(spec.cutoff_hours) for spec in tape.suppliers]
    violations = 0
    for rec in outcome.decisions:
        if not 0 <= rec.item_index < n_items:
            violations += 1
            continue
        pack = int(tape.case_pack[rec.item_index])
        sup_idx = int(tape.item_supplier[rec.item_index])
        is_deciding = (rec.hour % 24) in cutoff_sets[sup_idx]
        if rec.projected_order < 0 or not is_deciding or (rec.projected_order % pack != 0):
            violations += 1
    return violations


def evaluate_outcome(
    tape: ScenarioTape,
    outcome: V2Outcome,
    *,
    arm: str,
    measured_days: float,
    weights: Weights = PRIMARY,
    expected_daily_rate: F64 | None = None,
    zero_sold_policy: str = "nan",
    drain_cost: float | None = None,
) -> StoreMetrics:
    """Compute exact cost, service, turnover, FCC, and audit metrics.

    Formula notes:
    - ``total_cost_per_day`` matches ``synapse_kernel.release.objective.replicate_costs``
      using ``math.fsum`` in item order.
    - ``terminal_adj_cost_salvage_unit`` equals ``total_cost_per_day`` (see module
      docstring: PREREG-1's waste-based objective implicitly values ``end_on_hand``
      at unit cost ``(1 - m) * p_i``).
    - ``terminal_adj_cost_zero_salvage`` (and ``zs_cost``) adds
      ``sum_i p_i * (1 - m) * end_on_hand_i / measured_days`` (treating leftover
      stock at horizon end as completely worthless).
    - ``waste_share`` returns ``NaN`` (under default ``zero_sold_policy="nan"``) when
      ``sold == 0 and wasted > 0`` rather than silently returning ``0.0``.
    - ``turnover`` is daily turnover ``(sum(sold) / measured_days) / avg_on_hand_units``,
      where ``avg_on_hand_units = sum(holding2) / (48 * measured_days)``.
    - ``osa_rate`` is ``sum(in_stock_selling_hours) / sum(selling_hours)``.
    """
    if not (math.isfinite(measured_days) and measured_days > 0.0):
        raise ValueError(f"measured_days must be finite and > 0, got {measured_days!r}")

    prices = np.asarray(tape.prices, dtype=np.float64)
    lost = outcome.lost.astype(np.float64)
    wasted = outcome.wasted.astype(np.float64)
    held = outcome.holding2.astype(np.float64)
    end_oh = outcome.end_on_hand.astype(np.float64)

    lost_item = prices * (weights.lost_sale * lost) / measured_days
    waste_item = prices * (weights.waste * wasted) / measured_days
    hold_item = prices * (weights.holding_per_h2 * held) / measured_days
    per_item_cost = (
        prices
        * (weights.lost_sale * lost + weights.waste * wasted + weights.holding_per_h2 * held)
        / measured_days
    )
    end_writeoff_item = prices * (weights.waste * end_oh) / measured_days

    total_cost = math.fsum(float(v) for v in per_item_cost)
    lost_cost = math.fsum(float(v) for v in lost_item)
    waste_cost = math.fsum(float(v) for v in waste_item)
    hold_cost = math.fsum(float(v) for v in hold_item)
    zero_salvage_cost = math.fsum([total_cost, *(float(v) for v in end_writeoff_item)])

    sold_tot = int(outcome.sold.sum())
    dem_tot = int(outcome.demanded.sum())
    waste_tot = int(outcome.wasted.sum())
    lost_tot = int(outcome.lost.sum())
    holding2_tot = int(outcome.holding2.sum())
    sell_hrs = int(outcome.selling_hours.sum())
    instock_hrs = int(outcome.in_stock_selling_hours.sum())
    end_oh_tot = int(outcome.end_on_hand.sum())
    end_oo_tot = int(outcome.end_on_order.sum())
    ordered_arr = getattr(outcome, "ordered_total", None)
    ordered_tot = (
        int(np.asarray(ordered_arr, dtype=np.int64).sum())
        if ordered_arr is not None
        else int(outcome.received_all.sum() + end_oo_tot)
    )

    fill = (sold_tot / dem_tot) if dem_tot > 0 else 0.0
    waste_sh = _safe_waste_share(waste_tot, sold_tot, zero_sold_policy)
    osa = (instock_hrs / sell_hrs) if sell_hrs > 0 else 0.0
    avg_on_hand = holding2_tot / (48.0 * measured_days)
    turnover = ((sold_tot / measured_days) / avg_on_hand) if avg_on_hand > 0.0 else 0.0

    fcc_mean, fcc_gt_1 = _fresh_case_cover_stats(tape, outcome, measured_days, expected_daily_rate)
    fallback_count = sum(1 for d in outcome.decisions if d.used_fallback)
    clipped_count = sum(1 for d in outcome.decisions if d.projected_order != d.raw_order)
    violations = _count_constraint_violations(tape, outcome)

    unique_stores = sorted({int(s) for s in tape.store_ids})
    per_store_cost: dict[int, float] = {}
    per_store_fill: dict[int, float] = {}
    per_store_waste: dict[int, float] = {}
    per_store_waste_cost: dict[int, float] = {}
    per_store_waste_cost_ratio: dict[int, float] = {}
    for sid in unique_stores:
        mask = tape.store_ids == sid
        idxs = np.nonzero(mask)[0]
        s_cost = math.fsum(float(per_item_cost[int(i)]) for i in idxs)
        s_waste_cost = math.fsum(float(waste_item[int(i)]) for i in idxs)
        per_store_cost[sid] = s_cost
        per_store_waste_cost[sid] = s_waste_cost
        per_store_waste_cost_ratio[sid] = (s_waste_cost / s_cost) if s_cost > 0.0 else 0.0
        s_sold = int(outcome.sold[mask].sum())
        s_dem = int(outcome.demanded[mask].sum())
        s_waste = int(outcome.wasted[mask].sum())
        per_store_fill[sid] = (s_sold / s_dem) if s_dem > 0 else 0.0
        per_store_waste[sid] = _safe_waste_share(s_waste, s_sold, zero_sold_policy)

    waste_cvar95 = _cvar_upper(
        np.array(list(per_store_waste_cost.values()), dtype=np.float64), alpha=0.95
    )
    waste_cost_ratio_cvar95 = _cvar_upper(
        np.array(list(per_store_waste_cost_ratio.values()), dtype=np.float64), alpha=0.95
    )
    n_stores = len(unique_stores)
    waste_cvar95_note = (
        f"n_stores={n_stores} < 20: q95 equals single max store"
        if n_stores < 20
        else f"n_stores={n_stores}: upper 5% tail mean"
    )

    pack_val = (
        int(tape.case_pack[0])
        if bool(np.all(tape.case_pack == tape.case_pack[0]))
        else int(tape.case_pack.max())
    )
    return StoreMetrics(
        arm=arm,
        censoring_mode=tape.censoring_mode,
        case_pack=pack_val,
        total_cost_per_day=total_cost,
        terminal_adj_cost_salvage_unit=total_cost,
        terminal_adj_cost_zero_salvage=zero_salvage_cost,
        waste_units=waste_tot,
        waste_share=waste_sh,
        waste_cost_per_day=waste_cost,
        lost_units=lost_tot,
        lost_cost_per_day=lost_cost,
        holding_cost_per_day=hold_cost,
        fill_rate=fill,
        osa_rate=osa,
        turnover=turnover,
        fresh_case_cover_mean=fcc_mean,
        fcc_gt_1_share=fcc_gt_1,
        fallback_count=fallback_count,
        clipped_count=clipped_count,
        constraint_violations=violations,
        per_store_cost=per_store_cost,
        per_store_fill=per_store_fill,
        per_store_waste=per_store_waste,
        end_on_hand=end_oh_tot,
        end_on_order=end_oo_tot,
        ordered_total=ordered_tot,
        drain_cost=drain_cost,
        zs_cost=zero_salvage_cost,
        waste_cvar95=waste_cvar95,
        waste_cost_ratio_cvar95=waste_cost_ratio_cvar95,
        waste_cvar95_note=waste_cvar95_note,
        per_store_waste_cost=per_store_waste_cost,
        per_store_waste_cost_ratio=per_store_waste_cost_ratio,
    )


def monotone_age_salvage_cost(
    outcome_or_age_vec: Any,
    *,
    unit_costs: npt.ArrayLike,
    gamma_0: float,
    waste_salvage_ratio: float = 0.0,
    freshest_first: bool | None = None,
) -> float:
    """Write-off cost of terminal stock under monotone linear age-salvage decay.

    Salvage fractions decay monotonically from ``gamma_0`` (freshest) down to
    ``waste_salvage_ratio`` (oldest / expiring). When reading ``V2Outcome.end_age_vectors``
    (whose column ``0`` is oldest ``<= 24h`` and column ``L - 1`` is freshest), orientation
    automatically defaults to ``freshest_first=False``; raw arrays default to
    ``freshest_first=True`` (index ``0`` freshest) unless explicitly overridden. Returns total
    unrecovered terminal write-off ``sum_i unit_costs[i] * sum_a (1 - gamma_a) * qty[i, a]``.
    """
    if not (math.isfinite(gamma_0) and 0.0 <= gamma_0 <= 1.0):
        raise ValueError(f"gamma_0 must lie in [0, 1], got {gamma_0!r}")
    if not (math.isfinite(waste_salvage_ratio) and 0.0 <= waste_salvage_ratio <= gamma_0):
        raise ValueError(
            f"waste_salvage_ratio must lie in [0, gamma_0={gamma_0}], got {waste_salvage_ratio!r}"
        )
    costs = np.asarray(unit_costs, dtype=np.float64)
    if costs.ndim != 1:
        raise ValueError(f"unit_costs must be 1D (n_items,), got {costs.shape}")

    if hasattr(outcome_or_age_vec, "end_age_vectors") and (
        getattr(outcome_or_age_vec, "end_age_vectors", None) is not None
    ):
        age_arr = np.asarray(outcome_or_age_vec.end_age_vectors, dtype=np.float64)
        eff_freshest_first = False if freshest_first is None else bool(freshest_first)
    elif hasattr(outcome_or_age_vec, "end_on_hand"):
        age_arr = np.asarray(outcome_or_age_vec.end_on_hand, dtype=np.float64)[:, None]
        eff_freshest_first = True if freshest_first is None else bool(freshest_first)
    else:
        age_arr = np.asarray(outcome_or_age_vec, dtype=np.float64)
        if age_arr.ndim == 1:
            age_arr = age_arr[:, None]
        eff_freshest_first = True if freshest_first is None else bool(freshest_first)

    if age_arr.ndim != 2 or age_arr.shape[0] != costs.shape[0]:
        raise ValueError(f"age vector shape {age_arr.shape} incompatible with costs {costs.shape}")
    if bool((age_arr < 0.0).any()) or not bool(np.all(np.isfinite(age_arr))):
        raise ValueError("age quantities must be finite and non-negative")

    n_ages = age_arr.shape[1]
    if n_ages == 0:
        return 0.0
    if n_ages == 1:
        gammas = np.array([gamma_0], dtype=np.float64)
    elif eff_freshest_first:
        gammas = np.linspace(gamma_0, waste_salvage_ratio, n_ages, dtype=np.float64)
    else:
        gammas = np.linspace(waste_salvage_ratio, gamma_0, n_ages, dtype=np.float64)
    unrecovered = age_arr * (1.0 - gammas)[None, :]
    item_writeoff = costs * unrecovered.sum(axis=1)
    return math.fsum(float(v) for v in item_writeoff)


def terminal_sensitivity_triple(
    tape: ScenarioTape,
    outcome: V2Outcome,
    *,
    measured_days: float,
    weights: Weights = PRIMARY,
    drain_cost: float | None = None,
    gamma_0_grid: tuple[float, ...] = (0.0, 0.5, 1.0),
    waste_salvage_ratio: float = 0.0,
) -> dict[str, Any]:
    """Report raw unit-salvage, zero-salvage, drain-out, and monotone age-salvage envelope."""
    metrics = evaluate_outcome(
        tape,
        outcome,
        arm="terminal_sensitivity",
        measured_days=measured_days,
        weights=weights,
        drain_cost=drain_cost,
    )
    unit_costs = np.asarray(tape.prices, dtype=np.float64) * weights.waste
    envelope: dict[str, float] = {}
    for g0 in gamma_0_grid:
        writeoff = monotone_age_salvage_cost(
            outcome,
            unit_costs=unit_costs,
            gamma_0=float(g0),
            waste_salvage_ratio=waste_salvage_ratio,
        )
        envelope[f"gamma_{g0:g}"] = metrics.total_cost_per_day + writeoff / measured_days
    return {
        "raw_unit_salvage": metrics.total_cost_per_day,
        "zero_salvage": metrics.terminal_adj_cost_zero_salvage,
        "drain_out": drain_cost,
        "monotone_age_salvage": envelope,
        "end_on_hand": metrics.end_on_hand,
        "end_on_order": metrics.end_on_order,
        "ordered_total": metrics.ordered_total,
    }


def holm_adjust(
    clears: Mapping[str, Callable[[float], bool]],
    *,
    alpha: float = 0.025,
) -> tuple[frozenset[str], list[dict[str, Any]]]:
    """Holm step-down procedure reusing ``synapse_kernel.proof.analysis.holm``."""
    return _holm_step_down(clears, alpha=alpha)


def paired_store_bootstrap(
    cost_a: Mapping[int, float],
    cost_b: Mapping[int, float],
    *,
    seed: int = 20261223,
    resamples: int = 2000,
    method: str = "bca",
    alpha: float = 0.05,
    require_bracketing: bool = False,
) -> tuple[float, float, float]:
    """Paired bootstrap over shared store IDs returning ``(mean(b - a), lo, hi)``.

    Negative values indicate ``cost_b`` is lower than ``cost_a``. Supports ``method="bca"``
    (reusing ``synapse_kernel.proof.analysis.bootstrap`` and ``endpoint``) and
    ``method="percentile"``. When ``require_bracketing=True``, raises
    :class:`uplift.interval.IntervalUnavailableError` if the interval fails to bracket the point
    estimate or is non-finite/inverted.
    """
    shared = sorted(set(cost_a) & set(cost_b))
    if not shared:
        raise ValueError("no shared store IDs between cost_a and cost_b")
    if resamples < 1:
        raise ValueError(f"resamples must be >= 1, got {resamples}")
    if not (math.isfinite(alpha) and 0.0 < alpha < 1.0):
        raise ValueError(f"alpha must lie in (0, 1), got {alpha!r}")
    if method not in ("bca", "percentile"):
        raise ValueError(f"unknown bootstrap method {method!r}; use 'bca' or 'percentile'")

    diffs = np.array([float(cost_b[s]) - float(cost_a[s]) for s in shared], dtype=np.float64)
    mean_diff = math.fsum(float(v) for v in diffs) / len(diffs)
    if len(shared) == 1:
        return mean_diff, mean_diff, mean_diff

    rng = np.random.Generator(np.random.PCG64(seed))
    idx = rng.integers(0, len(diffs), size=(resamples, len(diffs)), dtype=np.int64)
    if method == "bca":
        boot = _bca_bootstrap(diffs, idx)
        lo = float(_bca_endpoint(boot, alpha / 2.0))
        hi = float(_bca_endpoint(boot, 1.0 - alpha / 2.0))
    else:
        boot_means = diffs[idx].mean(axis=1)
        lo_q, hi_q = np.quantile(boot_means, [alpha / 2.0, 1.0 - alpha / 2.0])
        lo, hi = float(lo_q), float(hi_q)

    if require_bracketing and (
        not (math.isfinite(lo) and math.isfinite(hi) and math.isfinite(mean_diff))
        or lo > hi
        or not (lo <= mean_diff <= hi)
    ):
        raise IntervalUnavailableError(
            f"paired store {method} interval [{lo!r}, {hi!r}] does not bracket "
            f"point estimate {mean_diff!r}"
        )
    return float(mean_diff), lo, hi


def _store_waste_ratio_cvar95(metrics: StoreMetrics) -> float:
    if metrics.per_store_waste_cost_ratio:
        return _cvar_upper(
            np.array(list(metrics.per_store_waste_cost_ratio.values()), dtype=np.float64),
            alpha=0.95,
        )
    if metrics.per_store_waste_cost and metrics.per_store_cost:
        ratios = [
            float(metrics.per_store_waste_cost[s]) / float(metrics.per_store_cost[s])
            if float(metrics.per_store_cost[s]) > 0.0
            else 0.0
            for s in sorted(set(metrics.per_store_waste_cost) & set(metrics.per_store_cost))
        ]
        if ratios:
            return _cvar_upper(np.array(ratios, dtype=np.float64), alpha=0.95)
    return float(metrics.waste_cost_ratio_cvar95)


def _arm_comparison(
    base: StoreMetrics,
    cand: StoreMetrics,
    *,
    seed: int,
    resamples: int = 2000,
    method: str = "bca",
    require_bracketing: bool = False,
) -> dict[str, Any]:
    delta, lo95, hi95 = paired_store_bootstrap(
        base.per_store_cost,
        cand.per_store_cost,
        seed=seed,
        resamples=resamples,
        method=method,
        require_bracketing=require_bracketing,
    )
    shared = sorted(set(base.per_store_cost) & set(cand.per_store_cost))
    base_shared_sum = math.fsum(float(base.per_store_cost[s]) for s in shared)
    cand_shared_sum = math.fsum(float(cand.per_store_cost[s]) for s in shared)
    mean_base_store = base_shared_sum / len(shared) if shared else 0.0
    pooled_rel_delta = (
        (cand_shared_sum - base_shared_sum) / base_shared_sum if base_shared_sum > 0.0 else 0.0
    )
    mean_store_rel_delta = (delta / mean_base_store) if mean_base_store > 0.0 else 0.0
    rel_reduction = (
        (base.total_cost_per_day - cand.total_cost_per_day) / base.total_cost_per_day
        if base.total_cost_per_day > 0.0
        else 0.0
    )
    fill_delta = cand.fill_rate - base.fill_rate
    waste_cvar95_delta = cand.waste_cvar95 - base.waste_cvar95
    base_ratio_cvar95 = _store_waste_ratio_cvar95(base)
    cand_ratio_cvar95 = _store_waste_ratio_cvar95(cand)
    waste_cost_ratio_cvar95_delta = cand_ratio_cvar95 - base_ratio_cvar95
    n_stores = len(shared)
    note = cand.waste_cvar95_note or (
        f"n_stores={n_stores} < 20: q95 equals single max store"
        if n_stores < 20
        else f"n_stores={n_stores}: upper 5% tail mean"
    )
    return {
        "cost_per_day": cand.total_cost_per_day,
        "cost_delta_vs_A": delta,
        "ci95_delta_vs_A": [lo95, hi95],
        "bootstrap_method": method,
        "resamples": resamples,
        "relative_reduction_vs_A": rel_reduction,
        "pooled_sum_rel_delta": pooled_rel_delta,
        "mean_store_rel_delta": mean_store_rel_delta,
        "fill_delta_vs_A": fill_delta,
        "waste_cvar95": cand.waste_cvar95,
        "waste_cvar95_delta_vs_A": waste_cvar95_delta,
        "waste_cost_ratio_cvar95": cand_ratio_cvar95,
        "waste_cost_ratio_cvar95_delta_vs_A": waste_cost_ratio_cvar95_delta,
        "waste_cvar95_note": note,
        "waste_share": cand.waste_share,
        "end_on_hand": cand.end_on_hand,
        "end_on_order": cand.end_on_order,
        "drain_cost": cand.drain_cost,
        "zs_cost": cand.zs_cost,
    }


_KNOWN_GATE_ARMS: Final[tuple[str, ...]] = (
    "O-Oracle",
    "BSP-low-EW",
    "CBS",
    "Emp-NV",
    "DualBal",
    "B-Opt",
    "B1",
    "B1-Q",
    "B2",
    "C-Residual",
)
_CAUSAL_GATE_ARMS: Final[tuple[str, ...]] = (
    "BSP-low-EW",
    "CBS",
    "Emp-NV",
    "DualBal",
    "B-Opt",
    "B1",
    "B1-Q",
    "C-Residual",
)


def session2_gate(
    metrics_by_arm: Mapping[str, StoreMetrics],
    *,
    seed: int = 20261223,
    min_cost_reduction_pct: float = 0.05,
    max_fill_drop: float = 0.01,
    delta_fill: float | None = None,
    delta_waste: float = 0.05,
    resamples: int = 2000,
    bootstrap_method: str = "bca",
    use_holm: bool = True,
) -> dict[str, Any]:
    """Evaluate replenishment arms and recommend the next branch with joint non-inferiority.

    Supports legacy arms (``"A"``, ``"B1"``, ``"B1-Q"``, ``"B2"``, ``"O-Oracle"``) and frontier
    arms (``"BSP-low-EW"``, ``"CBS"``, ``"Emp-NV"``, ``"DualBal"``, ``"B-Opt"``, ``"C-Residual"``).
    Applies joint cost superiority, fill-rate non-inferiority (``delta_fill`` / ``max_fill_drop``),
    and waste-CVaR95 non-inferiority (``delta_waste``), plus optional Holm step-down correction.
    """
    if "A" not in metrics_by_arm:
        raise ValueError("metrics_by_arm must include baseline arm 'A'")
    eff_fill_drop = float(max_fill_drop if delta_fill is None else delta_fill)
    base = metrics_by_arm["A"]

    comparisons: dict[str, dict[str, Any]] = {}
    for arm_name in _KNOWN_GATE_ARMS:
        if arm_name in metrics_by_arm:
            comparisons[arm_name] = _arm_comparison(
                base,
                metrics_by_arm[arm_name],
                seed=seed,
                resamples=resamples,
                method=bootstrap_method,
            )

    causal_arms = [name for name in _CAUSAL_GATE_ARMS if name in comparisons]
    if not causal_arms:
        raise ValueError(
            f"metrics_by_arm must include at least one causal arm from {_CAUSAL_GATE_ARMS}"
        )

    def _non_inferior(comp: dict[str, Any]) -> bool:
        fill_ok = float(comp["fill_delta_vs_A"]) >= -eff_fill_drop
        # Scale-invariant check on normalized store waste-cost ratio CVaR95 in [0, 1].
        waste_ok = float(comp["waste_cost_ratio_cvar95_delta_vs_A"]) <= delta_waste
        return fill_ok and waste_ok

    boots: dict[str, Any] = {}
    holm_rejected: list[str] = []
    if use_holm and causal_arms:
        for name in causal_arms:
            cand = metrics_by_arm[name]
            shared = sorted(set(base.per_store_cost) & set(cand.per_store_cost))
            if len(shared) >= 2:
                diffs = np.array(
                    [float(base.per_store_cost[s]) - float(cand.per_store_cost[s]) for s in shared],
                    dtype=np.float64,
                )
                rng = np.random.Generator(np.random.PCG64(seed))
                idx = rng.integers(0, len(diffs), size=(resamples, len(diffs)), dtype=np.int64)
                boots[name] = _bca_bootstrap(diffs, idx)
        if boots:
            clears = {
                name: (
                    lambda gamma, n=name: (
                        float(_bca_endpoint(boots[n], gamma)) > 0.0
                        and _non_inferior(comparisons[n])
                    )
                )
                for name in boots
            }
            rejected_set, _ = holm_adjust(clears, alpha=0.025)
            holm_rejected = sorted(rejected_set)

    def _beats(arm_name: str, comp: dict[str, Any]) -> bool:
        holm_ok = (arm_name in holm_rejected) if (use_holm and arm_name in boots) else True
        return (
            float(comp["relative_reduction_vs_A"]) >= min_cost_reduction_pct
            and float(comp["ci95_delta_vs_A"][1]) < 0.0
            and _non_inferior(comp)
            and holm_ok
        )

    feasible_causal = [name for name in causal_arms if _non_inferior(comparisons[name])]
    pool = feasible_causal if feasible_causal else causal_arms
    best_causal_arm = min(pool, key=lambda name: float(comparisons[name]["cost_per_day"]))
    best_causal = comparisons[best_causal_arm]

    causal_beats = _beats(best_causal_arm, best_causal)
    b2_beats = _beats("B2", comparisons["B2"]) if "B2" in comparisons else False
    oracle_comp = comparisons.get("O-Oracle")
    oracle_headroom = (
        float(oracle_comp["relative_reduction_vs_A"]) if oracle_comp is not None else None
    )
    residual_gap = (
        (float(best_causal["cost_per_day"]) - float(oracle_comp["cost_per_day"]))
        / base.total_cost_per_day
        if oracle_comp is not None and base.total_cost_per_day > 0.0
        else None
    )

    if oracle_headroom is not None and oracle_headroom < min_cost_reduction_pct:
        branch = "stop_rl_constrained"
        rationale = (
            f"Even inadmissible O-Oracle reduces cost by {oracle_headroom:.1%} vs A "
            f"(< {min_cost_reduction_pct:.1%} bar); bottleneck is constraints "
            "(case-pack/shelf-life/lead-time), not demand forecasting or RL."
        )
    elif not causal_beats and b2_beats:
        b2_red = float(comparisons["B2"]["relative_reduction_vs_A"])
        branch = "promo_feed_dependent"
        rationale = (
            f"Causal arm {best_causal_arm} fails the {min_cost_reduction_pct:.1%} CI-backed bar "
            f"vs A ({float(best_causal['relative_reduction_vs_A']):.1%}), whereas hypothetical "
            f"B2 (known future promo/activity) achieves {b2_red:.1%}; build a reliable "
            "pre-cutoff promo feed before learned policy work."
        )
    elif causal_beats and (residual_gap is None or residual_gap < min_cost_reduction_pct):
        branch = "keep_simple_forecast"
        gap_txt = f"{residual_gap:.1%}" if residual_gap is not None else "n/a"
        rationale = (
            f"Causal arm {best_causal_arm} reduces cost by "
            f"{float(best_causal['relative_reduction_vs_A']):.1%} vs A with CI below 0, "
            f"fill delta {float(best_causal['fill_delta_vs_A']):+.1%}, and normalized "
            f"waste-cost-ratio CVaR95 delta "
            f"{float(best_causal['waste_cost_ratio_cvar95_delta_vs_A']):+.4f}; remaining gap to "
            f"O-Oracle is {gap_txt} (< {min_cost_reduction_pct:.1%}), so a simple forecast "
            "with waste-aware base-stock suffices."
        )
    elif not causal_beats and oracle_headroom is None:
        branch = "stop_rl_constrained"
        rationale = (
            f"Causal arm {best_causal_arm} does not clear the {min_cost_reduction_pct:.1%} "
            f"CI/Holm-backed bar vs A (use_holm={use_holm}, holm_rejected={holm_rejected}) "
            "and O-Oracle was not provided to verify remaining headroom."
        )
    else:
        gap_txt = f"{residual_gap:.1%}" if residual_gap is not None else "n/a"
        head_txt = f"{oracle_headroom:.1%}" if oracle_headroom is not None else "n/a"
        branch = "go_session2_learned_policy"
        rationale = (
            f"O-Oracle shows {head_txt} headroom vs A and {gap_txt} remains between "
            f"{best_causal_arm} ({float(best_causal['relative_reduction_vs_A']):.1%} vs A) "
            f"and O-Oracle (>= {min_cost_reduction_pct:.1%} bar); proceed to Session 2 "
            "learned inventory policy research."
        )

    base_ratio_cvar95 = _store_waste_ratio_cvar95(base)
    n_base_stores = len(base.per_store_cost)
    waste_note = base.waste_cvar95_note or (
        f"n_stores={n_base_stores} < 20: q95 equals single max store"
        if n_base_stores < 20
        else f"n_stores={n_base_stores}: upper 5% tail mean"
    )
    return {
        "branch": branch,
        "best_causal_arm": best_causal_arm,
        "baseline_cost_per_day": base.total_cost_per_day,
        "baseline_fill_rate": base.fill_rate,
        "baseline_waste_cvar95": base.waste_cvar95,
        "baseline_waste_cost_ratio_cvar95": base_ratio_cvar95,
        "waste_cvar95_note": waste_note,
        "min_cost_reduction_pct": min_cost_reduction_pct,
        "max_fill_drop": eff_fill_drop,
        "delta_fill": eff_fill_drop,
        "delta_waste": delta_waste,
        "delta_waste_metric": "waste_cost_ratio_cvar95",
        "bootstrap_method": bootstrap_method,
        "resamples": resamples,
        "use_holm": use_holm,
        "holm_rejected": holm_rejected,
        "oracle_headroom_pct": oracle_headroom,
        "residual_gap_pct": residual_gap,
        "causal_beats_A": causal_beats,
        "b2_beats_A": b2_beats,
        "comparisons": comparisons,
        "rationale": rationale,
    }
