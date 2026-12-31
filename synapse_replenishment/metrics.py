"""Evaluation metrics, paired store bootstrap, and Session 2 Go/No-Go gate.

Matches PREREG-1 bit-for-bit via ``synapse_kernel.release.objective.{PRIMARY, Weights}``
and ``math.fsum`` in item order. ``J_raw`` implicitly values ``end_on_hand`` at unit cost
``(1 - m) * p_i``; ``terminal_adj_cost_zero_salvage`` writes off all leftover units.
"""

from __future__ import annotations

import ctypes
import dataclasses
import math
import sys
import tracemalloc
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
        """No admissible interval could be estimated."""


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
    "get_peak_rss_mb",
    "holm_adjust",
    "monotone_age_salvage_cost",
    "paired_store_bootstrap",
    "session2_gate",
    "terminal_sensitivity_triple",
]

F64 = npt.NDArray[np.float64]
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


def _safe_waste_share(wasted: int, sold: int, policy: str) -> float:
    if sold > 0:
        return wasted / sold
    if wasted == 0:
        return 0.0
    if policy == "nan":
        return float("nan")
    if policy == "inf":
        return float("inf")
    if policy == "zero":
        return 0.0
    raise ValueError(f"unknown zero_sold_policy {policy!r}; expected ('nan', 'inf', 'zero')")


def _cvar_upper(values: F64, alpha: float = 0.95) -> float:
    arr = np.asarray(values, dtype=np.float64)
    finite = arr[np.isfinite(arr)]
    if finite.size == 0:
        return 0.0
    cutoff = float(np.quantile(finite, alpha))
    tail = finite[finite >= cutoff]
    return float(tail.mean()) if tail.size > 0 else cutoff


def _waste_note(n_stores: int) -> str:
    return (
        f"n_stores={n_stores} < 20: q95 equals single max store"
        if n_stores < 20
        else f"n_stores={n_stores}: upper 5% tail mean"
    )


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
    tape: ScenarioTape, outcome: V2Outcome, measured_days: float, expected_daily_rate: F64 | None
) -> tuple[float, float]:
    n_items = tape.demand.shape[1]
    if expected_daily_rate is not None:
        rates = np.asarray(expected_daily_rate, dtype=np.float64)
        if rates.shape != (n_items,):
            raise ValueError(f"expected_daily_rate must have shape ({n_items},), got {rates.shape}")
    else:
        rates = outcome.demanded.astype(np.float64) / measured_days
    fccs = [
        float(tape.case_pack[i]) / (float(rates[i]) * float(tape.shelf_life_hours[i]) / 24.0)
        for i in range(n_items)
        if math.isfinite(float(rates[i]))
        and float(rates[i]) > 0.0
        and float(tape.shelf_life_hours[i]) > 0.0
    ]
    if not fccs:
        return 0.0, 0.0
    return math.fsum(fccs) / len(fccs), sum(1 for v in fccs if v > 1.0) / len(fccs)


