"""Tests for Session 2 exact DP, learned policies, stress suite, and Decision Card."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pytest
import yaml

from synapse_kernel.release.objective import PRIMARY
from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.decision_card import (
    SAFE_HUMAN_FALLBACK,
    build_decision_card,
    render_decision_card_markdown,
    write_decision_card,
)
from synapse_replenishment.env import (
    OPEN_ORDER_SLOTS,
    DecisionRecord,
    V2Config,
    V2Observation,
    V2Policy,
    initial_stock_from_means,
    run_tape,
)
from synapse_replenishment.exact_dp import DPProblemSpec, solve_exact_dp
from synapse_replenishment.forecast import LightGBMForecaster, SeasonalMeanBaseline
from synapse_replenishment.learned_policy import (
    DEFAULT_ALPHA_GRID,
    DeepStockResidualPolicy,
    ForecastStochasticOptPolicy,
    _analytic_single_period_costs,
    _discrete_nb_pmf,
    _sample_daily_gamma_multipliers,
    _stratified_gamma_multipliers,
    build_causal_hourly_by_decision,
    compute_counterfactual_action_costs,
    estimate_daily_ar1_rho,
    fit_overdispersion,
    make_residual_policy_from_checkpoint,
    quantile_ratios_from_bundle,
    save_checkpoint,
    train_residual_policy,
)
from synapse_replenishment.manifest import StoreAssumptions, SupplierSpec, load_config
from synapse_replenishment.policies import WasteAwareForecastPolicy, WasteAwareStaticPolicy
from synapse_replenishment.run import _get_peak_rss_mb
from synapse_replenishment.stress import STRESS_SCENARIOS, run_stress_suite
from synapse_replenishment.tape import ScenarioTape, build_store_tape, corrupt_after

if TYPE_CHECKING:
    from collections.abc import Callable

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
        shelf_life_hours=train_tape.shelf_life_hours,
    )
    va_dec = build_causal_hourly_by_decision(
        bundle_gap1=b1,
        bundle_gap2=b2,
        tail_mean_168=baseline.mean_table_168,
        suppliers=_SUPPLIERS,
        start_day=splits.val_start,
        end_day=splits.eval_start,
        day_of_week_start=int(cohort.dow[splits.val_start]),
        shelf_life_hours=val_tape.shelf_life_hours,
    )
    ev_dec = build_causal_hourly_by_decision(
        bundle_gap1=b1,
        bundle_gap2=b2,
        tail_mean_168=baseline.mean_table_168,
        suppliers=_SUPPLIERS,
        start_day=splits.eval_start,
        end_day=splits.total_days,
        day_of_week_start=int(cohort.dow[splits.eval_start]),
        shelf_life_hours=eval_tape.shelf_life_hours,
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
    # Truncated rollout (< max_lead + max_shelf + 24) must raise unless explicitly allowed.
    with pytest.raises(ValueError, match="rollout_hours"):
        compute_counterfactual_action_costs(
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
    ds_clean = compute_counterfactual_action_costs(
        train_tape,
        initial_on_hand=init,
        fit_start_hour=fit_start_h,
        train_end_hour=train_end_h,
        rollout_hours=rollout_h,
        allow_truncated_rollout=True,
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
        allow_truncated_rollout=True,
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
        allow_truncated_rollout=True,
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


def test_peak_rss_mb_positive() -> None:
    rss_mb = _get_peak_rss_mb()
    assert rss_mb > 0.0, f"expected positive peak RSS in MiB, got {rss_mb}"


def test_decision_card_v2_per_arm_states() -> None:
    assumptions = StoreAssumptions(
        suppliers=(_SUPPLIERS[1],),
        shelf_life_hours_grid=(119,),
        case_pack=6,
    )
    decisions = {
        "A": [
            DecisionRecord(
                hour=521,
                item_index=0,
                on_hand=12,
                on_order=0,
                oldest_hours_to_expiry=107,
                raw_order=33,
                projected_order=36,
                used_fallback=False,
                forecast_mu=19.65,
                forecast_q=19.65,
                expected_outdating=0.0,
            )
        ],
        "B1": [
            DecisionRecord(
                hour=521,
                item_index=0,
                on_hand=48,
                on_order=6,
                oldest_hours_to_expiry=95,
                raw_order=0,
                projected_order=0,
                used_fallback=False,
                forecast_mu=24.12,
                forecast_q=24.12,
                expected_outdating=0.0,
            )
        ],
        "B-Opt": [
            DecisionRecord(
                hour=521,
                item_index=0,
                on_hand=24,
                on_order=0,
                oldest_hours_to_expiry=83,
                raw_order=24,
                projected_order=24,
                used_fallback=False,
                forecast_mu=24.12,
                forecast_q=24.12,
                expected_outdating=0.0,
            )
        ],
        "C-Residual": [
            DecisionRecord(
                hour=521,
                item_index=0,
                on_hand=54,
                on_order=0,
                oldest_hours_to_expiry=71,
                raw_order=0,
                projected_order=0,
                used_fallback=False,
                forecast_mu=24.12,
                forecast_q=24.12,
                expected_outdating=0.0,
            )
        ],
    }
    card = build_decision_card(decisions, assumptions, item_index=0, hour=521)
    assert card["schema_version"] == "synapse.replenishment.decision_card.v2"
    assert card["current_state"]["reference_arm"] == "A"
    assert card["current_state"]["states_differ_across_arms"] is True
    by_arm = {row["arm"]: row for row in card["comparison"]}
    assert by_arm["A"]["on_hand"] == 12
    assert by_arm["B1"]["on_hand"] == 48
    assert by_arm["B1"]["on_order"] == 6
    assert by_arm["C-Residual"]["oldest_hours_to_expiry"] == 71
    md = render_decision_card_markdown(card)
    assert "reference arm: `A`" in md
    assert "Simulated inventory trajectories differ across arms" in md
    assert "| Arm | on_hand | on_order | oldest_hte |" in md


def test_bopt_analytic_matches_exact_newsvendor() -> None:
    mu = 6.0
    phi = 0.25
    sl_h = 17
    # Real Freeze W supplier: chilled_morning delivers at 05:00 with 12h lead time (cutoff 17:00).
    # With shelf_life=17h and existing stock expiring at hte=10h <= 12h, the order placed at 17:00
    # arrives at h=12 to an empty shelf and expires at h=29 before the next delivery at h=36.
    spec = SupplierSpec("chilled_morning", (5,), 12)
    obs = V2Observation(
        hour_of_day=17,
        day_of_week=0,
        deciding=np.array([True]),
        sales=np.zeros((0, 1), dtype=np.int64),
        receipts=np.zeros((0, 1), dtype=np.int64),
        on_hand=np.array([[3, 0]], dtype=np.int64),
        hours_to_expiry=np.array([[10, -1]], dtype=np.int64),
        open_qty=np.zeros((1, OPEN_ORDER_SLOTS), dtype=np.int64),
        open_age_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        landed_lead_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        case_pack=np.array([1], dtype=np.int64),
        data_quality_ok=np.array([True]),
    )
    # Short forecast window (< 77h) must raise instead of silently clamping to zero demand.
    hf_short = np.full((72, 1), mu / float(sl_h), dtype=np.float64)
    pol_short = ForecastStochasticOptPolicy(
        (spec,),
        np.array([0], dtype=np.int64),
        np.array([sl_h], dtype=np.int64),
        overdispersion=phi,
        hourly_forecast=hf_short,
        weights=PRIMARY,
        continuation_factors=1.0,
        n_samples=64,
        max_candidates=15,
        use_analytic=True,
    )
    pol_short.start(1)
    with pytest.raises(ValueError, match="forecast horizon too short"):
        pol_short.decide(obs)

    hf = np.full((96, 1), mu / float(sl_h), dtype=np.float64)
    pol = ForecastStochasticOptPolicy(
        (spec,),
        np.array([0], dtype=np.int64),
        np.array([sl_h], dtype=np.int64),
        overdispersion=phi,
        hourly_forecast=hf,
        weights=PRIMARY,
        continuation_factors=1.0,
        n_samples=64,
        max_candidates=15,
        use_analytic=True,
    )
    pol.start(1)
    q = int(pol.decide(obs)[0])
    assert pol.analytic_evals == 1
    assert pol.crn_evals == 0

    # Independent brute-force check over discrete NB PMF (tail folded into end bin).
    pmf = _discrete_nb_pmf(mu, phi)
    d_vals = np.arange(pmf.shape[0], dtype=np.float64)
    e_d = float(np.dot(d_vals, pmf))
    cands = np.arange(0, 20, dtype=np.int64)
    direct = _analytic_single_period_costs(
        candidates=cands,
        mu_life=mu,
        phi=phi,
        shelf_life=sl_h,
        init_stock_at_arrival=0,
        price=1.0,
        weights=PRIMARY,
    )
    # Also verify direct formula matches manual loop at q=5 (exact stockout-time holding).
    sold_5 = np.minimum(5.0, d_vals)
    e_sold_5 = float(np.dot(sold_5, pmf))
    e_lost_5 = (e_d - e_sold_5) + max(0.0, mu - e_d)
    e_waste_5 = 5.0 - e_sold_5
    hold2_5 = np.where(
        d_vals <= 5.0,
        (2.0 * 5.0 - d_vals) * float(sl_h),
        (25.0 / np.maximum(d_vals, 1.0)) * float(sl_h),
    )
    e_hold2_5 = float(np.dot(hold2_5, pmf))
    manual_5 = (
        PRIMARY.lost_sale * e_lost_5
        + PRIMARY.waste * e_waste_5
        + PRIMARY.holding_per_h2 * e_hold2_5
    )
    assert np.isclose(direct[5], manual_5, atol=1e-12)
    assert q == int(cands[int(np.argmin(direct))])


def test_bopt_independent_vs_shared_variance_mechanism() -> None:
    phi = 0.25
    n_days = 6
    n_samples = 512
    gamma_mult = _stratified_gamma_multipliers(phi, n_samples)

    ind = _sample_daily_gamma_multipliers(
        rng=np.random.default_rng(7),
        n_days=n_days,
        n_samples=n_samples,
        phi=phi,
        gamma_mult=gamma_mult,
        correlation_mode="independent_daily",
        ar1_rho=0.0,
    )
    ar_low = _sample_daily_gamma_multipliers(
        rng=np.random.default_rng(7),
        n_days=n_days,
        n_samples=n_samples,
        phi=phi,
        gamma_mult=gamma_mult,
        correlation_mode="ar1_daily",
        ar1_rho=0.0,
    )
    ar_high = _sample_daily_gamma_multipliers(
        rng=np.random.default_rng(7),
        n_days=n_days,
        n_samples=n_samples,
        phi=phi,
        gamma_mult=gamma_mult,
        correlation_mode="ar1_daily",
        ar1_rho=0.85,
    )
    shared = _sample_daily_gamma_multipliers(
        rng=np.random.default_rng(7),
        n_days=n_days,
        n_samples=n_samples,
        phi=phi,
        gamma_mult=gamma_mult,
        correlation_mode="shared_rollout",
        ar1_rho=0.0,
    )
    var_ind = float(np.var(ind.sum(axis=1)))
    var_ar_low = float(np.var(ar_low.sum(axis=1)))
    var_ar_high = float(np.var(ar_high.sum(axis=1)))
    var_shared = float(np.var(shared.sum(axis=1)))
    # Shared imposes k^2 * phi while independent stays at k * phi.
    assert var_ind < 0.35 * var_shared
    assert var_ar_low < var_ar_high < var_shared


def test_bopt_ar1_rho_estimation_strictly_val() -> None:
    rng = np.random.default_rng(123)
    n_items, n_days = 20, 40
    pred = np.full((n_items, n_days), 10.0, dtype=np.float64)
    # Planted AR(1) residuals with true rho=0.7.
    eps = np.zeros((n_items, n_days), dtype=np.float64)
    for t in range(1, n_days):
        eps[:, t] = 0.7 * eps[:, t - 1] + np.sqrt(1.0 - 0.7**2) * rng.normal(0.0, 2.0, n_items)
    obs_ar = np.maximum(pred + eps, 0.0)
    rho_ar = estimate_daily_ar1_rho(obs_ar, pred)
    assert 0.45 < rho_ar <= 0.90

    # Independent noise should yield near-zero rho.
    obs_iid = np.maximum(pred + rng.normal(0.0, 2.0, (n_items, n_days)), 0.0)
    rho_iid = estimate_daily_ar1_rho(obs_iid, pred)
    assert 0.0 <= rho_iid < 0.20


def test_scale_config_and_workflow_valid() -> None:
    cfg_path = Path("synapse_replenishment/configs/session2_scale.yaml")
    cfg = load_config(cfg_path)
    assert cfg["dataset"]["max_stores"] == 64
    assert cfg["dataset"]["max_series"] == 1000
    assert cfg["session2"]["bopt_samples"] == 64
    assert cfg["session2"]["bopt_correlation_mode"] == "independent_daily"
    assert len(cfg["session2"]["train_seeds"]) == 5

    wf_path = Path(".github/workflows/replenishment-scale.yml")
    wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    on_block = wf.get("on", wf.get(True))
    assert list(on_block.keys()) == ["workflow_dispatch"]
    assert wf["permissions"] == {"contents": "read"}
