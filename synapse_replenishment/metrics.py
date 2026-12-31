"""Evaluation metrics, paired store bootstrap, and Session 2 Go/No-Go gate."""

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
    raise ValueError(f"unknown zero_sold_policy {policy!r}")


def _cvar_upper(values: F64, alpha: float = 0.95) -> float:
    fin = np.asarray(values, float)
    fin = fin[np.isfinite(fin)]
    if fin.size == 0:
        return 0.0
    cut = float(np.quantile(fin, alpha))
    tail = fin[fin >= cut]
    return float(tail.mean()) if tail.size else cut


def _waste_note(n: int) -> str:
    return (
        f"n_stores={n} < 20: q95 equals single max store"
        if n < 20
        else f"n_stores={n}: upper 5% tail mean"
    )


@dataclasses.dataclass(frozen=True)
class StoreMetrics:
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


def _fcc_stats(
    tape: ScenarioTape, out: V2Outcome, md: float, exp_rate: F64 | None
) -> tuple[float, float]:
    rates = np.asarray(exp_rate, float) if exp_rate is not None else out.demanded.astype(float) / md
    fccs = [
        float(tape.case_pack[i]) / (float(rates[i]) * float(tape.shelf_life_hours[i]) / 24.0)
        for i in range(tape.demand.shape[1])
        if math.isfinite(float(rates[i]))
        and float(rates[i]) > 0.0
        and float(tape.shelf_life_hours[i]) > 0.0
    ]
    return (
        (math.fsum(fccs) / len(fccs), sum(v > 1.0 for v in fccs) / len(fccs))
        if fccs
        else (0.0, 0.0)
    )