def _count_constraint_violations(tape: ScenarioTape, outcome: V2Outcome) -> int:
    n_items = tape.demand.shape[1]
    cutoffs = [set(spec.cutoff_hours) for spec in tape.suppliers]
    violations = 0
    for rec in outcome.decisions:
        if not 0 <= rec.item_index < n_items:
            violations += 1
            continue
        pack = int(tape.case_pack[rec.item_index])
        if (
            rec.projected_order < 0
            or (rec.hour % 24) not in cutoffs[int(tape.item_supplier[rec.item_index])]
            or (rec.projected_order % pack != 0)
        ):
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
    """Compute exact cost, service, turnover, FCC, and audit metrics."""
    if not (math.isfinite(measured_days) and measured_days > 0.0):
        raise ValueError(f"measured_days must be finite and > 0, got {measured_days!r}")
    prices = np.asarray(tape.prices, dtype=np.float64)
    lost, wasted, held = (
        outcome.lost.astype(np.float64),
        outcome.wasted.astype(np.float64),
        outcome.holding2.astype(np.float64),
    )
    lost_item = prices * (weights.lost_sale * lost) / measured_days
    waste_item = prices * (weights.waste * wasted) / measured_days
    hold_item = prices * (weights.holding_per_h2 * held) / measured_days
    per_item_cost = (
        prices
        * (weights.lost_sale * lost + weights.waste * wasted + weights.holding_per_h2 * held)
        / measured_days
    )
    end_writeoff = prices * (weights.waste * outcome.end_on_hand.astype(np.float64)) / measured_days

    total_cost = math.fsum(float(v) for v in per_item_cost)
    lost_cost = math.fsum(float(v) for v in lost_item)
    waste_cost = math.fsum(float(v) for v in waste_item)
    hold_cost = math.fsum(float(v) for v in hold_item)
    zero_salv = math.fsum([total_cost, *(float(v) for v in end_writeoff)])

    sold_tot, dem_tot, waste_tot = (
        int(outcome.sold.sum()),
        int(outcome.demanded.sum()),
        int(outcome.wasted.sum()),
    )
    end_oh_tot, end_oo_tot = int(outcome.end_on_hand.sum()), int(outcome.end_on_order.sum())
    ordered_arr = getattr(outcome, "ordered_total", None)
    ordered_tot = (
        int(np.asarray(ordered_arr, dtype=np.int64).sum())
        if ordered_arr is not None
        else int(outcome.received_all.sum() + end_oo_tot)
    )
    avg_oh = int(outcome.holding2.sum()) / (48.0 * measured_days)
    sell_hrs = int(outcome.selling_hours.sum())
    fcc_mean, fcc_gt_1 = _fresh_case_cover_stats(tape, outcome, measured_days, expected_daily_rate)

    unique_stores = sorted({int(s) for s in tape.store_ids})
    ps_cost: dict[int, float] = {}
    ps_fill: dict[int, float] = {}
    ps_waste: dict[int, float] = {}
    ps_wcost: dict[int, float] = {}
    ps_wratio: dict[int, float] = {}
    for sid in unique_stores:
        mask = tape.store_ids == sid
        idxs = np.nonzero(mask)[0]
        sc = math.fsum(float(per_item_cost[int(i)]) for i in idxs)
        swc = math.fsum(float(waste_item[int(i)]) for i in idxs)
        ps_cost[sid], ps_wcost[sid] = sc, swc
        ps_wratio[sid] = (swc / sc) if sc > 0.0 else 0.0
        s_sold, s_dem = int(outcome.sold[mask].sum()), int(outcome.demanded[mask].sum())
        ps_fill[sid] = (s_sold / s_dem) if s_dem > 0 else 0.0
        ps_waste[sid] = _safe_waste_share(int(outcome.wasted[mask].sum()), s_sold, zero_sold_policy)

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
        terminal_adj_cost_zero_salvage=zero_salv,
        waste_units=waste_tot,
        waste_share=_safe_waste_share(waste_tot, sold_tot, zero_sold_policy),
        waste_cost_per_day=waste_cost,
        lost_units=int(outcome.lost.sum()),
        lost_cost_per_day=lost_cost,
        holding_cost_per_day=hold_cost,
        fill_rate=(sold_tot / dem_tot) if dem_tot > 0 else 0.0,
        osa_rate=(int(outcome.in_stock_selling_hours.sum()) / sell_hrs) if sell_hrs > 0 else 0.0,
        turnover=((sold_tot / measured_days) / avg_oh) if avg_oh > 0.0 else 0.0,
        fresh_case_cover_mean=fcc_mean,
        fcc_gt_1_share=fcc_gt_1,
        fallback_count=sum(1 for d in outcome.decisions if d.used_fallback),
        clipped_count=sum(1 for d in outcome.decisions if d.projected_order != d.raw_order),
        constraint_violations=_count_constraint_violations(tape, outcome),
        per_store_cost=ps_cost,
        per_store_fill=ps_fill,
        per_store_waste=ps_waste,
        end_on_hand=end_oh_tot,
        end_on_order=end_oo_tot,
        ordered_total=ordered_tot,
        drain_cost=drain_cost,
        zs_cost=zero_salv,
        waste_cvar95=_cvar_upper(np.array(list(ps_wcost.values()), dtype=np.float64)),
        waste_cost_ratio_cvar95=_cvar_upper(np.array(list(ps_wratio.values()), dtype=np.float64)),
        waste_cvar95_note=_waste_note(len(unique_stores)),
        per_store_waste_cost=ps_wcost,
        per_store_waste_cost_ratio=ps_wratio,
    )


