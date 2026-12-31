"""Orthogonal 5-state ambiguity-aware replenishment decision engine (Phase 2).

Pure deterministic first-principles computation: zero runtime LLM calls, zero hardcoded fixture
answers, strict ``use_by`` immutability, and advisory-only outputs.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
from typing import TYPE_CHECKING, Any, Final

from synapse_replenishment.constraints import (
    check_physical_cycle_feasibility,
    enumerate_feasible_orders,
    is_feasible_order,
    nearest_feasible_order,
    wrap_guard_pack_aware,
)
from synapse_replenishment.contracts import (
    DEFAULT_POLICY_VERSION,
    OVERRIDE_REASON_CODES,
    SCHEMA_VERSION,
    AsOfSnapshot,
    ConstraintLever,
    DecisionRecord,
    DecisionStatus,
    FactorRegretShare,
    ModelWorld,
    ModelWorldSet,
    ReviewDisposition,
    VOIResult,
    compute_record_replay_hash,
    compute_replay_hash,
    decision_record_to_dict,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

__all__ = [
    "decide_batch",
    "decide_order",
]

_EPS: Final[float] = 1e-12
_MAX_EXACT_PATHS: Final[int] = 64
_LI_CHEN_PHANTOM_PRIOR: Final[float] = 0.10


@dataclasses.dataclass(frozen=True)
class _WorldEval:
    expected_cost: float
    fill_rate: float
    waste_cvar95: float
    waste_share_cvar95: float
    total_cvar95: float


def _normalize_pmf(pmf: Sequence[tuple[int, float]]) -> tuple[tuple[int, float], ...]:
    total = math.fsum(p for _, p in pmf)
    if total <= 0.0 or not math.isfinite(total):
        raise ValueError("PMF has non-positive or non-finite total probability")
    return tuple((int(d), float(p) / total) for d, p in pmf if p > 0.0)


def _normalize_world_probs(worlds: Sequence[ModelWorld]) -> list[float]:
    raw = [w.prob * w.weight_multiplier for w in worlds]
    total = math.fsum(raw)
    if total <= 0.0 or not math.isfinite(total):
        return [1.0 / len(worlds)] * len(worlds)
    return [r / total for r in raw]


def _discrete_cvar(outcomes: Sequence[tuple[float, float]], alpha: float) -> float:
    """Exact discrete Rockafellar-Uryasev CVaR_alpha over ``(loss, prob)`` pairs."""
    if not outcomes:
        return 0.0
    total_p = math.fsum(p for _, p in outcomes)
    if total_p <= 0.0:
        return 0.0
    tail_mass = max(_EPS, 1.0 - alpha)
    remaining = tail_mass
    weighted = 0.0
    for loss, prob in sorted(outcomes, key=lambda pair: pair[0], reverse=True):
        if remaining <= 0.0:
            break
        take = min(prob / total_p, remaining)
        weighted += take * loss
        remaining -= take
    return weighted / tail_mass


def _weighted_mean_demand(worlds: Sequence[ModelWorld], probs: Sequence[float]) -> float:
    total = 0.0
    for w, wp in zip(worlds, probs, strict=True):
        pmf = _normalize_pmf(w.demand_pmf)
        total += wp * math.fsum(d * p for d, p in pmf)
    return total


def _is_multi_period_world(snapshot: AsOfSnapshot, world: ModelWorld) -> bool:
    return (
        snapshot.shelf_life_days > 1
        or snapshot.lead_time_days > 0
        or snapshot.receipt_age_days > 0
        or bool(snapshot.batch_lots)
        or bool(snapshot.opening_age_vector)
        or bool(snapshot.pending_receipts)
        or world.opening_age_vector_override is not None
        or world.pending_receipts_override is not None
        or world.shelf_life_days_override is not None
    )


def _initial_age_vector(
    snapshot: AsOfSnapshot,
    world: ModelWorld,
    eff_shelf: int,
) -> tuple[list[int], int]:
    """Build opening age vector (slot k = k+1 days remaining) and pre-expired count."""
    expired_opening = 0
    if world.opening_age_vector_override is not None:
        vec = [0] * eff_shelf
        for idx, qty in enumerate(world.opening_age_vector_override):
            slot = min(idx, eff_shelf - 1)
            vec[slot] += max(0, int(qty))
        return vec, expired_opening

    if snapshot.batch_lots:
        vec = [0] * eff_shelf
        for lot in snapshot.batch_lots:
            if lot.qty <= 0:
                continue
            if lot.remaining_life_days <= 0:
                expired_opening += lot.qty
            else:
                slot = min(lot.remaining_life_days, eff_shelf) - 1
                vec[slot] += lot.qty
    elif snapshot.opening_age_vector:
        vec = [0] * eff_shelf
        for idx, qty in enumerate(snapshot.opening_age_vector):
            slot = min(idx, eff_shelf - 1)
            vec[slot] += max(0, int(qty))
    else:
        vec = [0] * eff_shelf
        vec[eff_shelf - 1] = max(0, snapshot.on_hand)

    if world.on_hand_override is not None:
        target = max(0, world.on_hand_override)
        current = sum(vec)
        if target < current:
            deficit = current - target
            for idx in range(eff_shelf):
                if deficit <= 0:
                    break
                take = min(vec[idx], deficit)
                vec[idx] -= take
                deficit -= take
        elif target > current:
            vec[eff_shelf - 1] += target - current
    return vec, expired_opening


def _build_demand_paths(
    pmf: Sequence[tuple[int, float]],
    horizon: int,
) -> list[tuple[tuple[int, ...], float]]:
    if horizon <= 1:
        return [((d,), p) for d, p in pmf]
    if len(pmf) == 1:
        d, p = pmf[0]
        return [((d,) * horizon, p)]
    if len(pmf) ** horizon <= _MAX_EXACT_PATHS:
        paths: list[tuple[tuple[int, ...], float]] = []
        for combo in itertools.product(pmf, repeat=horizon):
            demands = tuple(item[0] for item in combo)
            prob = 1.0
            for item in combo:
                prob *= item[1]
            if prob > 0.0:
                paths.append((demands, prob))
        return paths

    # Deterministic stratified fallback preserving marginal distribution per day without RNG.
    sorted_pmf = sorted(pmf, key=lambda pair: pair[0])
    cum = 0.0
    cdf: list[tuple[float, int]] = []
    for d, p in sorted_pmf:
        cum += p
        cdf.append((cum, d))

    def _inv_cdf(u: float) -> int:
        for threshold, d_val in cdf:
            if u <= threshold + _EPS:
                return d_val
        return cdf[-1][1]

    n_strata = 32
    out: list[tuple[tuple[int, ...], float]] = []
    w = 1.0 / n_strata
    for s in range(n_strata):
        seq: list[int] = []
        for day in range(horizon):
            # Golden-ratio low-discrepancy rotation across days.
            u = ((s + 0.5) / n_strata + day * 0.6180339887498949) % 1.0
            seq.append(_inv_cdf(u))
        out.append((tuple(seq), w))
    return out


def _evaluate_action_in_world(
    qty: int,
    snapshot: AsOfSnapshot,
    world: ModelWorld,
) -> _WorldEval:
    c_o = snapshot.cost_overage if world.cost_overage is None else world.cost_overage
    c_u = snapshot.cost_underage if world.cost_underage is None else world.cost_underage
    c_h = (
        snapshot.cost_holding_per_day
        if world.cost_holding_per_day is None
        else world.cost_holding_per_day
    )
    k_fix = (
        snapshot.fixed_order_cost if world.fixed_order_cost is None else world.fixed_order_cost
    )
    order_fix = k_fix if qty > 0 else 0.0
    pmf = _normalize_pmf(world.demand_pmf)
    mean_d = math.fsum(d * p for d, p in pmf)
    denom_d = max(1.0, mean_d)

    if not _is_multi_period_world(snapshot, world):
        on_hand = max(
            0,
            snapshot.on_hand if world.on_hand_override is None else world.on_hand_override,
        )
        stock = on_hand + qty
        cost_outcomes: list[tuple[float, float]] = []
        waste_outcomes: list[tuple[float, float]] = []
        waste_share_outcomes: list[tuple[float, float]] = []
        exp_sold = 0.0
        for d, p in pmf:
            sold = min(stock, d)
            waste = max(0, stock - d)
            lost = max(0, d - stock)
            held = float(stock) - 0.5 * float(sold)
            total_c = order_fix + c_o * waste + c_u * lost + c_h * held
            cost_outcomes.append((total_c, p))
            waste_outcomes.append((float(waste), p))
            waste_share_outcomes.append((float(waste) / denom_d, p))
            exp_sold += p * float(sold)
        exp_cost = math.fsum(c * p for c, p in cost_outcomes)
        total_cvar = _discrete_cvar(cost_outcomes, snapshot.cvar_alpha)
        waste_cvar = _discrete_cvar(waste_outcomes, snapshot.cvar_alpha)
        waste_share_cvar = _discrete_cvar(waste_share_outcomes, snapshot.cvar_alpha)
        effective_cost = exp_cost + snapshot.cvar_weight * total_cvar
        fill = exp_sold / mean_d if mean_d > 0.0 else 1.0
        return _WorldEval(
            expected_cost=effective_cost,
            fill_rate=fill,
            waste_cvar95=waste_cvar,
            waste_share_cvar95=waste_share_cvar,
            total_cvar95=total_cvar,
        )

    eff_shelf = max(
        1,
        snapshot.shelf_life_days
        if world.shelf_life_days_override is None
        else world.shelf_life_days_override,
    )
    eff_order_life = max(0, eff_shelf - snapshot.receipt_age_days)
    opening_vec, _ = _initial_age_vector(snapshot, world, eff_shelf)
    pending = (
        snapshot.pending_receipts
        if world.pending_receipts_override is None
        else world.pending_receipts_override
    )
    horizon = max(1, snapshot.lead_time_days + max(1, eff_order_life))
    for due, _ in pending:
        if due >= 0:
            horizon = max(horizon, due + max(1, eff_order_life))

    paths = _build_demand_paths(pmf, horizon)
    cost_outcomes_mp: list[tuple[float, float]] = []
    waste_outcomes_mp: list[tuple[float, float]] = []
    waste_share_outcomes_mp: list[tuple[float, float]] = []
    exp_sold_mp = 0.0
    exp_dem_mp = 0.0

    arrivals: dict[int, int] = {}
    for due, p_qty in pending:
        if due >= 0 and p_qty > 0:
            arrivals[due] = arrivals.get(due, 0) + p_qty
    if qty > 0:
        arrivals[snapshot.lead_time_days] = arrivals.get(snapshot.lead_time_days, 0) + qty

    for seq, path_p in paths:
        age = list(opening_vec)
        waste = 0
        lost = 0
        sold_total = 0
        dem_total = 0
        holding_sum = 0.0
        for day, d_t in enumerate(seq):
            incoming = arrivals.get(day, 0)
            if incoming > 0:
                if eff_order_life <= 0:
                    waste += incoming
                else:
                    slot = min(eff_order_life, eff_shelf) - 1
                    age[slot] += incoming
            dem_total += d_t
            rem_d = d_t
            sold_t = 0
            for idx in range(eff_shelf):
                if rem_d <= 0:
                    break
                take = min(age[idx], rem_d)
                age[idx] -= take
                rem_d -= take
                sold_t += take
            sold_total += sold_t
            lost += rem_d
            holding_sum += float(sum(age))
            waste += age[0]
            age = age[1:] + [0]

        path_cost = order_fix + c_o * waste + c_u * lost + c_h * holding_sum
        denom_path = max(1.0, float(dem_total))
        cost_outcomes_mp.append((path_cost, path_p))
        waste_outcomes_mp.append((float(waste), path_p))
        waste_share_outcomes_mp.append((float(waste) / denom_path, path_p))
        exp_sold_mp += path_p * float(sold_total)
        exp_dem_mp += path_p * float(dem_total)

    exp_cost_mp = math.fsum(c * p for c, p in cost_outcomes_mp)
    total_cvar_mp = _discrete_cvar(cost_outcomes_mp, snapshot.cvar_alpha)
    waste_cvar_mp = _discrete_cvar(waste_outcomes_mp, snapshot.cvar_alpha)
    waste_share_cvar_mp = _discrete_cvar(waste_share_outcomes_mp, snapshot.cvar_alpha)
    effective_cost_mp = exp_cost_mp + snapshot.cvar_weight * total_cvar_mp
    fill_mp = exp_sold_mp / exp_dem_mp if exp_dem_mp > 0.0 else 1.0
    return _WorldEval(
        expected_cost=effective_cost_mp,
        fill_rate=fill_mp,
        waste_cvar95=waste_cvar_mp,
        waste_share_cvar95=waste_share_cvar_mp,
        total_cvar95=total_cvar_mp,
    )


def _check_data_blocked(
    snapshot: AsOfSnapshot,
    world_set: ModelWorldSet,
) -> list[str]:
    reasons: list[str] = list(snapshot.data_quality_reasons)
    if not snapshot.data_quality_ok and not reasons:
        reasons.append("DATA_QUALITY_FLAG_FALSE")
    if snapshot.use_by_mutation_detected:
        reasons.append("USE_BY_MUTATION_FORBIDDEN")
    if not snapshot.conservation_ok:
        reasons.append("CONSERVATION_FAILURE")
    if snapshot.on_hand < 0:
        reasons.append("NEGATIVE_ON_HAND")
    if snapshot.case_pack < 1:
        reasons.append("INVALID_CASE_PACK")
    if snapshot.moq < 0:
        reasons.append("INVALID_MOQ")
    if snapshot.shelf_life_days < 1:
        reasons.append("INVALID_SHELF_LIFE_DAYS")
    if snapshot.receipt_age_days < 0:
        reasons.append("INVALID_RECEIPT_AGE_DAYS")
    if snapshot.lead_time_days < 0:
        reasons.append("INVALID_LEAD_TIME_DAYS")
    if snapshot.max_qty is not None and snapshot.max_qty < 0:
        reasons.append("INVALID_MAX_QTY")
    if snapshot.declared_x_max is None or snapshot.declared_x_max < 0:
        reasons.append("MISSING_DECLARED_X_MAX")
    if not snapshot.x_max_source or not snapshot.x_max_source.strip():
        reasons.append("MISSING_X_MAX_SOURCE")

    numeric_checks: tuple[tuple[str, float, bool], ...] = (
        ("COST_OVERAGE", snapshot.cost_overage, False),
        ("COST_UNDERAGE", snapshot.cost_underage, False),
        ("COST_HOLDING", snapshot.cost_holding_per_day, False),
        ("FIXED_ORDER_COST", snapshot.fixed_order_cost, False),
        ("CVAR_WEIGHT", snapshot.cvar_weight, False),
        ("EXPECTED_DAILY_DEMAND", snapshot.expected_daily_demand, False),
        ("ZERO_SALES_DEMAND_ACCUM", snapshot.zero_sales_demand_accum, False),
        ("STALE_TTL_HOURS", snapshot.stale_ttl_hours, False),
        ("LAST_EVENT_AGE_HOURS", snapshot.last_event_age_hours, False),
    )
    for label, val, allow_neg in numeric_checks:
        if not math.isfinite(val) or (not allow_neg and val < 0.0):
            reasons.append(f"INVALID_{label}")
    if not math.isfinite(snapshot.cvar_alpha) or not (0.0 < snapshot.cvar_alpha < 1.0):
        reasons.append("INVALID_CVAR_ALPHA")
    if (
        math.isfinite(snapshot.last_event_age_hours)
        and math.isfinite(snapshot.stale_ttl_hours)
        and snapshot.last_event_age_hours > snapshot.stale_ttl_hours
    ):
        reasons.append("STALE_SNAPSHOT_TTL_EXCEEDED")

    if world_set.declared_x_max is None and snapshot.declared_x_max is not None:
        reasons.append("MISSING_WORLDSET_DECLARED_X_MAX")
    reasons.extend(world_set.validate())
    return sorted(set(reasons))


def _derive_max_action_qty(
    snapshot: AsOfSnapshot,
    world_set: ModelWorldSet,
) -> int:
    if snapshot.max_qty is not None:
        return snapshot.max_qty
    max_world_d = max(
        (d for w in world_set.worlds for d, _ in w.demand_pmf),
        default=0,
    )
    declared_cap = world_set.declared_x_max or snapshot.declared_x_max or max_world_d
    eff_life = max(1, snapshot.shelf_life_days - snapshot.receipt_age_days)
    horizon_mult = max(1, snapshot.lead_time_days + eff_life)
    raw = max(
        snapshot.incumbent_qty,
        declared_cap * horizon_mult,
        max_world_d * horizon_mult,
        snapshot.moq,
        snapshot.case_pack,
    )
    pack = max(1, snapshot.case_pack)
    return int(((raw + pack - 1) // pack) * pack)


def _finite_or_none(value: Any) -> float | None:
    if value is None:
        return None
    fval = float(value)
    return fval if math.isfinite(fval) else None


def _extract_cycle_levers(
    snapshot: AsOfSnapshot,
    demand_per_day: float,
) -> tuple[bool, tuple[ConstraintLever, ...]]:
    """Compute orthogonal structural binding flag and counterfactual levers."""
    levers: list[ConstraintLever] = []
    binding = False

    if not snapshot.cutoff_open:
        binding = True
        levers.append(
            ConstraintLever(
                lever_type="cutoff_open",
                current_value=False,
                candidate_value=True,
                binding=True,
                note="Order cutoff is closed; reopening cutoff restores ordering capability.",
            )
        )
    if snapshot.open_slots_available <= 0:
        binding = True
        levers.append(
            ConstraintLever(
                lever_type="open_slot",
                current_value=snapshot.open_slots_available,
                candidate_value=1,
                binding=True,
                note="Zero open order slots available for this SKU.",
            )
        )

    if demand_per_day > 0.0 and snapshot.case_pack >= 1 and snapshot.shelf_life_days >= 1:
        feas = check_physical_cycle_feasibility(
            demand_per_day=demand_per_day,
            shelf_days=snapshot.shelf_life_days,
            case_pack=snapshot.case_pack,
            receipt_age_days=snapshot.receipt_age_days,
        )
        cur_waste_raw = float(feas["full_service_waste_per_day_floor"])
        cur_waste_json = _finite_or_none(cur_waste_raw)
        phys_binding = bool(feas["constraint_binding_flag"])
        if phys_binding:
            binding = True

        # Surface counterfactual smaller packs computed directly by constraints.py.
        for row in feas.get("candidate_pack_floors", ()):
            cand_pack = int(row["case_pack"])
            if cand_pack >= snapshot.case_pack:
                continue
            cand_waste_raw = float(row["full_service_waste_per_day_floor"])
            if cand_waste_raw + _EPS < cur_waste_raw:
                cand_waste_json = _finite_or_none(cand_waste_raw)
                red_json = (
                    cur_waste_json - cand_waste_json
                    if cur_waste_json is not None and cand_waste_json is not None
                    else None
                )
                levers.append(
                    ConstraintLever(
                        lever_type="case_pack",
                        current_value=snapshot.case_pack,
                        candidate_value=cand_pack,
                        waste_per_day_current=cur_waste_json,
                        waste_per_day_candidate=cand_waste_json,
                        waste_reduction_per_day=red_json,
                        binding=phys_binding,
                        note=(
                            f"Reducing supplier case pack from {snapshot.case_pack} to "
                            f"{cand_pack} lowers steady-state waste floor from "
                            f"{cur_waste_raw:.2f}/day to {cand_waste_raw:.2f}/day."
                        ),
                    )
                )

        if snapshot.receipt_age_days > 0:
            fresh_res = check_physical_cycle_feasibility(
                demand_per_day=demand_per_day,
                shelf_days=snapshot.shelf_life_days,
                case_pack=snapshot.case_pack,
                receipt_age_days=0,
            )
            fresh_waste_raw = float(fresh_res["full_service_waste_per_day_floor"])
            if fresh_waste_raw + _EPS < cur_waste_raw:
                fresh_waste_json = _finite_or_none(fresh_waste_raw)
                red_json = (
                    cur_waste_json - fresh_waste_json
                    if cur_waste_json is not None and fresh_waste_json is not None
                    else None
                )
                levers.append(
                    ConstraintLever(
                        lever_type="receipt_age_days",
                        current_value=snapshot.receipt_age_days,
                        candidate_value=0,
                        waste_per_day_current=cur_waste_json,
                        waste_per_day_candidate=fresh_waste_json,
                        waste_reduction_per_day=red_json,
                        binding=phys_binding,
                        note=(
                            "Fresher supplier delivery (receipt_age_days=0; never alter "
                            "existing lot use_by!) cuts steady-state waste floor from "
                            f"{cur_waste_raw:.2f}/day to {fresh_waste_raw:.2f}/day."
                        ),
                    )
                )

        min_shelf = feas.get("min_shelf_days_for_zero_waste")
        if phys_binding and min_shelf is not None and int(min_shelf) > snapshot.shelf_life_days:
            target_shelf = int(min_shelf)
            ext_res = check_physical_cycle_feasibility(
                demand_per_day=demand_per_day,
                shelf_days=target_shelf,
                case_pack=snapshot.case_pack,
                receipt_age_days=snapshot.receipt_age_days,
            )
            ext_waste_raw = float(ext_res["full_service_waste_per_day_floor"])
            if ext_waste_raw + _EPS < cur_waste_raw:
                ext_waste_json = _finite_or_none(ext_waste_raw)
                red_json = (
                    cur_waste_json - ext_waste_json
                    if cur_waste_json is not None and ext_waste_json is not None
                    else None
                )
                levers.append(
                    ConstraintLever(
                        lever_type="shelf_life_days",
                        current_value=snapshot.shelf_life_days,
                        candidate_value=target_shelf,
                        waste_per_day_current=cur_waste_json,
                        waste_per_day_candidate=ext_waste_json,
                        waste_reduction_per_day=red_json,
                        binding=True,
                        note=(
                            "Upstream cold-chain/freshness improvement only (existing lot "
                            "use_by dates are immutable food-safety floors)."
                        ),
                    )
                )

    return binding, tuple(levers)


def _compute_factor_regret_share(
    worlds: Sequence[ModelWorld],
    probs: Sequence[float],
    regret_at_ref: Mapping[str, float],
    delta_vs_inc_at_ref: Mapping[str, float] | None = None,
) -> tuple[FactorRegretShare, ...]:
    by_tag: dict[str, list[tuple[ModelWorld, float, float, float]]] = {}
    for w, wp in zip(worlds, probs, strict=True):
        d_val = 0.0 if delta_vs_inc_at_ref is None else delta_vs_inc_at_ref[w.world_id]
        by_tag.setdefault(w.factor_tag, []).append((w, wp, regret_at_ref[w.world_id], d_val))

    weighted_totals: dict[str, float] = {}
    for tag, rows in by_tag.items():
        weighted_totals[tag] = math.fsum(wp * reg for _, wp, reg, _ in rows)
    grand_total = math.fsum(weighted_totals.values())

    out: list[FactorRegretShare] = []
    for tag in sorted(by_tag):
        rows = by_tag[tag]
        regs = [r[2] for r in rows]
        deltas = [r[3] for r in rows]
        spread = max(regs) - min(regs)
        delta_spread = max(deltas) - min(deltas)
        worst = max(rows, key=lambda r: r[2])[0].world_id
        best = min(rows, key=lambda r: r[2])[0].world_id
        share = weighted_totals[tag] / grand_total if grand_total > _EPS else 0.0
        out.append(
            FactorRegretShare(
                factor_tag=tag,
                regret_spread=spread,
                share=share,
                worst_world_id=worst,
                best_world_id=best,
                cost_delta_spread_vs_incumbent=delta_spread,
            )
        )
    out.sort(
        key=lambda item: (
            -item.share,
            -item.cost_delta_spread_vs_incumbent,
            -item.regret_spread,
            item.factor_tag,
        )
    )
    return tuple(out)


def _channel_partition_key(channel: str, world: ModelWorld, snapshot: AsOfSnapshot) -> Any:
    if channel == "physical_count":
        oh = snapshot.on_hand if world.on_hand_override is None else world.on_hand_override
        return ("physical_count", oh)
    if channel == "batch_age_split":
        age_vec = (
            snapshot.opening_age_vector
            if world.opening_age_vector_override is None
            else world.opening_age_vector_override
        )
        return ("batch_age_split", age_vec)
    if channel == "stockout_flag_verify":
        return ("stockout_flag_verify", world.stockout_flag_valid)
    if channel == "supplier_dispatch_qty":
        pending = (
            snapshot.pending_receipts
            if world.pending_receipts_override is None
            else world.pending_receipts_override
        )
        return ("supplier_dispatch_qty", pending)
    if channel == "promo_flag":
        # Promo verification reveals ONLY explicit promo_active state, never hidden
        # right-censored demand tails of factor_tag="id" worlds.
        return ("promo_flag", world.promo_active)
    return (channel, world.world_id)


def _compute_voi_recommendations(
    snapshot: AsOfSnapshot,
    worlds: Sequence[ModelWorld],
    probs: Sequence[float],
    actions: Sequence[int],
    evals: Mapping[int, Mapping[str, _WorldEval]],
    min_cost_by_world: Mapping[str, float],
    mmr_qty: int,
    *,
    review_cost_per_flag: float,
    walk_cost_per_check: float,
    li_chen_threshold_demand: float,
    horizon_cycles: int,
) -> tuple[VOIResult, ...]:
    # Compute Bayes-optimal baseline action and minimax-regret baseline.
    def _bayes_cost(q: int) -> float:
        return math.fsum(
            wp * evals[q][w.world_id].expected_cost
            for w, wp in zip(worlds, probs, strict=True)
        )

    bayes_base_cost = min(_bayes_cost(q) for q in actions)
    max_regret_base = max(
        evals[mmr_qty][w.world_id].expected_cost - min_cost_by_world[w.world_id] for w in worlds
    )

    channels: tuple[tuple[str, float, tuple[str, ...]], ...] = (
        ("physical_count", walk_cost_per_check, ("ira",)),
        ("batch_age_split", review_cost_per_flag, ("age",)),
        ("stockout_flag_verify", review_cost_per_flag, ("so_flag",)),
        ("supplier_dispatch_qty", review_cost_per_flag, ("yield",)),
        ("promo_flag", review_cost_per_flag, ("stat", "id")),
    )

    results: list[VOIResult] = []
    for ch_name, c_meas, target_tags in channels:
        buckets: dict[Any, list[int]] = {}
        for idx, w in enumerate(worlds):
            key = _channel_partition_key(ch_name, w, snapshot)
            buckets.setdefault(key, []).append(idx)

        evsi_bayes = 0.0
        voi_mmr = 0.0
        if len(buckets) > 1:
            # Conditional Bayes optimization after observing channel bucket.
            post_bayes_cost = 0.0
            worst_post_regret = 0.0
            for indices in buckets.values():
                bucket_p = math.fsum(probs[i] for i in indices)
                if bucket_p <= 0.0:
                    continue
                best_bucket_bayes = min(
                    math.fsum(
                        probs[i] * evals[q][worlds[i].world_id].expected_cost for i in indices
                    )
                    for q in actions
                )
                post_bayes_cost += best_bucket_bayes
                best_bucket_regret = min(
                    max(
                        evals[q][worlds[i].world_id].expected_cost
                        - min_cost_by_world[worlds[i].world_id]
                        for i in indices
                    )
                    for q in actions
                )
                worst_post_regret = max(worst_post_regret, best_bucket_regret)
            evsi_bayes = max(0.0, bayes_base_cost - post_bayes_cost)
            voi_mmr = max(0.0, max_regret_base - worst_post_regret)
        elif any(w.factor_tag in target_tags for w in worlds):
            # Single bucket containing the target tag cannot split further unless Li-Chen fires.
            evsi_bayes = 0.0
            voi_mmr = 0.0

        voi_1day = evsi_bayes
        reason = "NO_INFORMATION_GAIN"
        if voi_1day > 0.0:
            reason = f"RESOLVES_{ch_name.upper()}_AMBIGUITY"
        elif voi_mmr > 0.0:
            voi_1day = voi_mmr
            reason = f"REDUCES_{ch_name.upper()}_MINIMAX_REGRET"

        # Patched Li-Chen (2021) physical audit trigger (phantom-stock check).
        if ch_name == "physical_count":
            if snapshot.intentional_zero_incumbent:
                if snapshot.zero_sales_demand_accum > li_chen_threshold_demand:
                    reason = "LI_CHEN_SKIPPED_INTENTIONAL_ZERO"
            elif snapshot.expired_to_zero:
                if snapshot.zero_sales_demand_accum > li_chen_threshold_demand:
                    reason = "LI_CHEN_SKIPPED_EXPIRED_TO_ZERO"
            elif (
                snapshot.on_hand > 0
                and snapshot.zero_sales_demand_accum > li_chen_threshold_demand
            ):
                p_zero_if_stocked = math.exp(-snapshot.zero_sales_demand_accum)
                p_phantom = _LI_CHEN_PHANTOM_PRIOR / (
                    _LI_CHEN_PHANTOM_PRIOR + (1.0 - _LI_CHEN_PHANTOM_PRIOR) * p_zero_if_stocked
                )
                demand_scale = (
                    snapshot.expected_daily_demand
                    if snapshot.expected_daily_demand > 0.0
                    else _weighted_mean_demand(worlds, probs)
                )
                exposure = min(float(snapshot.on_hand), max(1.0, demand_scale))
                li_chen_1day = p_phantom * exposure * snapshot.cost_underage
                if li_chen_1day > voi_1day:
                    voi_1day = li_chen_1day
                    evsi_bayes = max(evsi_bayes, li_chen_1day)
                reason = "LI_CHEN_AUDIT_TRIGGERED"

        voi_horizon = voi_1day * float(max(1, horizon_cycles))
        net_value = voi_horizon - c_meas
        triggered = voi_horizon > c_meas and not reason.startswith("LI_CHEN_SKIPPED_")
        if ch_name == "physical_count" and reason == "LI_CHEN_AUDIT_TRIGGERED" and not triggered:
            reason = "LI_CHEN_BELOW_WALK_COST"
        batch_key = f"{snapshot.aisle_group}:{ch_name}" if ch_name == "physical_count" else ch_name
        results.append(
            VOIResult(
                channel=ch_name,
                voi_1day=voi_1day,
                voi_horizon=voi_horizon,
                c_meas=c_meas,
                net_value=net_value,
                aisle_group=snapshot.aisle_group,
                triggered=triggered,
                reason=reason,
                evsi_bayes=evsi_bayes,
                voi_mmr=voi_mmr,
                batch_key=batch_key,
            )
        )

    results.sort(key=lambda r: (-int(r.triggered), -r.net_value, -r.voi_horizon, r.channel))
    return tuple(results)


def _perturb_worlds_for_x_max(
    worlds: Sequence[ModelWorld],
    declared_x_max: int,
    multiplier: float,
) -> list[ModelWorld]:
    perturbed: list[ModelWorld] = []
    target_cap = max(0, round(declared_x_max * multiplier))
    for w in worlds:
        if w.factor_tag not in {"id", "so_flag"}:
            perturbed.append(w)
            continue
        pmf = _normalize_pmf(w.demand_pmf)
        max_d = max(d for d, _ in pmf)
        if max_d < declared_x_max:
            perturbed.append(w)
            continue
        merged: dict[int, float] = {}
        min_d = min(d for d, _ in pmf)
        new_cap = max(min_d, target_cap)
        for d, p in pmf:
            key = new_cap if d == max_d else d
            merged[key] = merged.get(key, 0.0) + p
        new_pmf = tuple(sorted(merged.items()))
        perturbed.append(dataclasses.replace(w, demand_pmf=new_pmf))
    return perturbed


def _check_x_max_stability(
    candidate_qty: int,
    incumbent_qty: int,
    snapshot: AsOfSnapshot,
    worlds: Sequence[ModelWorld],
    declared_x_max: int,
    *,
    epsilon_min: float,
    x_max_multipliers: Sequence[float],
) -> tuple[bool, dict[str, Any]]:
    details: dict[str, Any] = {}
    stable = True
    for mult in x_max_multipliers:
        p_worlds = _perturb_worlds_for_x_max(worlds, declared_x_max, mult)
        deltas: dict[str, float] = {}
        for pw in p_worlds:
            c0 = _evaluate_action_in_world(incumbent_qty, snapshot, pw).expected_cost
            cq = _evaluate_action_in_world(candidate_qty, snapshot, pw).expected_cost
            deltas[pw.world_id] = c0 - cq
        worst_delta = min(deltas.values())
        ok = worst_delta > epsilon_min
        if not ok:
            stable = False
        details[f"{mult:g}x"] = {
            "multiplier": mult,
            "worst_case_improvement": worst_delta,
            "stable": ok,
            "deltas": deltas,
        }
    return stable, details


def _build_as_of_hash(snapshot: AsOfSnapshot, world_set: ModelWorldSet) -> str:
    return compute_replay_hash({"snapshot": snapshot, "world_set": world_set})


def _finalize_record(record: DecisionRecord) -> DecisionRecord:
    digest = compute_record_replay_hash(record)
    return dataclasses.replace(record, replay_hash=digest)


def decide_order(
    snapshot: AsOfSnapshot,
    worlds: ModelWorldSet,
    *,
    epsilon_min: float = 0.0,
    delta_fill: float = 0.01,
    delta_waste_cvar: float | None = None,
    review_budget_slots: int = 5,
    review_cost_per_flag: float = 2.50,
    walk_cost_per_check: float = 10.0,
    li_chen_threshold_demand: float = 6.0,
    cap_staleness_limit: int = 5,
    horizon_cycles: int = 7,
    x_max_multipliers: tuple[float, ...] = (0.8, 1.5),
    policy_version: str = DEFAULT_POLICY_VERSION,
) -> DecisionRecord:
    """Run the exact priority-ordered 5-state orthogonal replenishment decision engine.

    Priority order:
      1. ``DATA_BLOCKED`` — invalid/stale/corrupt/unbounded input; never auto-orders.
      2. ``INFEASIBLE_INCUMBENT`` — incumbent order ``Q_0`` violates pack/MOQ/cap/slot/cutoff;
         emits ``SAFETY_ESCALATE`` (``FORCE_REVIEW``) and minimax-cost feasible repair ``Q_rep``.
      3. ``SUPPORTED_PROPOSAL`` — feasible ``Q*`` beats ``Q_0`` by ``> epsilon_min`` in EVERY world,
         satisfies ``delta_fill`` (and ``delta_waste_cvar`` when explicitly provided), and survives
         ``x_max_multipliers`` sensitivity perturbation.
      4. ``NO_CHANGE_CONFIRMED`` — no feasible action beats ``Q_0`` by ``> epsilon_min`` in ANY
         world (suppresses review alert).
      5. ``AMBIGUOUS_REVIEW`` — computes minimax-regret ``Q_MMR``, safe-improvement interval
         ``S_strict``, factor regret attribution, horizon VOI + patched Li-Chen physical audit
         trigger, bounded test-stocking flag, and alert-fatigue disposition.

    Note: ``delta_waste_cvar`` defaults to ``None`` (reporting ``waste_cvar95_by_world`` without
    blocking strictly cost- and fill-dominant newsvendor moves such as increasing order quantity
    under ``c_u > c_o``). Pass a float (e.g. ``0.05``) to enforce a strict waste-share CVaR95
    non-inferiority guardrail across all worlds.
    """
    as_of_hash = _build_as_of_hash(snapshot, worlds)
    blocked_reasons = _check_data_blocked(snapshot, worlds)
    if blocked_reasons:
        return _finalize_record(
            DecisionRecord(
                sku_id=snapshot.sku_id,
                store_id=snapshot.store_id,
                item_name=snapshot.item_name or snapshot.sku_id,
                supplier_name=snapshot.supplier_name,
                as_of=snapshot.as_of,
                decision_status=DecisionStatus.DATA_BLOCKED,
                review_disposition=ReviewDisposition.SAFETY_ESCALATE,
                constraint_binding_flag=False,
                counterfactual_levers=(),
                proposed_qty=0,
                incumbent_qty=snapshot.incumbent_qty,
                case_pack=snapshot.case_pack,
                moq=snapshot.moq,
                max_qty=snapshot.max_qty,
                aisle_group=snapshot.aisle_group,
                x_max_source=worlds.x_max_source or snapshot.x_max_source,
                declared_x_max=worlds.declared_x_max or snapshot.declared_x_max,
                cost_by_world={},
                incumbent_cost_by_world={},
                delta_vs_incumbent_by_world={},
                worst_case_improvement=None,
                regret_by_world={},
                safe_interval=None,
                safe_action_set=(),
                mmr_qty=None,
                max_regret_at_mmr=None,
                fill_rate_by_world={},
                waste_cvar95_by_world={},
                factor_regret_share=(),
                voi_recommendations=(),
                strongest_counterexample=None,
                reason_codes=tuple(sorted(set(blocked_reasons + ["NEVER_AUTO_ORDER"]))),
                guard_projected_qty=None,
                guard_reasons=(),
                x_max_sensitivity={},
                test_stocking_recommended=False,
                test_stocking_note="",
                cap_staleness_logged=False,
                review_budget_rank=None,
                review_slot_allocated=False,
                override_slot_codes=OVERRIDE_REASON_CODES,
                as_of_hash=as_of_hash,
                replay_hash="",
                policy_version=policy_version,
                schema_version=SCHEMA_VERSION,
                metadata={"source_schema": snapshot.source_schema},
            )
        )

    world_list = list(worlds.worlds)
    world_probs = _normalize_world_probs(world_list)
    demand_rate = (
        snapshot.expected_daily_demand
        if snapshot.expected_daily_demand > 0.0
        else _weighted_mean_demand(world_list, world_probs)
    )
    constraint_binding, levers = _extract_cycle_levers(snapshot, demand_rate)
    declared_x_max = int(
        worlds.declared_x_max if worlds.declared_x_max is not None else snapshot.declared_x_max or 0
    )
    x_max_source = worlds.x_max_source or snapshot.x_max_source

    max_action_qty = _derive_max_action_qty(snapshot, worlds)
    raw_feasible = enumerate_feasible_orders(
        max_qty=max_action_qty,
        case_pack=snapshot.case_pack,
        moq=snapshot.moq,
        allow_zero=True,
    )
    feasible_actions = [
        q
        for q in raw_feasible
        if is_feasible_order(
            q,
            case_pack=snapshot.case_pack,
            moq=snapshot.moq,
            max_qty=snapshot.max_qty,
            open_slots_available=snapshot.open_slots_available,
            cutoff_open=snapshot.cutoff_open,
        )[0]
    ]
    if not feasible_actions:
        feasible_actions = [0]

    # Evaluate every feasible action (plus incumbent Q_0 even if infeasible) across all worlds.
    q0 = snapshot.incumbent_qty
    eval_actions = sorted(set(feasible_actions) | {q0})
    evals: dict[int, dict[str, _WorldEval]] = {}
    for q in eval_actions:
        if q < 0:
            evals[q] = {
                w.world_id: _evaluate_action_in_world(0, snapshot, w) for w in world_list
            }
        else:
            evals[q] = {
                w.world_id: _evaluate_action_in_world(q, snapshot, w) for w in world_list
            }

    min_cost_by_world = {
        w.world_id: min(evals[q][w.world_id].expected_cost for q in feasible_actions)
        for w in world_list
    }
    inc_cost_by_world = {w.world_id: evals[q0][w.world_id].expected_cost for w in world_list}

    # Precompute minimax-regret feasible action.
    def _max_regret(q: int) -> float:
        return max(
            evals[q][w.world_id].expected_cost - min_cost_by_world[w.world_id]
            for w in world_list
        )

    def _exp_regret(q: int) -> float:
        return math.fsum(
            wp * (evals[q][w.world_id].expected_cost - min_cost_by_world[w.world_id])
            for w, wp in zip(world_list, world_probs, strict=True)
        )

    mmr_qty = min(feasible_actions, key=lambda q: (_max_regret(q), _exp_regret(q), q))
    max_regret_at_mmr = _max_regret(mmr_qty)

    # Check Step 2: INFEASIBLE_INCUMBENT.
    inc_ok, inc_reasons = is_feasible_order(
        q0,
        case_pack=snapshot.case_pack,
        moq=snapshot.moq,
        max_qty=snapshot.max_qty,
        open_slots_available=snapshot.open_slots_available,
        cutoff_open=snapshot.cutoff_open,
    )
    if not inc_ok:
        q_rep = min(
            feasible_actions,
            key=lambda q: (
                max(evals[q][w.world_id].expected_cost for w in world_list),
                math.fsum(
                    wp * evals[q][w.world_id].expected_cost
                    for w, wp in zip(world_list, world_probs, strict=True)
                ),
                q,
            ),
        )
        guard_qty, guard_reasons = wrap_guard_pack_aware(
            q_rep,
            max(0, q0),
            case_pack=snapshot.case_pack,
            moq=snapshot.moq,
            max_qty=snapshot.max_qty,
            bypass_for_repair=True,
        )
        cost_w = {w.world_id: evals[q_rep][w.world_id].expected_cost for w in world_list}
        deltas_w = {
            w.world_id: inc_cost_by_world[w.world_id] - cost_w[w.world_id]
            for w in world_list
        }
        regrets_w = {
            w.world_id: cost_w[w.world_id] - min_cost_by_world[w.world_id]
            for w in world_list
        }
        fill_w = {w.world_id: evals[q_rep][w.world_id].fill_rate for w in world_list}
        waste_cvar_w = {w.world_id: evals[q_rep][w.world_id].waste_cvar95 for w in world_list}
        factor_shares = _compute_factor_regret_share(world_list, world_probs, regrets_w, deltas_w)
        vois = _compute_voi_recommendations(
            snapshot,
            world_list,
            world_probs,
            feasible_actions,
            evals,
            min_cost_by_world,
            mmr_qty,
            review_cost_per_flag=review_cost_per_flag,
            walk_cost_per_check=walk_cost_per_check,
            li_chen_threshold_demand=li_chen_threshold_demand,
            horizon_cycles=horizon_cycles,
        )
        nearest_hint = nearest_feasible_order(
            max(0, q0),
            max_qty=max_action_qty,
            case_pack=snapshot.case_pack,
            moq=snapshot.moq,
            allow_zero=True,
        )
        return _finalize_record(
            DecisionRecord(
                sku_id=snapshot.sku_id,
                store_id=snapshot.store_id,
                item_name=snapshot.item_name or snapshot.sku_id,
                supplier_name=snapshot.supplier_name,
                as_of=snapshot.as_of,
                decision_status=DecisionStatus.INFEASIBLE_INCUMBENT,
                review_disposition=ReviewDisposition.SAFETY_ESCALATE,
                constraint_binding_flag=constraint_binding,
                counterfactual_levers=levers,
                proposed_qty=q_rep,
                incumbent_qty=q0,
                case_pack=snapshot.case_pack,
                moq=snapshot.moq,
                max_qty=snapshot.max_qty,
                aisle_group=snapshot.aisle_group,
                x_max_source=x_max_source,
                declared_x_max=declared_x_max,
                cost_by_world=cost_w,
                incumbent_cost_by_world=inc_cost_by_world,
                delta_vs_incumbent_by_world=deltas_w,
                worst_case_improvement=min(deltas_w.values()),
                regret_by_world=regrets_w,
                safe_interval=None,
                safe_action_set=(),
                mmr_qty=mmr_qty,
                max_regret_at_mmr=max_regret_at_mmr,
                fill_rate_by_world=fill_w,
                waste_cvar95_by_world=waste_cvar_w,
                factor_regret_share=factor_shares,
                voi_recommendations=vois,
                strongest_counterexample=None,
                reason_codes=tuple(
                    sorted(set(["CONSTRAINT_REPAIR", "FORCE_REVIEW"] + list(inc_reasons)))
                ),
                guard_projected_qty=guard_qty,
                guard_reasons=tuple(guard_reasons),
                x_max_sensitivity={},
                test_stocking_recommended=False,
                test_stocking_note="",
                cap_staleness_logged=False,
                review_budget_rank=None,
                review_slot_allocated=False,
                override_slot_codes=OVERRIDE_REASON_CODES,
                as_of_hash=as_of_hash,
                replay_hash="",
                policy_version=policy_version,
                schema_version=SCHEMA_VERSION,
                metadata={
                    "nearest_feasible_to_incumbent": nearest_hint,
                    "source_schema": snapshot.source_schema,
                    "clearance_flag": snapshot.clearance_flag,
                },
            )
        )

    # Compute safe strict-improvement set S_strict over feasible actions.
    safe_actions: list[int] = []
    for q in feasible_actions:
        if q == q0:
            continue
        ok_all = True
        for w in world_list:
            ev_q = evals[q][w.world_id]
            ev_0 = evals[q0][w.world_id]
            if (ev_0.expected_cost - ev_q.expected_cost) <= epsilon_min + _EPS:
                ok_all = False
                break
            if ev_q.fill_rate + _EPS < ev_0.fill_rate - delta_fill:
                ok_all = False
                break
            if (
                delta_waste_cvar is not None
                and ev_q.waste_share_cvar95 > ev_0.waste_share_cvar95 + delta_waste_cvar + _EPS
            ):
                ok_all = False
                break
        if ok_all:
            safe_actions.append(q)

    safe_interval = (min(safe_actions), max(safe_actions)) if safe_actions else None
    max_any_improvement = max(
        inc_cost_by_world[w.world_id] - evals[q][w.world_id].expected_cost
        for q in feasible_actions
        for w in world_list
    )

    reason_codes: list[str] = []
    x_max_sens: dict[str, Any] = {}
    decision_status: DecisionStatus
    review_disposition: ReviewDisposition
    proposed_qty: int
    review_slot_allocated = False
    review_budget_rank: int | None = None
    cap_staleness_logged = False
    test_stocking_recommended = False
    test_stocking_note = ""
    test_stocking_qty: int | None = None

    vois = _compute_voi_recommendations(
        snapshot,
        world_list,
        world_probs,
        feasible_actions,
        evals,
        min_cost_by_world,
        mmr_qty,
        review_cost_per_flag=review_cost_per_flag,
        walk_cost_per_check=walk_cost_per_check,
        li_chen_threshold_demand=li_chen_threshold_demand,
        horizon_cycles=horizon_cycles,
    )

    # Step 4: SUPPORTED_PROPOSAL candidate check.
    if safe_actions:
        best_safe = max(
            safe_actions,
            key=lambda q: (
                min(
                    inc_cost_by_world[w.world_id] - evals[q][w.world_id].expected_cost
                    for w in world_list
                ),
                -_max_regret(q),
                -math.fsum(
                    wp * evals[q][w.world_id].expected_cost
                    for w, wp in zip(world_list, world_probs, strict=True)
                ),
                -q,
            ),
        )
        stable, x_max_sens = _check_x_max_stability(
            best_safe,
            q0,
            snapshot,
            world_list,
            declared_x_max,
            epsilon_min=epsilon_min,
            x_max_multipliers=x_max_multipliers,
        )
        if stable:
            decision_status = DecisionStatus.SUPPORTED_PROPOSAL
            review_disposition = ReviewDisposition.NOT_APPLICABLE
            proposed_qty = best_safe
            reason_codes.append("STRICT_ALL_WORLD_DOMINANCE")
        else:
            decision_status = DecisionStatus.AMBIGUOUS_REVIEW
            reason_codes.append("X_MAX_SENSITIVE")
            proposed_qty = (
                min(safe_actions, key=lambda q: (_max_regret(q), _exp_regret(q), q))
                if safe_actions
                else mmr_qty
            )
            review_disposition = ReviewDisposition.AUTO_SAFE_DEFER
    # Step 5: NO_CHANGE_CONFIRMED check.
    elif max_any_improvement <= epsilon_min + _EPS:
        decision_status = DecisionStatus.NO_CHANGE_CONFIRMED
        review_disposition = ReviewDisposition.NOT_APPLICABLE
        proposed_qty = q0
        reason_codes.append("INCUMBENT_PROVABLY_NEAR_OPTIMAL")
    # Step 6: AMBIGUOUS_REVIEW.
    else:
        decision_status = DecisionStatus.AMBIGUOUS_REVIEW
        reason_codes.append("SAFE_INTERVAL_EMPTY" if not safe_actions else "CROSS_WORLD_TRADEOFF")
        proposed_qty = mmr_qty
        review_disposition = ReviewDisposition.AUTO_SAFE_DEFER

    if decision_status == DecisionStatus.AMBIGUOUS_REVIEW:
        # Bounded rare test-stocking check (only when cap-censored, stale, and net-positive).
        max_world_opt_q = max(
            min(feasible_actions, key=lambda q: (evals[q][w.world_id].expected_cost, q))
            for w in world_list
        )
        best_id_voi = max(
            (v.voi_1day for v in vois if v.channel in {"promo_flag", "stockout_flag_verify"}),
            default=0.0,
        )
        one_cycle_spoilage = float(snapshot.case_pack) * snapshot.cost_overage
        multi_cycle_gain = best_id_voi * float(max(1, horizon_cycles))
        if (
            snapshot.censoring_cap is not None
            and snapshot.censoring_cap < max_world_opt_q
            and snapshot.cap_staleness_days >= cap_staleness_limit
            and multi_cycle_gain > one_cycle_spoilage
        ):
            raw_explore_qty = q0 + snapshot.case_pack
            explore_ok, _ = is_feasible_order(
                raw_explore_qty,
                case_pack=snapshot.case_pack,
                moq=snapshot.moq,
                max_qty=snapshot.max_qty,
                open_slots_available=snapshot.open_slots_available,
                cutoff_open=snapshot.cutoff_open,
            )
            if explore_ok:
                test_stocking_recommended = True
                test_stocking_qty = raw_explore_qty
                test_stocking_note = (
                    f"Bounded +1 pack exploration justified: cap={snapshot.censoring_cap} < "
                    f"q*={max_world_opt_q}, staleness={snapshot.cap_staleness_days}d >= "
                    f"{cap_staleness_limit}d, multi_cycle_gain={multi_cycle_gain:.2f} > "
                    f"spoilage={one_cycle_spoilage:.2f}; candidate qty={test_stocking_qty}."
                )
                reason_codes.append("BOUNDED_TEST_STOCKING_CANDIDATE")

        # Alert-fatigue budget routing.
        top_voi = max(vois, key=lambda v: (int(v.triggered), v.net_value, v.voi_horizon))
        if review_budget_slots > 0 and top_voi.triggered:
            review_disposition = ReviewDisposition.FLAG_HIGH_EVSI
            review_slot_allocated = True
            review_budget_rank = 1
            if "X_MAX_SENSITIVE" not in reason_codes:
                proposed_qty = mmr_qty
            reason_codes.append(f"TOP_VOI:{top_voi.channel}")
        else:
            review_disposition = ReviewDisposition.AUTO_SAFE_DEFER
            review_slot_allocated = False
            if safe_actions:
                proposed_qty = min(safe_actions, key=lambda q: (_max_regret(q), _exp_regret(q), q))
                reason_codes.append("DEFERRED_TO_SAFE_IMPROVEMENT")
            else:
                proposed_qty = q0
                reason_codes.append("DEFERRED_TO_INCUMBENT")
            if (
                snapshot.censoring_cap is not None
                and snapshot.cap_staleness_days >= cap_staleness_limit
            ):
                cap_staleness_logged = True
                reason_codes.append("CAP_STALENESS_LOGGED")

    if constraint_binding:
        reason_codes.append("CONSTRAINT_BINDING")

    guard_target = (
        test_stocking_qty
        if test_stocking_recommended and test_stocking_qty is not None and q0 == 0
        else proposed_qty
    )
    guard_qty, guard_reasons = wrap_guard_pack_aware(
        guard_target,
        q0,
        case_pack=snapshot.case_pack,
        moq=snapshot.moq,
        max_qty=snapshot.max_qty,
        bypass_for_exploration=test_stocking_recommended,
    )

    cost_by_world = {w.world_id: evals[proposed_qty][w.world_id].expected_cost for w in world_list}
    deltas = {
        w.world_id: inc_cost_by_world[w.world_id] - cost_by_world[w.world_id] for w in world_list
    }
    regrets = {
        w.world_id: cost_by_world[w.world_id] - min_cost_by_world[w.world_id] for w in world_list
    }
    fills = {w.world_id: evals[proposed_qty][w.world_id].fill_rate for w in world_list}
    waste_cvars = {w.world_id: evals[proposed_qty][w.world_id].waste_cvar95 for w in world_list}
    factor_shares = _compute_factor_regret_share(world_list, world_probs, regrets, deltas)

    # Strongest counterexample: world where proposed_qty performs worst vs incumbent.
    worst_world = min(
        world_list,
        key=lambda w: (deltas[w.world_id], -regrets[w.world_id], w.world_id),
    )
    strongest_counterexample: dict[str, Any] = {
        "world_id": worst_world.world_id,
        "factor_tag": worst_world.factor_tag,
        "incumbent_cost": inc_cost_by_world[worst_world.world_id],
        "proposed_cost": cost_by_world[worst_world.world_id],
        "delta_vs_incumbent": deltas[worst_world.world_id],
        "regret": regrets[worst_world.world_id],
        "description": worst_world.description,
    }

    return _finalize_record(
        DecisionRecord(
            sku_id=snapshot.sku_id,
            store_id=snapshot.store_id,
            item_name=snapshot.item_name or snapshot.sku_id,
            supplier_name=snapshot.supplier_name,
            as_of=snapshot.as_of,
            decision_status=decision_status,
            review_disposition=review_disposition,
            constraint_binding_flag=constraint_binding,
            counterfactual_levers=levers,
            proposed_qty=proposed_qty,
            incumbent_qty=q0,
            case_pack=snapshot.case_pack,
            moq=snapshot.moq,
            max_qty=snapshot.max_qty,
            aisle_group=snapshot.aisle_group,
            x_max_source=x_max_source,
            declared_x_max=declared_x_max,
            cost_by_world=cost_by_world,
            incumbent_cost_by_world=inc_cost_by_world,
            delta_vs_incumbent_by_world=deltas,
            worst_case_improvement=min(deltas.values()),
            regret_by_world=regrets,
            safe_interval=safe_interval,
            safe_action_set=tuple(safe_actions),
            mmr_qty=mmr_qty,
            max_regret_at_mmr=max_regret_at_mmr,
            fill_rate_by_world=fills,
            waste_cvar95_by_world=waste_cvars,
            factor_regret_share=factor_shares,
            voi_recommendations=vois,
            strongest_counterexample=strongest_counterexample,
            reason_codes=tuple(sorted(set(reason_codes))),
            guard_projected_qty=guard_qty,
            guard_reasons=tuple(guard_reasons),
            x_max_sensitivity=x_max_sens,
            test_stocking_recommended=test_stocking_recommended,
            test_stocking_note=test_stocking_note,
            test_stocking_qty=test_stocking_qty,
            cap_staleness_logged=cap_staleness_logged,
            review_budget_rank=review_budget_rank,
            review_slot_allocated=review_slot_allocated,
            override_slot_codes=OVERRIDE_REASON_CODES,
            as_of_hash=as_of_hash,
            replay_hash="",
            policy_version=policy_version,
            schema_version=SCHEMA_VERSION,
            metadata={
                "source_schema": snapshot.source_schema,
                "clearance_flag": snapshot.clearance_flag,
                "max_any_improvement": max_any_improvement,
                "horizon_cycles": horizon_cycles,
                "review_cost_per_flag": review_cost_per_flag,
                "walk_cost_per_check": walk_cost_per_check,
                "total_cvar95_by_world": {
                    w.world_id: evals[proposed_qty][w.world_id].total_cvar95 for w in world_list
                },
                "safe_defer_qty": (
                    min(safe_actions, key=lambda q: (_max_regret(q), _exp_regret(q), q))
                    if safe_actions
                    else q0
                ),
            },
        )
    )


def decide_batch(
    items: Sequence[tuple[AsOfSnapshot, ModelWorldSet]],
    *,
    daily_budget_minutes: float = 10.0,
    t_rev_seconds: float = 30.0,
    hourly_wage: float = 300.0,
    walk_cost_per_check: float = 10.0,
    epsilon_min: float = 0.0,
    delta_fill: float = 0.01,
    delta_waste_cvar: float | None = None,
    li_chen_threshold_demand: float = 6.0,
    cap_staleness_limit: int = 5,
    horizon_cycles: int = 7,
    x_max_multipliers: tuple[float, ...] = (0.8, 1.5),
    policy_version: str = DEFAULT_POLICY_VERSION,
) -> dict[str, Any]:
    """Run batch decisions under hard alert-fatigue budget ``K_max`` and aisle batching."""
    if t_rev_seconds <= 0.0 or not math.isfinite(t_rev_seconds):
        raise ValueError("t_rev_seconds must be positive and finite")
    if daily_budget_minutes < 0.0 or not math.isfinite(daily_budget_minutes):
        raise ValueError("daily_budget_minutes must be non-negative and finite")
    if hourly_wage < 0.0 or not math.isfinite(hourly_wage):
        raise ValueError("hourly_wage must be non-negative and finite")

    k_max = max(0, math.floor((daily_budget_minutes * 60.0) / t_rev_seconds))
    review_cost_per_flag = (t_rev_seconds / 3600.0) * hourly_wage

    initial_records: list[DecisionRecord] = []
    for snapshot, world_set in items:
        rec = decide_order(
            snapshot,
            world_set,
            epsilon_min=epsilon_min,
            delta_fill=delta_fill,
            delta_waste_cvar=delta_waste_cvar,
            review_budget_slots=1,
            review_cost_per_flag=review_cost_per_flag,
            walk_cost_per_check=walk_cost_per_check,
            li_chen_threshold_demand=li_chen_threshold_demand,
            cap_staleness_limit=cap_staleness_limit,
            horizon_cycles=horizon_cycles,
            x_max_multipliers=x_max_multipliers,
            policy_version=policy_version,
        )
        initial_records.append(rec)

    # Rank all AMBIGUOUS_REVIEW candidates eligible for FLAG_HIGH_EVSI.
    candidates: list[tuple[float, float, str, int]] = []
    for idx, rec in enumerate(initial_records):
        if rec.decision_status != DecisionStatus.AMBIGUOUS_REVIEW or not rec.voi_recommendations:
            continue
        top_voi = max(
            rec.voi_recommendations, key=lambda v: (int(v.triggered), v.net_value, v.voi_horizon)
        )
        if top_voi.triggered:
            candidates.append((top_voi.net_value, top_voi.voi_horizon, rec.sku_id, idx))

    candidates.sort(key=lambda row: (-row[0], -row[1], row[2]))
    allocated_ranks: dict[int, int] = {
        row[3]: rank for rank, row in enumerate(candidates[:k_max], start=1)
    }

    final_records: list[DecisionRecord] = []
    for idx, rec in enumerate(initial_records):
        if rec.decision_status != DecisionStatus.AMBIGUOUS_REVIEW:
            final_records.append(rec)
            continue
        if idx in allocated_ranks:
            updated = dataclasses.replace(
                rec,
                review_disposition=ReviewDisposition.FLAG_HIGH_EVSI,
                review_slot_allocated=True,
                review_budget_rank=allocated_ranks[idx],
            )
            final_records.append(_finalize_record(updated))
        else:
            safe_defer_qty = int(rec.metadata.get("safe_defer_qty", rec.incumbent_qty))
            snap = items[idx][0]
            reasons = list(rec.reason_codes)
            reasons = [r for r in reasons if not r.startswith("TOP_VOI:")]
            if "AUTO_SAFE_DEFER_BUDGET" not in reasons and idx in {c[3] for c in candidates}:
                reasons.append("AUTO_SAFE_DEFER_BUDGET")
            cap_stale = (
                snap.censoring_cap is not None and snap.cap_staleness_days >= cap_staleness_limit
            )
            if cap_stale and "CAP_STALENESS_LOGGED" not in reasons:
                reasons.append("CAP_STALENESS_LOGGED")
            updated = dataclasses.replace(
                rec,
                review_disposition=ReviewDisposition.AUTO_SAFE_DEFER,
                proposed_qty=safe_defer_qty,
                review_slot_allocated=False,
                review_budget_rank=None,
                cap_staleness_logged=cap_stale,
                reason_codes=tuple(sorted(set(reasons))),
            )
            final_records.append(_finalize_record(updated))

    # Aisle-batched physical-count grouping across all records with positive physical_count VOI.
    aisle_groups: dict[str, list[tuple[str, float, bool]]] = {}
    for rec in final_records:
        phys = next((v for v in rec.voi_recommendations if v.channel == "physical_count"), None)
        if phys is None or phys.voi_horizon <= 0.0:
            continue
        aisle_groups.setdefault(rec.aisle_group, []).append(
            (rec.sku_id, phys.voi_horizon, phys.triggered)
        )

    aisle_batches: dict[str, dict[str, Any]] = {}
    for aisle in sorted(aisle_groups):
        rows = sorted(aisle_groups[aisle], key=lambda item: (-item[1], item[0]))
        sum_voi = math.fsum(item[1] for item in rows)
        net_batch = sum_voi - walk_cost_per_check
        aisle_batches[aisle] = {
            "aisle_group": aisle,
            "sku_ids": [item[0] for item in rows],
            "individual_triggered_count": sum(1 for item in rows if item[2]),
            "sum_voi_horizon": sum_voi,
            "walk_cost_per_check": walk_cost_per_check,
            "batch_net_value": net_batch,
            "batch_triggered": net_batch > 0.0,
        }

    safety_escalate_count = sum(
        1 for r in final_records if r.review_disposition == ReviewDisposition.SAFETY_ESCALATE
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "policy_version": policy_version,
        "k_max": k_max,
        "safety_escalate_count": safety_escalate_count,
        "review_cost_per_flag": review_cost_per_flag,
        "daily_budget_minutes": daily_budget_minutes,
        "t_rev_seconds": t_rev_seconds,
        "hourly_wage": hourly_wage,
        "walk_cost_per_check": walk_cost_per_check,
        "records": final_records,
        "record_dicts": [decision_record_to_dict(r) for r in final_records],
        "aisle_batches": aisle_batches,
        "summary": {
            "total": len(final_records),
            "flagged_high_evsi": sum(
                1 for r in final_records if r.review_disposition == ReviewDisposition.FLAG_HIGH_EVSI
            ),
            "auto_safe_defer": sum(
                1
                for r in final_records
                if r.review_disposition == ReviewDisposition.AUTO_SAFE_DEFER
            ),
            "safety_escalate": safety_escalate_count,
            "not_applicable": sum(
                1 for r in final_records if r.review_disposition == ReviewDisposition.NOT_APPLICABLE
            ),
        },
    }
