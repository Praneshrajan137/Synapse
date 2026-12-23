"""Tests for Session 2 exact DP, learned policies, stress suite, and Decision Card."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np

from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.decision_card import (
    SAFE_HUMAN_FALLBACK,
    build_decision_card,
    write_decision_card,
)
from synapse_replenishment.env import V2Config, V2Policy, initial_stock_from_means, run_tape
from synapse_replenishment.exact_dp import DPProblemSpec, solve_exact_dp
from synapse_replenishment.forecast import LightGBMForecaster, SeasonalMeanBaseline
from synapse_replenishment.learned_policy import (
    DEFAULT_ALPHA_GRID,
    DeepStockResidualPolicy,
    ForecastStochasticOptPolicy,
    build_causal_hourly_by_decision,
    compute_counterfactual_action_costs,
    fit_overdispersion,
    make_residual_policy_from_checkpoint,
    quantile_ratios_from_bundle,
    save_checkpoint,
    train_residual_policy,
)
from synapse_replenishment.manifest import StoreAssumptions, SupplierSpec
from synapse_replenishment.policies import WasteAwareForecastPolicy, WasteAwareStaticPolicy
from synapse_replenishment.stress import STRESS_SCENARIOS, run_stress_suite
from synapse_replenishment.tape import ScenarioTape, build_store_tape, corrupt_after

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

_SUPPLIERS: tuple[SupplierSpec, ...] = (
    SupplierSpec("fresh_morning", (6,), 8),
    SupplierSpec("chilled_morning", (5,), 12),
    SupplierSpec("hub_twice", (6, 15), 4),
)


def _build_small_setup(
    case_pack: int = 1,
) -> tuple[
    ScenarioTape,
    ScenarioTape,
    ScenarioTape,
    np.ndarray,
    dict[int, np.ndarray],
    dict[int, np.ndarray],
    dict[int, np.ndarray],
    dict[str, np.ndarray],
    SeasonalMeanBaseline,
    StoreAssumptions,
]:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=2,
        series_per_store=4,
        total_days=72,
        seed=31,
        train_days=44,
        fit_start_day=14,
        val_days=14,
    )
    rec = recover_demand(cohort, "exposure_profile", seed=31)
    splits = cohort.splits
    baseline = SeasonalMeanBaseline.fit(cohort)
    fast_lgb = {
        "num_leaves": 15,
        "min_data_in_leaf": 10,
        "learning_rate": 0.1,
        "n_estimators": 15,
        "early_stopping_rounds": 8,
        "num_threads": 1,
        "deterministic": True,
        "verbose": -1,
    }
    m1 = LightGBMForecaster.fit(
        cohort, baseline, "history_only", horizon_days=1, seed=31, lgb_params=fast_lgb
    )
    m2 = LightGBMForecaster.fit(
        cohort, baseline, "history_only", horizon_days=2, seed=31, lgb_params=fast_lgb
    )
    b1 = m1.predict_daily_matrix(cohort)
    b2 = m2.predict_daily_matrix(cohort)
    q_ratios = quantile_ratios_from_bundle(b2, keys=("q30", "q50", "q90"))
    assumptions = StoreAssumptions(
        suppliers=_SUPPLIERS,
        shelf_life_hours_grid=(17, 34, 51, 85, 119),
        case_pack=case_pack,
    )
    train_tape = build_store_tape(
        cohort,
        rec,
        assumptions,
        start_day=0,
        end_day=splits.val_start,
        covariate_mode="history_only",
        seed=31,
        name="tr",
    )
    val_tape = build_store_tape(
        cohort,
        rec,
        assumptions,
        start_day=splits.val_start,
        end_day=splits.eval_start,
        covariate_mode="history_only",
        seed=31,
        name="va",
    )
    eval_tape = build_store_tape(
        cohort,
        rec,
        assumptions,
        start_day=splits.eval_start,
        end_day=splits.total_days,
        covariate_mode="history_only",
        seed=31,
        name="ev",
    )
    init = initial_stock_from_means(
        eval_tape.suppliers, eval_tape.item_supplier, baseline.mean_table_168
    )
    tr_dec = build_causal_hourly_by_decision(
        bundle_gap1=b1,
        bundle_gap2=b2,
        tail_mean_168=baseline.mean_table_168,
        suppliers=_SUPPLIERS,
        start_day=0,
        end_day=splits.val_start,
        day_of_week_start=int(cohort.dow[0]),
    )
    va_dec = build_causal_hourly_by_decision(
        bundle_gap1=b1,
        bundle_gap2=b2,
        tail_mean_168=baseline.mean_table_168,
        suppliers=_SUPPLIERS,
        start_day=splits.val_start,
        end_day=splits.eval_start,
        day_of_week_start=int(cohort.dow[splits.val_start]),
    )
    ev_dec = build_causal_hourly_by_decision(
        bundle_gap1=b1,
        bundle_gap2=b2,
        tail_mean_168=baseline.mean_table_168,
        suppliers=_SUPPLIERS,
        start_day=splits.eval_start,
        end_day=splits.total_days,
        day_of_week_start=int(cohort.dow[splits.eval_start]),
    )
    return (
        train_tape,
        val_tape,
        eval_tape,
        init,
        tr_dec,
        va_dec,
        ev_dec,
        q_ratios,
        baseline,
        assumptions,
    )


def test_exact_dp_dominates_i2_with_tiny_truncation() -> None:
    spec = DPProblemSpec(
        name="test_m2_L1_mu3",
        shelf_life_days=2,
        lead_time_days=1,
        mean_demand_per_day=3.0,
        overdispersion=0.15,
        case_pack=1,
        max_stock=14,
    )
    res = solve_exact_dp(spec)
    assert res.exact_cost_per_day <= res.i2_cost_per_day + 1e-9
    assert res.truncation_tail_prob < 1e-4
    assert res.state_count > 0
    assert res.bellman_residual < 1e-6


def test_learned_policy_null_parity_checkpoint_leakage_and_bopt_fallback(
    tmp_path: Path,
) -> None:
    train_tape, val_tape, eval_tape, init, tr_dec, va_dec, ev_dec, q_ratios, _base, _assump = (
        _build_small_setup(case_pack=6)
    )
    n_items = eval_tape.demand.shape[1]
    k_b1 = np.ones(n_items, dtype=np.float64)
    cfg = V2Config(enforce_case_pack=True, record_decisions=True)

    # 1. C-Null reproduces B1 bit-for-bit.
    pol_b1 = WasteAwareForecastPolicy(
        eval_tape.suppliers, eval_tape.item_supplier, hourly_by_decision=ev_dec, factors=k_b1
    )
    pol_null = DeepStockResidualPolicy(
        eval_tape.suppliers,
        eval_tape.item_supplier,
        eval_tape.shelf_life_hours,
        alpha_grid=DEFAULT_ALPHA_GRID,
        factors=k_b1,
        hourly_by_decision=ev_dec,
        quantile_ratios=q_ratios,
        covariate_mode="history_only",
        force_null=True,
    )
    out_b1 = run_tape(eval_tape, pol_b1, measured_start_hour=0, initial_on_hand=init, config=cfg)
    out_null = run_tape(
        eval_tape, pol_null, measured_start_hour=0, initial_on_hand=init, config=cfg
    )
    assert out_b1.decisions == out_null.decisions

    # 2. Zero train rollout spillover + invariance to corrupting demand past train_end_hour.
    train_end_h = train_tape.demand.shape[0]
    rollout_h = 72
    fit_start_h = 28 * 24
    ds_clean = compute_counterfactual_action_costs(
        train_tape,
        initial_on_hand=init,
        fit_start_hour=fit_start_h,
        train_end_hour=train_end_h,
        rollout_hours=rollout_h,
        b1_factors=k_b1,
        hourly_by_decision=tr_dec,
        quantile_ratios=q_ratios,
        enforce_case_pack=True,
    )
    assert int(ds_clean.decision_hours.max()) + rollout_h <= train_end_h

    # Corrupt after a cut inside train window and ensure shorter train_end_hour matches.
    short_end_h = fit_start_h + 120
    corrupt_tape = corrupt_after(train_tape, cutoff_hour=short_end_h, seed=99)
    ds_a = compute_counterfactual_action_costs(
        train_tape,
        initial_on_hand=init,
        fit_start_hour=fit_start_h,
        train_end_hour=short_end_h,
        rollout_hours=rollout_h,
        b1_factors=k_b1,
        hourly_by_decision=tr_dec,
        quantile_ratios=q_ratios,
        enforce_case_pack=True,
    )
    ds_b = compute_counterfactual_action_costs(
        corrupt_tape,
        initial_on_hand=init,
        fit_start_hour=fit_start_h,
        train_end_hour=short_end_h,
        rollout_hours=rollout_h,
        b1_factors=k_b1,
        hourly_by_decision=tr_dec,
        quantile_ratios=q_ratios,
        enforce_case_pack=True,
    )
    np.testing.assert_array_equal(ds_a.costs, ds_b.costs)

    # 3. Train & verify checkpoint reload bit-for-bit equality.
    trained = train_residual_policy(
        ds_clean,
        val_tape=val_tape,
        val_initial_on_hand=init,
        val_measured_start_hour=0,
        b1_factors=k_b1,
        val_hourly_by_decision=va_dec,
        quantile_ratios=q_ratios,
        seed=101,
        reg_lambdas=(0.1,),
        epochs=6,
        eval_every=3,
        enforce_case_pack=True,
    )
    ckpt_path = tmp_path / "c_res.json"
    sha = save_checkpoint(
        ckpt_path,
        trained.net,
        feat_mean=trained.feat_mean,
        feat_std=trained.feat_std,
        alpha_grid=trained.alpha_grid,
        feature_names=trained.feature_names,
        covariate_mode=trained.covariate_mode,
    )
    assert len(sha) == 64
    pol_mem = DeepStockResidualPolicy(
        eval_tape.suppliers,
        eval_tape.item_supplier,
        eval_tape.shelf_life_hours,
        net=trained.net,
        feat_mean=trained.feat_mean,
        feat_std=trained.feat_std,
        alpha_grid=trained.alpha_grid,
        factors=k_b1,
        hourly_by_decision=ev_dec,
        quantile_ratios=q_ratios,
        covariate_mode=trained.covariate_mode,
    )
    pol_rel = make_residual_policy_from_checkpoint(
        ckpt_path,
        suppliers=eval_tape.suppliers,
        item_supplier=eval_tape.item_supplier,
        shelf_life_hours=eval_tape.shelf_life_hours,
        factors=k_b1,
        hourly_by_decision=ev_dec,
        quantile_ratios=q_ratios,
    )
    out_mem = run_tape(eval_tape, pol_mem, measured_start_hour=0, initial_on_hand=init, config=cfg)
    out_rel = run_tape(eval_tape, pol_rel, measured_start_hour=0, initial_on_hand=init, config=cfg)
    assert out_mem.decisions == out_rel.decisions

    # 4. B-Opt feasibility + data_quality_ok=False fallback.
    obs_val = val_tape.demand.reshape(-1, 24, n_items).sum(axis=1).T.astype(np.float64)
    phi = fit_overdispersion(
        obs_val, np.maximum(obs_val, 1.0), shelf_life_hours=eval_tape.shelf_life_hours
    )
    dq_bad = np.ones_like(eval_tape.data_quality_ok)
    dq_bad[:, 0] = False
    tape_bad_dq = ScenarioTape(
        name=eval_tape.name,
        demand=eval_tape.demand,
        shelf_life_hours=eval_tape.shelf_life_hours,
        suppliers=eval_tape.suppliers,
        item_supplier=eval_tape.item_supplier,
        case_pack=eval_tape.case_pack,
        item_names=eval_tape.item_names,
        store_ids=eval_tape.store_ids,
        prices=eval_tape.prices,
        arrival_override=eval_tape.arrival_override,
        data_quality_ok=dq_bad,
        day_of_week_start=eval_tape.day_of_week_start,
        known_dow=eval_tape.known_dow,
        known_holiday=eval_tape.known_holiday,
        known_discount=eval_tape.known_discount,
        known_activity=eval_tape.known_activity,
        censoring_mode=eval_tape.censoring_mode,
        covariate_mode=eval_tape.covariate_mode,
    )
    pol_bopt = ForecastStochasticOptPolicy(
        tape_bad_dq.suppliers,
        tape_bad_dq.item_supplier,
        tape_bad_dq.shelf_life_hours,
        overdispersion=phi,
        hourly_by_decision=ev_dec,
        n_samples=8,
        max_candidates=7,
    )
    out_bopt = run_tape(
        tape_bad_dq, pol_bopt, measured_start_hour=0, initial_on_hand=init, config=cfg
    )
    assert out_bopt.conserved is True
    item0 = [d for d in out_bopt.decisions if d.item_index == 0]
    assert len(item0) > 0
    assert all(d.used_fallback and d.projected_order == 0 for d in item0)
    # Assert non-negative pack-multiple feasible orders across B-Opt decisions.
    assert all(d.projected_order >= 0 and d.projected_order % 6 == 0 for d in out_bopt.decisions)


def test_stress_suite_and_decision_card(tmp_path: Path) -> None:
    _, _, eval_tape, init, _, _, ev_dec, _, baseline, assumptions = _build_small_setup(case_pack=1)
    n_items = eval_tape.demand.shape[1]
    k_one = np.ones(n_items, dtype=np.float64)
    factories: dict[str, Callable[[], V2Policy]] = {
        "A": lambda: WasteAwareStaticPolicy(
            eval_tape.suppliers, eval_tape.item_supplier, baseline.mean_table_168, k_one
        ),
        "B1": lambda: WasteAwareForecastPolicy(
            eval_tape.suppliers,
            eval_tape.item_supplier,
            hourly_by_decision=ev_dec,
            factors=k_one,
        ),
    }
    results = run_stress_suite(
        eval_tape,
        init,
        factories,
        measured_start_hour=0,
        expected_daily_rate=baseline.daily_rate,
        reference_arm="A",
    )
    seen_scenarios = {r.scenario for r in results}
    assert seen_scenarios == set(STRESS_SCENARIOS)
    for sc in STRESS_SCENARIOS:
        sc_rows = [r for r in results if r.scenario == sc]
        assert len({r.demand_digest for r in sc_rows}) == 1
        assert all(r.conserved and r.constraint_violations == 0 for r in sc_rows)
    missing_rows = [r for r in results if r.scenario == "missing_stock_flag"]
    assert all(r.fallback_count > 0 for r in missing_rows)

    base_waste = next(r.waste_share for r in results if r.scenario == "baseline" and r.arm == "A")
    nf_waste = next(
        r.waste_share for r in results if r.scenario == "non_fifo_50pct" and r.arm == "A"
    )
    assert nf_waste >= base_waste

    # Decision Card round-trip and required safety text.
    out_a = run_tape(eval_tape, factories["A"](), measured_start_hour=0, initial_on_hand=init)
    out_b1 = run_tape(eval_tape, factories["B1"](), measured_start_hour=0, initial_on_hand=init)
    card = build_decision_card(
        {"A": list(out_a.decisions), "B1": list(out_b1.decisions)},
        assumptions,
        tape=eval_tape,
        expected_daily_rate=baseline.daily_rate,
    )
    json_path, md_path = write_decision_card(card, tmp_path)
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["explanation"]["safe_human_fallback"] == SAFE_HUMAN_FALLBACK
    md_text = md_path.read_text(encoding="utf-8")
    assert SAFE_HUMAN_FALLBACK in md_text
    assert "Missing" in md_text or "missing" in md_text