def monotone_age_salvage_cost(
    outcome_or_age_vec: Any,
    *,
    unit_costs: npt.ArrayLike,
    gamma_0: float,
    waste_salvage_ratio: float = 0.0,
    freshest_first: bool | None = None,
) -> float:
    """Write-off cost of terminal stock under monotone linear age-salvage decay."""
    if not (math.isfinite(gamma_0) and 0.0 <= gamma_0 <= 1.0):
        raise ValueError(f"gamma_0 must lie in [0, 1], got {gamma_0!r}")
    if not (math.isfinite(waste_salvage_ratio) and 0.0 <= waste_salvage_ratio <= gamma_0):
        raise ValueError(
            f"waste_salvage_ratio must lie in [0, {gamma_0}], got {waste_salvage_ratio!r}"
        )
    costs = np.asarray(unit_costs, dtype=np.float64)
    if costs.ndim != 1:
        raise ValueError(f"unit_costs must be 1D, got {costs.shape}")
    if (
        hasattr(outcome_or_age_vec, "end_age_vectors")
        and getattr(outcome_or_age_vec, "end_age_vectors", None) is not None
    ):
        age_arr = np.asarray(outcome_or_age_vec.end_age_vectors, dtype=np.float64)
        eff_ff = False if freshest_first is None else bool(freshest_first)
    elif hasattr(outcome_or_age_vec, "end_on_hand"):
        age_arr = np.asarray(outcome_or_age_vec.end_on_hand, dtype=np.float64)[:, None]
        eff_ff = True if freshest_first is None else bool(freshest_first)
    else:
        age_arr = np.asarray(outcome_or_age_vec, dtype=np.float64)
        if age_arr.ndim == 1:
            age_arr = age_arr[:, None]
        eff_ff = True if freshest_first is None else bool(freshest_first)
    if age_arr.ndim != 2 or age_arr.shape[0] != costs.shape[0]:
        raise ValueError(f"age vector shape {age_arr.shape} incompatible with costs {costs.shape}")
    if bool((age_arr < 0.0).any()) or not bool(np.all(np.isfinite(age_arr))):
        raise ValueError("age quantities must be finite and non-negative")
    n_ages = age_arr.shape[1]
    if n_ages == 0:
        return 0.0
    gammas = (
        np.array([gamma_0], dtype=np.float64)
        if n_ages == 1
        else np.linspace(gamma_0, waste_salvage_ratio, n_ages)
        if eff_ff
        else np.linspace(waste_salvage_ratio, gamma_0, n_ages)
    )
    return math.fsum(float(v) for v in (costs * (age_arr * (1.0 - gammas)[None, :]).sum(axis=1)))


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
    m = evaluate_outcome(
        tape,
        outcome,
        arm="terminal_sensitivity",
        measured_days=measured_days,
        weights=weights,
        drain_cost=drain_cost,
    )
    unit_costs = np.asarray(tape.prices, dtype=np.float64) * weights.waste
    env = {
        f"gamma_{g0:g}": m.total_cost_per_day
        + monotone_age_salvage_cost(
            outcome,
            unit_costs=unit_costs,
            gamma_0=float(g0),
            waste_salvage_ratio=waste_salvage_ratio,
        )
        / measured_days
        for g0 in gamma_0_grid
    }
    return {
        "raw_unit_salvage": m.total_cost_per_day,
        "zero_salvage": m.terminal_adj_cost_zero_salvage,
        "drain_out": drain_cost,
        "monotone_age_salvage": env,
        "end_on_hand": m.end_on_hand,
        "end_on_order": m.end_on_order,
        "ordered_total": m.ordered_total,
    }