def _violations(tape: ScenarioTape, out: V2Outcome) -> int:
    n, cuts = tape.demand.shape[1], [set(s.cutoff_hours) for s in tape.suppliers]
    return sum(
        not (0 <= r.item_index < n)
        or r.projected_order < 0
        or (r.hour % 24) not in cuts[int(tape.item_supplier[r.item_index])]
        or r.projected_order % int(tape.case_pack[r.item_index]) != 0
        for r in out.decisions
    )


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
        raise ValueError(f"invalid measured_days {measured_days!r}")
    p = np.asarray(tape.prices, float)
    lost, wasted, held = (
        outcome.lost.astype(float),
        outcome.wasted.astype(float),
        outcome.holding2.astype(float),
    )
    l_it = p * (weights.lost_sale * lost) / measured_days
    w_it = p * (weights.waste * wasted) / measured_days
    h_it = p * (weights.holding_per_h2 * held) / measured_days
    p_it = (
        p
        * (weights.lost_sale * lost + weights.waste * wasted + weights.holding_per_h2 * held)
        / measured_days
    )
    eo_it = p * (weights.waste * outcome.end_on_hand.astype(float)) / measured_days
    tot = math.fsum(float(v) for v in p_it)
    zs = math.fsum([tot, *(float(v) for v in eo_it)])
    sold, dem = int(outcome.sold.sum()), int(outcome.demanded.sum())
    wt, end_oh, end_oo = (
        int(outcome.wasted.sum()),
        int(outcome.end_on_hand.sum()),
        int(outcome.end_on_order.sum()),
    )
    oa = getattr(outcome, "ordered_total", None)
    ord_t = (
        int(np.asarray(oa, np.int64).sum())
        if oa is not None
        else int(outcome.received_all.sum() + end_oo)
    )
    avg_oh = int(outcome.holding2.sum()) / (48.0 * measured_days)
    sell_h = int(outcome.selling_hours.sum())
    fcc_m, fcc_1 = _fcc_stats(tape, outcome, measured_days, expected_daily_rate)
    stores = sorted({int(s) for s in tape.store_ids})
    ps_c, ps_f, ps_w, ps_wc, ps_wr = {}, {}, {}, {}, {}
    for sid in stores:
        m = tape.store_ids == sid
        ix = np.nonzero(m)[0]
        sc = math.fsum(float(p_it[int(i)]) for i in ix)
        swc = math.fsum(float(w_it[int(i)]) for i in ix)
        ss, sd = int(outcome.sold[m].sum()), int(outcome.demanded[m].sum())
        ps_c[sid], ps_wc[sid], ps_wr[sid] = sc, swc, (swc / sc) if sc > 0.0 else 0.0
        ps_f[sid] = (ss / sd) if sd > 0 else 0.0
        ps_w[sid] = _safe_waste_share(int(outcome.wasted[m].sum()), ss, zero_sold_policy)
    pk = (
        int(tape.case_pack[0])
        if bool(np.all(tape.case_pack == tape.case_pack[0]))
        else int(tape.case_pack.max())
    )
    return StoreMetrics(
        arm=arm,
        censoring_mode=tape.censoring_mode,
        case_pack=pk,
        total_cost_per_day=tot,
        terminal_adj_cost_salvage_unit=tot,
        terminal_adj_cost_zero_salvage=zs,
        waste_units=wt,
        waste_share=_safe_waste_share(wt, sold, zero_sold_policy),
        waste_cost_per_day=math.fsum(float(v) for v in w_it),
        lost_units=int(outcome.lost.sum()),
        lost_cost_per_day=math.fsum(float(v) for v in l_it),
        holding_cost_per_day=math.fsum(float(v) for v in h_it),
        fill_rate=(sold / dem) if dem > 0 else 0.0,
        osa_rate=(int(outcome.in_stock_selling_hours.sum()) / sell_h) if sell_h > 0 else 0.0,
        turnover=((sold / measured_days) / avg_oh) if avg_oh > 0.0 else 0.0,
        fresh_case_cover_mean=fcc_m,
        fcc_gt_1_share=fcc_1,
        fallback_count=sum(d.used_fallback for d in outcome.decisions),
        clipped_count=sum(d.projected_order != d.raw_order for d in outcome.decisions),
        constraint_violations=_violations(tape, outcome),
        per_store_cost=ps_c,
        per_store_fill=ps_f,
        per_store_waste=ps_w,
        end_on_hand=end_oh,
        end_on_order=end_oo,
        ordered_total=ord_t,
        drain_cost=drain_cost,
        zs_cost=zs,
        waste_cvar95=_cvar_upper(np.array(list(ps_wc.values()), float)),
        waste_cost_ratio_cvar95=_cvar_upper(np.array(list(ps_wr.values()), float)),
        waste_cvar95_note=_waste_note(len(stores)),
        per_store_waste_cost=ps_wc,
        per_store_waste_cost_ratio=ps_wr,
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
    if not (0.0 <= waste_salvage_ratio <= gamma_0 <= 1.0):
        raise ValueError("invalid gamma_0/waste_salvage_ratio bounds")
    costs = np.asarray(unit_costs, float)
    eav = getattr(outcome_or_age_vec, "end_age_vectors", None)
    if eav is not None:
        arr, ff = (
            np.asarray(eav, float),
            (False if freshest_first is None else bool(freshest_first)),
        )
    elif hasattr(outcome_or_age_vec, "end_on_hand"):
        arr = np.asarray(outcome_or_age_vec.end_on_hand, float)[:, None]
        ff = True if freshest_first is None else bool(freshest_first)
    else:
        raw = np.asarray(outcome_or_age_vec, float)
        arr = raw[:, None] if raw.ndim == 1 else raw
        ff = True if freshest_first is None else bool(freshest_first)
    if (
        arr.ndim != 2
        or arr.shape[0] != costs.shape[0]
        or bool((arr < 0).any())
        or not bool(np.all(np.isfinite(arr)))
    ):
        raise ValueError("invalid age vector array")
    na = arr.shape[1]
    if na == 0:
        return 0.0
    g = (
        np.array([gamma_0])
        if na == 1
        else np.linspace(
            gamma_0 if ff else waste_salvage_ratio, waste_salvage_ratio if ff else gamma_0, na
        )
    )
    return math.fsum(float(v) for v in (costs * (arr * (1.0 - g)[None, :]).sum(axis=1)))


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
    uc = np.asarray(tape.prices, float) * weights.waste
    env = {
        f"gamma_{g:g}": m.total_cost_per_day
        + monotone_age_salvage_cost(
            outcome, unit_costs=uc, gamma_0=float(g), waste_salvage_ratio=waste_salvage_ratio
        )
        / measured_days
        for g in gamma_0_grid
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
        flds = [("cb", ctypes.c_ulong), ("pf", ctypes.c_ulong)] + [
            (k, ctypes.c_size_t) for k in ("pws", "ws", "qpp", "qp", "qnp", "qn", "pu", "ppu")
        ]
        _c = type("_C", (ctypes.Structure,), {"_fields_": flds})
        try:
            c, k = _c(), ctypes.windll.kernel32
            c.cb = ctypes.sizeof(c)
            k.GetCurrentProcess.restype = ctypes.c_void_p
            fn = (
                getattr(k, "K32GetProcessMemoryInfo", None)
                or ctypes.windll.psapi.GetProcessMemoryInfo
            )
            fn.argtypes, fn.restype = (
                (ctypes.c_void_p, ctypes.POINTER(_c), ctypes.c_ulong),
                ctypes.c_int,
            )
            if fn(k.GetCurrentProcess(), ctypes.byref(c), c.cb):
                return float(c.pws) / 1048576.0
        except (AttributeError, OSError):
            pass
    else:
        try:
            import resource

            div = 1048576.0 if sys.platform == "darwin" else 1024.0
            return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / div
        except (ImportError, OSError):
            pass
    return (
        float(tracemalloc.get_traced_memory()[1]) / 1048576.0 if tracemalloc.is_tracing() else 0.0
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
    sh = sorted(set(cost_a) & set(cost_b))
    if not sh or resamples < 1 or not (0.0 < alpha < 1.0) or method not in ("bca", "percentile"):
        raise ValueError("invalid paired_store_bootstrap arguments")
    diffs = np.array([float(cost_b[s]) - float(cost_a[s]) for s in sh], float)
    md = math.fsum(float(v) for v in diffs) / len(diffs)
    if len(sh) == 1:
        return md, md, md
    rng = np.random.Generator(np.random.PCG64(seed))
    idx = rng.integers(0, len(diffs), (resamples, len(diffs)), dtype=np.int64)
    if method == "bca":
        bt = _bca_bootstrap(diffs, idx)
        lo, hi = float(_bca_endpoint(bt, alpha / 2.0)), float(_bca_endpoint(bt, 1.0 - alpha / 2.0))
    else:
        lo, hi = (
            float(x) for x in np.quantile(diffs[idx].mean(axis=1), [alpha / 2.0, 1.0 - alpha / 2.0])
        )
    if require_bracketing and (
        not (math.isfinite(lo) and math.isfinite(hi) and math.isfinite(md)) or not (lo <= md <= hi)
    ):
        raise IntervalUnavailableError(f"interval [{lo!r}, {hi!r}] does not bracket {md!r}")
    return float(md), lo, hi


def _waste_ratio_cvar(m: StoreMetrics) -> float:
    if m.per_store_waste_cost_ratio:
        return _cvar_upper(np.array(list(m.per_store_waste_cost_ratio.values()), float))
    return float(m.waste_cost_ratio_cvar95)


def _arm_comp(
    base: StoreMetrics, cand: StoreMetrics, seed: int, resamples: int, method: str
) -> dict[str, Any]:
    d, lo, hi = paired_store_bootstrap(
        base.per_store_cost, cand.per_store_cost, seed=seed, resamples=resamples, method=method
    )
    sh = sorted(set(base.per_store_cost) & set(cand.per_store_cost))
    bs = math.fsum(float(base.per_store_cost[s]) for s in sh)
    cs = math.fsum(float(cand.per_store_cost[s]) for s in sh)
    br, cr = _waste_ratio_cvar(base), _waste_ratio_cvar(cand)
    rel = (
        ((base.total_cost_per_day - cand.total_cost_per_day) / base.total_cost_per_day)
        if base.total_cost_per_day > 0
        else 0.0
    )
    return {
        "cost_per_day": cand.total_cost_per_day,
        "cost_delta_vs_A": d,
        "ci95_delta_vs_A": [lo, hi],
        "bootstrap_method": method,
        "resamples": resamples,
        "relative_reduction_vs_A": rel,
        "pooled_sum_rel_delta": ((cs - bs) / bs) if bs > 0 else 0.0,
        "mean_store_rel_delta": (d / (bs / len(sh))) if (sh and bs > 0) else 0.0,
        "fill_delta_vs_A": cand.fill_rate - base.fill_rate,
        "waste_cvar95": cand.waste_cvar95,
        "waste_cvar95_delta_vs_A": cand.waste_cvar95 - base.waste_cvar95,
        "waste_cost_ratio_cvar95": cr,
        "waste_cost_ratio_cvar95_delta_vs_A": cr - br,
        "waste_cvar95_note": cand.waste_cvar95_note or _waste_note(len(sh)),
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
    eff_fd, base = float(max_fill_drop if delta_fill is None else delta_fill), metrics_by_arm["A"]
    comps = {
        a: _arm_comp(base, metrics_by_arm[a], seed, resamples, bootstrap_method)
        for a in _KNOWN_GATE_ARMS
        if a in metrics_by_arm
    }
    causal = [a for a in _CAUSAL_GATE_ARMS if a in comps]
    if not causal:
        raise ValueError(f"need at least one causal arm from {_CAUSAL_GATE_ARMS}")

    def _ni(c: dict[str, Any]) -> bool:
        return (
            float(c["fill_delta_vs_A"]) >= -eff_fd
            and float(c["waste_cost_ratio_cvar95_delta_vs_A"]) <= delta_waste
        )

    boots: dict[str, Any] = {}
    h_rej: list[str] = []
    if use_holm:
        for n in causal:
            sh = sorted(set(base.per_store_cost) & set(metrics_by_arm[n].per_store_cost))
            if len(sh) >= 2:
                df = np.array(
                    [
                        float(base.per_store_cost[s]) - float(metrics_by_arm[n].per_store_cost[s])
                        for s in sh
                    ],
                    float,
                )
                idx = np.random.Generator(np.random.PCG64(seed)).integers(
                    0, len(df), (resamples, len(df)), dtype=np.int64
                )
                boots[n] = _bca_bootstrap(df, idx)
        if boots:
            clears = {
                n: (lambda g, k=n: float(_bca_endpoint(boots[k], g)) > 0.0 and _ni(comps[k]))
                for n in boots
            }
            h_rej = sorted(holm_adjust(clears, alpha=0.025)[0])

    def _bt(name: str, c: dict[str, Any]) -> bool:
        h_ok = (name in h_rej) if (use_holm and name in boots) else True
        return (
            float(c["relative_reduction_vs_A"]) >= min_cost_reduction_pct
            and float(c["ci95_delta_vs_A"][1]) < 0.0
            and _ni(c)
            and h_ok
        )

    best_a = min(
        [a for a in causal if _ni(comps[a])] or causal,
        key=lambda a: float(comps[a]["cost_per_day"]),
    )
    best, c_bt = comps[best_a], _bt(best_a, comps[best_a])
    b2_bt = _bt("B2", comps["B2"]) if "B2" in comps else False
    ora = comps.get("O-Oracle")
    oh = float(ora["relative_reduction_vs_A"]) if ora is not None else None
    gap = (
        (float(best["cost_per_day"]) - float(ora["cost_per_day"])) / base.total_cost_per_day
        if (ora is not None and base.total_cost_per_day > 0)
        else None
    )
    if oh is not None and oh < min_cost_reduction_pct:
        br, rat = "stop_rl_constrained", f"O-Oracle {oh:.1%} < {min_cost_reduction_pct:.1%}."
    elif not c_bt and b2_bt:
        br, rat = "promo_feed_dependent", f"Causal {best_a} misses bar while B2 clears."
    elif c_bt and (gap is None or gap < min_cost_reduction_pct):
        br, rat = (
            "keep_simple_forecast",
            f"Causal {best_a} clears bar; gap to oracle < {min_cost_reduction_pct:.1%}.",
        )
    elif not c_bt and oh is None:
        br, rat = (
            "stop_rl_constrained",
            f"Causal {best_a} misses bar (holm={h_rej}) and O-Oracle absent.",
        )
    else:
        br, rat = (
            "go_session2_learned_policy",
            f"O-Oracle {oh:.1%}, gap {gap:.1%} >= {min_cost_reduction_pct:.1%}.",
        )
    return {
        "branch": br,
        "best_causal_arm": best_a,
        "baseline_cost_per_day": base.total_cost_per_day,
        "baseline_fill_rate": base.fill_rate,
        "baseline_waste_cvar95": base.waste_cvar95,
        "baseline_waste_cost_ratio_cvar95": _waste_ratio_cvar(base),
        "waste_cvar95_note": base.waste_cvar95_note or _waste_note(len(base.per_store_cost)),
        "min_cost_reduction_pct": min_cost_reduction_pct,
        "max_fill_drop": eff_fd,
        "delta_fill": eff_fd,
        "delta_waste": delta_waste,
        "delta_waste_metric": "waste_cost_ratio_cvar95",
        "bootstrap_method": bootstrap_method,
        "resamples": resamples,
        "use_holm": use_holm,
        "holm_rejected": h_rej,
        "oracle_headroom_pct": oh,
        "residual_gap_pct": gap,
        "causal_beats_A": c_bt,
        "b2_beats_A": b2_bt,
        "comparisons": comps,
        "rationale": rat,
    }
