"""Tests for causal leakage guards, corrupt_after invariance, and train-only isolation."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.env import V2Config, initial_stock_from_means, run_tape
from synapse_replenishment.forecast import (
    QUANTILE_KEYS,
    CausalLeakageError,
    LightGBMForecaster,
    SeasonalMeanBaseline,
    validate_feature_columns,
)
from synapse_replenishment.manifest import CohortData, StoreAssumptions, SupplierSpec
from synapse_replenishment.policies import WasteAwareForecastPolicy, WasteAwareStaticPolicy
from synapse_replenishment.tape import build_store_tape, corrupt_after

_SUPPLIERS: tuple[SupplierSpec, ...] = (
    SupplierSpec("fresh_morning", (6,), 8),
    SupplierSpec("chilled_morning", (5,), 12),
    SupplierSpec("hub_twice", (6, 15), 4),
)

_FAST_LGB_PARAMS: dict[str, object] = {
    "num_leaves": 15,
    "min_data_in_leaf": 10,
    "learning_rate": 0.1,
    "n_estimators": 20,
    "early_stopping_rounds": 10,
    "num_threads": 1,
    "deterministic": True,
    "verbose": -1,
}


def _tiny_assumptions(case_pack: int = 1) -> StoreAssumptions:
    return StoreAssumptions(
        suppliers=_SUPPLIERS,
        shelf_life_hours_grid=(17, 34, 51, 85, 119),
        case_pack=case_pack,
    )


def _perturb_eval_sales(cohort: CohortData, seed: int = 777) -> CohortData:
    rng = np.random.default_rng(seed)
    sales = cohort.hours_sale_units.copy()
    oos = cohort.oos.copy()
    start = cohort.splits.eval_start
    sales[:, start:, :] = rng.integers(0, 50, size=sales[:, start:, :].shape, dtype=np.int64)
    oos[:, start:, :] = rng.random(size=oos[:, start:, :].shape) < 0.4
    return dataclasses.replace(cohort, hours_sale_units=sales, oos=oos)


def test_validate_feature_columns_blocks_leakage() -> None:
    # Weather columns forbidden in every covariate mode.
    for col in ("precpt", "avg_temperature", "avg_humidity", "avg_wind_level"):
        with pytest.raises(CausalLeakageError):
            validate_feature_columns([col], "promo_known_hypothetical")
        with pytest.raises(CausalLeakageError):
            validate_feature_columns([col], "history_only")

    # Promo columns forbidden unless promo_known_hypothetical.
    for col in ("discount", "discount_change", "discount_step", "activity_flag"):
        with pytest.raises(CausalLeakageError):
            validate_feature_columns([col], "history_only")
        with pytest.raises(CausalLeakageError):
            validate_feature_columns([col], "calendar_only")
        # Permitted in promo_known_hypothetical.
        validate_feature_columns([col], "promo_known_hypothetical")

    # Holiday forbidden under history_only, allowed under calendar_only+.
    with pytest.raises(CausalLeakageError):
        validate_feature_columns(["holiday_flag"], "history_only")
    validate_feature_columns(["holiday_flag"], "calendar_only")
    validate_feature_columns(["holiday_flag"], "promo_known_hypothetical")

    # Lag < horizon_days forbidden.
    with pytest.raises(CausalLeakageError):
        validate_feature_columns(["r0"], "history_only", lag_map={"r0": 0}, horizon_days=1)
    with pytest.raises(CausalLeakageError):
        validate_feature_columns(["r1"], "history_only", lag_map={"r1": 1}, horizon_days=2)
    validate_feature_columns(["r1"], "history_only", lag_map={"r1": 1}, horizon_days=1)


def test_corrupt_after_leaves_earlier_orders_and_forecasts_identical() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=3,
        series_per_store=8,
        total_days=78,
        seed=11,
        train_days=48,
        fit_start_day=14,
        val_days=14,
    )
    recovered = recover_demand(cohort, "uniform_fill", seed=11)
    assumptions = _tiny_assumptions(case_pack=1)
    tape_clean = build_store_tape(
        cohort,
        recovered,
        assumptions,
        start_day=cohort.splits.eval_start,
        end_day=cohort.splits.total_days,
        covariate_mode="history_only",
        seed=11,
        name="clean",
    )
    cutoff_hour = 5 * 24  # middle of eval window
    tape_corrupt = corrupt_after(tape_clean, cutoff_hour=cutoff_hour, seed=999)

    # Demand before cutoff is identical; after cutoff is scrambled.
    assert np.array_equal(tape_clean.demand[:cutoff_hour], tape_corrupt.demand[:cutoff_hour])
    assert not np.array_equal(tape_clean.demand[cutoff_hour:], tape_corrupt.demand[cutoff_hour:])

    baseline = SeasonalMeanBaseline.fit(cohort)
    init = initial_stock_from_means(
        tape_clean.suppliers,
        tape_clean.item_supplier,
        baseline.mean_table_168,
    )
    n_items = tape_clean.demand.shape[1]
    factors = np.ones((n_items, 6), dtype=np.float64)

    cfg = V2Config(enforce_case_pack=False, record_decisions=True)
    p_clean = WasteAwareStaticPolicy(
        suppliers=tape_clean.suppliers,
        item_supplier=tape_clean.item_supplier,
        mean_table_168=baseline.mean_table_168,
        factors=factors,
    )
    p_corrupt = WasteAwareStaticPolicy(
        suppliers=tape_corrupt.suppliers,
        item_supplier=tape_corrupt.item_supplier,
        mean_table_168=baseline.mean_table_168,
        factors=factors,
    )
    out_clean = run_tape(
        tape_clean,
        p_clean,
        measured_start_hour=0,
        initial_on_hand=init,
        config=cfg,
    )
    out_corrupt = run_tape(
        tape_corrupt,
        p_corrupt,
        measured_start_hour=0,
        initial_on_hand=init,
        config=cfg,
    )

    early_clean = [d for d in out_clean.decisions if d.hour <= cutoff_hour]
    early_corrupt = [d for d in out_corrupt.decisions if d.hour <= cutoff_hour]
    assert len(early_clean) == len(early_corrupt)
    assert len(early_clean) > 0
    for dc, dx in zip(early_clean, early_corrupt, strict=True):
        assert dc.hour == dx.hour
        assert dc.item_index == dx.item_index
        assert dc.raw_order == dx.raw_order
        assert dc.projected_order == dx.projected_order
        assert dc.forecast_mu == dx.forecast_mu

    # Also verify causal LightGBM forecast invariance when slicing strictly to end_day.
    model = LightGBMForecaster.fit(
        cohort,
        baseline,
        "history_only",
        horizon_days=1,
        seed=11,
        lgb_params=_FAST_LGB_PARAMS,
    )
    cutoff_day = cohort.splits.eval_start + 5
    bundle_clean = model.predict_daily_matrix(cohort, end_day=cutoff_day)
    cohort_perturbed = _perturb_eval_sales(cohort, seed=321)
    # Perturb sales only from cutoff_day onward.
    sales_mix = cohort.hours_sale_units.copy()
    sales_mix[:, cutoff_day:, :] = cohort_perturbed.hours_sale_units[:, cutoff_day:, :]
    cohort_after = dataclasses.replace(cohort, hours_sale_units=sales_mix)
    bundle_after = model.predict_daily_matrix(cohort_after, end_day=cutoff_day)

    np.testing.assert_array_equal(bundle_clean.mean, bundle_after.mean)
    np.testing.assert_array_equal(bundle_clean.hourly_table, bundle_after.hourly_table)

    # Confirm forecast policy decisions up to cutoff_hour match bit-for-bit.
    eval_hours_clean = bundle_clean.hourly_table[cohort.splits.eval_start : cutoff_day].reshape(
        -1, n_items
    )
    eval_hours_after = bundle_after.hourly_table[cohort.splits.eval_start : cutoff_day].reshape(
        -1, n_items
    )
    pad = np.zeros((tape_clean.demand.shape[0] - eval_hours_clean.shape[0], n_items))
    fp_clean = WasteAwareForecastPolicy(
        suppliers=tape_clean.suppliers,
        item_supplier=tape_clean.item_supplier,
        hourly_forecast=np.vstack([eval_hours_clean, pad]),
        factors=factors,
    )
    fp_after = WasteAwareForecastPolicy(
        suppliers=tape_corrupt.suppliers,
        item_supplier=tape_corrupt.item_supplier,
        hourly_forecast=np.vstack([eval_hours_after, pad]),
        factors=factors,
    )
    fo_clean = run_tape(
        tape_clean, fp_clean, measured_start_hour=0, initial_on_hand=init, config=cfg
    )
    fo_after = run_tape(
        tape_corrupt, fp_after, measured_start_hour=0, initial_on_hand=init, config=cfg
    )
    f_early_clean = [d for d in fo_clean.decisions if d.hour < cutoff_hour]
    f_early_after = [d for d in fo_after.decisions if d.hour < cutoff_hour]
    assert f_early_clean == f_early_after


def test_perturbing_eval_sales_does_not_change_baseline_or_val_predictions() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=3,
        series_per_store=8,
        total_days=78,
        seed=23,
        train_days=48,
        fit_start_day=14,
        val_days=14,
    )
    perturbed = _perturb_eval_sales(cohort, seed=999)

    base_a = SeasonalMeanBaseline.fit(cohort)
    base_b = SeasonalMeanBaseline.fit(perturbed)
    np.testing.assert_array_equal(base_a.daily_rate, base_b.daily_rate)
    np.testing.assert_array_equal(base_a.profile_168, base_b.profile_168)
    np.testing.assert_array_equal(base_a.mean_table_168, base_b.mean_table_168)
    np.testing.assert_array_equal(base_a.category_dow_hourly_pi, base_b.category_dow_hourly_pi)

    model_a = LightGBMForecaster.fit(
        cohort,
        base_a,
        "history_only",
        horizon_days=1,
        seed=23,
        lgb_params=_FAST_LGB_PARAMS,
    )
    model_b = LightGBMForecaster.fit(
        perturbed,
        base_b,
        "history_only",
        horizon_days=1,
        seed=23,
        lgb_params=_FAST_LGB_PARAMS,
    )

    val_end = cohort.splits.eval_start
    val_start = cohort.splits.val_start
    pred_a = model_a.predict_daily_matrix(cohort, end_day=val_end)
    pred_b = model_b.predict_daily_matrix(perturbed, end_day=val_end)

    np.testing.assert_array_equal(
        pred_a.mean[:, val_start:val_end],
        pred_b.mean[:, val_start:val_end],
    )
    for q_key in QUANTILE_KEYS:
        np.testing.assert_array_equal(
            pred_a.quantiles[q_key][:, val_start:val_end],
            pred_b.quantiles[q_key][:, val_start:val_end],
        )