def get_peak_rss_mb() -> float:
    """Return peak process RSS in MiB (Win32, POSIX resource, or tracemalloc)."""
    if sys.platform == "win32":

        class _Counters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        try:
            c = _Counters()
            c.cb = ctypes.sizeof(c)
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            fn = (
                getattr(k32, "K32GetProcessMemoryInfo", None)
                or ctypes.windll.psapi.GetProcessMemoryInfo
            )
            fn.argtypes = (ctypes.c_void_p, ctypes.POINTER(_Counters), ctypes.c_ulong)
            fn.restype = ctypes.c_int
            if fn(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
                return float(c.PeakWorkingSetSize) / (1024.0 * 1024.0)
        except (AttributeError, OSError):
            pass
    else:
        try:
            import resource

            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            return float(rss) / (1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0)
        except (ImportError, OSError):
            pass
    return (
        float(tracemalloc.get_traced_memory()[1]) / (1024.0 * 1024.0)
        if tracemalloc.is_tracing()
        else 0.0
    )


def holm_adjust(
    clears: Mapping[str, Callable[[float], bool]], *, alpha: float = 0.025
) -> tuple[frozenset[str], list[dict[str, Any]]]:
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
    """Paired bootstrap over shared store IDs returning ``(mean(b - a), lo, hi)``."""
    shared = sorted(set(cost_a) & set(cost_b))
    if not shared:
        raise ValueError("no shared store IDs between cost_a and cost_b")
    if resamples < 1 or not (math.isfinite(alpha) and 0.0 < alpha < 1.0):
        raise ValueError("invalid resamples or alpha")
    if method not in ("bca", "percentile"):
        raise ValueError(f"unknown bootstrap method {method!r}")
    diffs = np.array([float(cost_b[s]) - float(cost_a[s]) for s in shared], dtype=np.float64)
    mean_diff = math.fsum(float(v) for v in diffs) / len(diffs)
    if len(shared) == 1:
        return mean_diff, mean_diff, mean_diff
    idx = np.random.Generator(np.random.PCG64(seed)).integers(
        0, len(diffs), size=(resamples, len(diffs)), dtype=np.int64
    )
    if method == "bca":
        boot = _bca_bootstrap(diffs, idx)
        lo, hi = (
            float(_bca_endpoint(boot, alpha / 2.0)),
            float(_bca_endpoint(boot, 1.0 - alpha / 2.0)),
        )
    else:
        lo_q, hi_q = np.quantile(diffs[idx].mean(axis=1), [alpha / 2.0, 1.0 - alpha / 2.0])
        lo, hi = float(lo_q), float(hi_q)
    if require_bracketing and (
        not (math.isfinite(lo) and math.isfinite(hi) and math.isfinite(mean_diff))
        or lo > hi
        or not (lo <= mean_diff <= hi)
    ):
        raise IntervalUnavailableError(
            f"paired store {method} interval [{lo!r}, {hi!r}] does not bracket {mean_diff!r}"
        )
    return float(mean_diff), lo, hi


def _store_waste_ratio_cvar95(metrics: StoreMetrics) -> float:
    if metrics.per_store_waste_cost_ratio:
        return _cvar_upper(
            np.array(list(metrics.per_store_waste_cost_ratio.values()), dtype=np.float64)
        )
    if metrics.per_store_waste_cost and metrics.per_store_cost:
        ratios = [
            float(metrics.per_store_waste_cost[s]) / float(metrics.per_store_cost[s])
            if float(metrics.per_store_cost[s]) > 0.0
            else 0.0
            for s in sorted(set(metrics.per_store_waste_cost) & set(metrics.per_store_cost))
        ]
        if ratios:
            return _cvar_upper(np.array(ratios, dtype=np.float64))
    return float(metrics.waste_cost_ratio_cvar95)


def _arm_comparison(
    base: StoreMetrics, cand: StoreMetrics, *, seed: int, resamples: int = 2000, method: str = "bca"
) -> dict[str, Any]:
    delta, lo95, hi95 = paired_store_bootstrap(
        base.per_store_cost, cand.per_store_cost, seed=seed, resamples=resamples, method=method
    )
    shared = sorted(set(base.per_store_cost) & set(cand.per_store_cost))
    b_sum = math.fsum(float(base.per_store_cost[s]) for s in shared)
    c_sum = math.fsum(float(cand.per_store_cost[s]) for s in shared)
    b_ratio, c_ratio = _store_waste_ratio_cvar95(base), _store_waste_ratio_cvar95(cand)
    return {
        "cost_per_day": cand.total_cost_per_day,
        "cost_delta_vs_A": delta,
        "ci95_delta_vs_A": [lo95, hi95],
        "bootstrap_method": method,
        "resamples": resamples,
        "relative_reduction_vs_A": (
            (base.total_cost_per_day - cand.total_cost_per_day) / base.total_cost_per_day
        )
        if base.total_cost_per_day > 0.0
        else 0.0,
        "pooled_sum_rel_delta": ((c_sum - b_sum) / b_sum) if b_sum > 0.0 else 0.0,
        "mean_store_rel_delta": (delta / (b_sum / len(shared)))
        if (shared and b_sum > 0.0)
        else 0.0,
        "fill_delta_vs_A": cand.fill_rate - base.fill_rate,
        "waste_cvar95": cand.waste_cvar95,
        "waste_cvar95_delta_vs_A": cand.waste_cvar95 - base.waste_cvar95,
        "waste_cost_ratio_cvar95": c_ratio,
        "waste_cost_ratio_cvar95_delta_vs_A": c_ratio - b_ratio,
        "waste_cvar95_note": cand.waste_cvar95_note or _waste_note(len(shared)),
        "waste_share": cand.waste_share,
        "end_on_hand": cand.end_on_hand,
        "end_on_order": cand.end_on_order,
        "drain_cost": cand.drain_cost,
        "zs_cost": cand.zs_cost,
    }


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
    """Evaluate replenishment arms with joint cost, fill, and waste-CVaR95 non-inferiority."""
    if "A" not in metrics_by_arm:
        raise ValueError("metrics_by_arm must include baseline arm 'A'")
    eff_fill_drop = float(max_fill_drop if delta_fill is None else delta_fill)
    base = metrics_by_arm["A"]
    comps = {
        a: _arm_comparison(
            base, metrics_by_arm[a], seed=seed, resamples=resamples, method=bootstrap_method
        )
        for a in _KNOWN_GATE_ARMS
        if a in metrics_by_arm
    }
    causal = [a for a in _CAUSAL_GATE_ARMS if a in comps]
    if not causal:
        raise ValueError(
            f"metrics_by_arm must include at least one causal arm from {_CAUSAL_GATE_ARMS}"
        )

    def _non_inf(c: dict[str, Any]) -> bool:
        return (
            float(c["fill_delta_vs_A"]) >= -eff_fill_drop
            and float(c["waste_cost_ratio_cvar95_delta_vs_A"]) <= delta_waste
        )

    boots: dict[str, Any] = {}
    holm_rejected: list[str] = []
    if use_holm:
        for name in causal:
            shared = sorted(set(base.per_store_cost) & set(metrics_by_arm[name].per_store_cost))
            if len(shared) >= 2:
                diffs = np.array(
                    [
                        float(base.per_store_cost[s])
                        - float(metrics_by_arm[name].per_store_cost[s])
                        for s in shared
                    ],
                    dtype=np.float64,
                )
                idx = np.random.Generator(np.random.PCG64(seed)).integers(
                    0, len(diffs), size=(resamples, len(diffs)), dtype=np.int64
                )
                boots[name] = _bca_bootstrap(diffs, idx)
        if boots:
            clears = {
                n: (
                    lambda gamma, k=n: float(_bca_endpoint(boots[k], gamma)) > 0.0
                    and _non_inf(comps[k])
                )
                for n in boots
            }
            holm_rejected = sorted(holm_adjust(clears, alpha=0.025)[0])

    def _beats(arm_name: str, c: dict[str, Any]) -> bool:
        holm_ok = (arm_name in holm_rejected) if (use_holm and arm_name in boots) else True
        return (
            float(c["relative_reduction_vs_A"]) >= min_cost_reduction_pct
            and float(c["ci95_delta_vs_A"][1]) < 0.0
            and _non_inf(c)
            and holm_ok
        )

    feasible = [a for a in causal if _non_inf(comps[a])]
    best_arm = min(feasible or causal, key=lambda a: float(comps[a]["cost_per_day"]))
    best = comps[best_arm]
    causal_beats = _beats(best_arm, best)
    b2_beats = _beats("B2", comps["B2"]) if "B2" in comps else False
    ora = comps.get("O-Oracle")
    ora_head = float(ora["relative_reduction_vs_A"]) if ora is not None else None
    gap = (
        (float(best["cost_per_day"]) - float(ora["cost_per_day"])) / base.total_cost_per_day
        if (ora is not None and base.total_cost_per_day > 0.0)
        else None
    )
    if ora_head is not None and ora_head < min_cost_reduction_pct:
        branch, rationale = (
            "stop_rl_constrained",
            f"O-Oracle reduces cost by {ora_head:.1%} (< {min_cost_reduction_pct:.1%}); bottleneck is constraints.",
        )
    elif not causal_beats and b2_beats:
        branch, rationale = (
            "promo_feed_dependent",
            f"Causal {best_arm} misses bar while B2 achieves {float(comps['B2']['relative_reduction_vs_A']):.1%}.",
        )
    elif causal_beats and (gap is None or gap < min_cost_reduction_pct):
        branch, rationale = (
            "keep_simple_forecast",
            f"Causal {best_arm} clears bar ({float(best['relative_reduction_vs_A']):.1%}); gap to oracle < {min_cost_reduction_pct:.1%}.",
        )
    elif not causal_beats and ora_head is None:
        branch, rationale = (
            "stop_rl_constrained",
            f"Causal {best_arm} misses bar (holm_rejected={holm_rejected}) and O-Oracle absent.",
        )
    else:
        branch, rationale = (
            "go_session2_learned_policy",
            f"O-Oracle headroom {ora_head:.1%} and gap {gap:.1%} >= {min_cost_reduction_pct:.1%}.",
        )
    return {
        "branch": branch,
        "best_causal_arm": best_arm,
        "baseline_cost_per_day": base.total_cost_per_day,
        "baseline_fill_rate": base.fill_rate,
        "baseline_waste_cvar95": base.waste_cvar95,
        "baseline_waste_cost_ratio_cvar95": _store_waste_ratio_cvar95(base),
        "waste_cvar95_note": base.waste_cvar95_note or _waste_note(len(base.per_store_cost)),
        "min_cost_reduction_pct": min_cost_reduction_pct,
        "max_fill_drop": eff_fill_drop,
        "delta_fill": eff_fill_drop,
        "delta_waste": delta_waste,
        "delta_waste_metric": "waste_cost_ratio_cvar95",
        "bootstrap_method": bootstrap_method,
        "resamples": resamples,
        "use_holm": use_holm,
        "holm_rejected": holm_rejected,
        "oracle_headroom_pct": ora_head,
        "residual_gap_pct": gap,
        "causal_beats_A": causal_beats,
        "b2_beats_A": b2_beats,
        "comparisons": comps,
        "rationale": rationale,
    }
