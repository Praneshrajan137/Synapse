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
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.objective import PRIMARY, Weights

if TYPE_CHECKING:
    from collections.abc import Mapping

    from synapse_replenishment.env import V2Outcome
    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "PRIMARY",
    "StoreMetrics",
    "Weights",
    "evaluate_outcome",
    "paired_store_bootstrap",
    "session2_gate",
]

F64 = npt.NDArray[np.float64]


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
) -> StoreMetrics:
    """Compute exact cost, service, turnover, FCC, and audit metrics.

    Formula notes:
    - ``total_cost_per_day`` matches ``synapse_kernel.release.objective.replicate_costs``
      using ``math.fsum`` in item order.
    - ``terminal_adj_cost_salvage_unit`` equals ``total_cost_per_day`` (see module
      docstring: PREREG-1's waste-based objective implicitly values ``end_on_hand``
      at unit cost ``(1 - m) * p_i``).
    - ``terminal_adj_cost_zero_salvage`` adds
      ``sum_i p_i * (1 - m) * end_on_hand_i / measured_days`` (treating leftover
      stock at horizon end as completely worthless).
    - ``turnover`` is ``sum(sold) / avg_on_hand_units`` over the measured window,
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

    fill = (sold_tot / dem_tot) if dem_tot > 0 else 0.0
    waste_sh = (waste_tot / sold_tot) if sold_tot > 0 else 0.0
    osa = (instock_hrs / sell_hrs) if sell_hrs > 0 else 0.0
    avg_on_hand = holding2_tot / (48.0 * measured_days)
    turnover = (sold_tot / avg_on_hand) if avg_on_hand > 0.0 else 0.0

    fcc_mean, fcc_gt_1 = _fresh_case_cover_stats(tape, outcome, measured_days, expected_daily_rate)
    fallback_count = sum(1 for d in outcome.decisions if d.used_fallback)
    clipped_count = sum(1 for d in outcome.decisions if d.projected_order != d.raw_order)
    violations = _count_constraint_violations(tape, outcome)

    unique_stores = sorted({int(s) for s in tape.store_ids})
    per_store_cost: dict[int, float] = {}
    per_store_fill: dict[int, float] = {}
    per_store_waste: dict[int, float] = {}
    for sid in unique_stores:
        mask = tape.store_ids == sid
        idxs = np.nonzero(mask)[0]
        per_store_cost[sid] = math.fsum(float(per_item_cost[int(i)]) for i in idxs)
        s_sold = int(outcome.sold[mask].sum())
        s_dem = int(outcome.demanded[mask].sum())
        s_waste = int(outcome.wasted[mask].sum())
        per_store_fill[sid] = (s_sold / s_dem) if s_dem > 0 else 0.0
        per_store_waste[sid] = (s_waste / s_sold) if s_sold > 0 else 0.0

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
    )


def paired_store_bootstrap(
    cost_a: Mapping[int, float],
    cost_b: Mapping[int, float],
    *,
    seed: int = 20261223,
    resamples: int = 2000,
) -> tuple[float, float, float]:
    """Paired bootstrap over shared store IDs returning ``(mean(b - a), lo95, hi95)``.

    Negative values indicate ``cost_b`` is lower than ``cost_a``.
    """
    shared = sorted(set(cost_a) & set(cost_b))
    if not shared:
        raise ValueError("no shared store IDs between cost_a and cost_b")
    if resamples < 1:
        raise ValueError(f"resamples must be >= 1, got {resamples}")

    diffs = np.array([float(cost_b[s]) - float(cost_a[s]) for s in shared], dtype=np.float64)
    mean_diff = math.fsum(float(v) for v in diffs) / len(diffs)
    if len(shared) == 1:
        return mean_diff, mean_diff, mean_diff

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diffs), size=(resamples, len(diffs)))
    boot_means = diffs[idx].mean(axis=1)
    lo95, hi95 = np.quantile(boot_means, [0.025, 0.975])
    return float(mean_diff), float(lo95), float(hi95)


def _arm_comparison(
    base: StoreMetrics,
    cand: StoreMetrics,
    *,
    seed: int,
) -> dict[str, Any]:
    delta, lo95, hi95 = paired_store_bootstrap(base.per_store_cost, cand.per_store_cost, seed=seed)
    rel_reduction = (
        (base.total_cost_per_day - cand.total_cost_per_day) / base.total_cost_per_day
        if base.total_cost_per_day > 0.0
        else 0.0
    )
    fill_delta = cand.fill_rate - base.fill_rate
    return {
        "cost_per_day": cand.total_cost_per_day,
        "cost_delta_vs_A": delta,
        "ci95_delta_vs_A": [lo95, hi95],
        "relative_reduction_vs_A": rel_reduction,
        "fill_delta_vs_A": fill_delta,
        "waste_share": cand.waste_share,
    }


def session2_gate(
    metrics_by_arm: Mapping[str, StoreMetrics],
    *,
    seed: int = 20261223,
    min_cost_reduction_pct: float = 0.05,
    max_fill_drop: float = 0.01,
) -> dict[str, Any]:
    """Evaluate Session 1 arms and recommend the Session 2 branch.

    Expected arms: ``"A"`` (required static baseline), ``"B1"`` and/or ``"B1-Q"``
    (causal history-only forecast arms), optional ``"B2"`` (hypothetical known
    future promo arm), and optional ``"O-Oracle"`` (inadmissible demand oracle).

    Returns a JSON-ready dict whose ``branch`` is one of:
    ``"stop_rl_constrained"``, ``"keep_simple_forecast"``,
    ``"go_session2_learned_policy"``, or ``"promo_feed_dependent"``.
    """
    if "A" not in metrics_by_arm:
        raise ValueError("metrics_by_arm must include baseline arm 'A'")
    base = metrics_by_arm["A"]

    comparisons: dict[str, dict[str, Any]] = {}
    for arm_name in ("O-Oracle", "B1", "B1-Q", "B2"):
        if arm_name in metrics_by_arm:
            comparisons[arm_name] = _arm_comparison(base, metrics_by_arm[arm_name], seed=seed)

    causal_arms = [name for name in ("B1", "B1-Q") if name in comparisons]
    if not causal_arms:
        raise ValueError("metrics_by_arm must include at least one causal arm ('B1' or 'B1-Q')")

    feasible_causal = [
        name for name in causal_arms if comparisons[name]["fill_delta_vs_A"] >= -max_fill_drop
    ]
    pool = feasible_causal if feasible_causal else causal_arms
    best_causal_arm = min(pool, key=lambda name: float(comparisons[name]["cost_per_day"]))
    best_causal = comparisons[best_causal_arm]

    def _beats(comp: dict[str, Any]) -> bool:
        return (
            float(comp["relative_reduction_vs_A"]) >= min_cost_reduction_pct
            and float(comp["ci95_delta_vs_A"][1]) < 0.0
            and float(comp["fill_delta_vs_A"]) >= -max_fill_drop
        )

    causal_beats = _beats(best_causal)
    b2_beats = _beats(comparisons["B2"]) if "B2" in comparisons else False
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
            f"{float(best_causal['relative_reduction_vs_A']):.1%} vs A with CI below 0 and "
            f"fill delta {float(best_causal['fill_delta_vs_A']):+.1%}; remaining gap to "
            f"O-Oracle is {gap_txt} (< {min_cost_reduction_pct:.1%}), so a simple forecast "
            "with waste-aware base-stock suffices."
        )
    elif not causal_beats and oracle_headroom is None:
        branch = "stop_rl_constrained"
        rationale = (
            f"Causal arm {best_causal_arm} does not clear the {min_cost_reduction_pct:.1%} "
            "CI-backed bar vs A and O-Oracle was not provided to verify remaining headroom."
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

    return {
        "branch": branch,
        "best_causal_arm": best_causal_arm,
        "baseline_cost_per_day": base.total_cost_per_day,
        "baseline_fill_rate": base.fill_rate,
        "min_cost_reduction_pct": min_cost_reduction_pct,
        "max_fill_drop": max_fill_drop,
        "oracle_headroom_pct": oracle_headroom,
        "residual_gap_pct": residual_gap,
        "causal_beats_A": causal_beats,
        "b2_beats_A": b2_beats,
        "comparisons": comparisons,
        "rationale": rationale,
    }
