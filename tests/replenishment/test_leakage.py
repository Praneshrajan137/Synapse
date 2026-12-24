"""Tests for causal leakage guards, corrupt_after invariance, and train-only isolation."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.env import (
    V2Config,
    V2Observation,
    initial_stock_from_means,
    run_tape,
)
from synapse_replenishment.forecast import (
    QUANTILE_KEYS,
    CausalLeakageError,
    LightGBMForecaster,
    SeasonalMeanBaseline,
    mask_future_stock_status,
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


def _assert_no_future_leak(
    predict_fn: object,
    cohort: CohortData,
    cutoff_day: int,
) -> None:
    """Shared leakage detector: mutating future sales AND nonconstant future oos."""
    assert callable(predict_fn)
    rng = np.random.default_rng(4242)
    sales_mut = cohort.hours_sale_units.copy()
    oos_mut = cohort.oos.copy()
    shape = sales_mut[:, cutoff_day:, :].shape
    sales_mut[:, cutoff_day:, :] = rng.integers(5, 90, size=shape).astype(np.float64)
    # Nonconstant future stockout flags (mix of True/False varying across days & hours).
    oos_mut[:, cutoff_day:, :] = rng.random(size=shape) < np.linspace(
        0.1, 0.9, shape[1], dtype=np.float64
    )[None, :, None]
    cohort_mut = dataclasses.replace(cohort, hours_sale_units=sales_mut, oos=oos_mut)

    out_clean = np.asarray(predict_fn(cohort, cutoff_day), dtype=np.float64)
    out_mut = np.asarray(predict_fn(cohort_mut, cutoff_day), dtype=np.float64)
    np.testing.assert_array_equal(out_clean, out_mut)


def test_azar_v120_nonconstant_future_oos_and_sales_invariance() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=2,
        series_per_store=6,
        total_days=72,
        seed=41,
        train_days=44,
        fit_start_day=14,
        val_days=14,
    )
    cutoff_day = cohort.splits.val_start + 5
    assert cutoff_day < cohort.splits.eval_start

    # Check mask_future_stock_status directly holds stockout flags at origin.
    rng = np.random.default_rng(91)
    oos_mut = cohort.oos.copy()
    oos_mut[:, cutoff_day:, :] = rng.random(size=oos_mut[:, cutoff_day:, :].shape) < 0.5
    masked_a = mask_future_stock_status(cohort, cutoff_day)
    masked_b = mask_future_stock_status(dataclasses.replace(cohort, oos=oos_mut), cutoff_day)
    np.testing.assert_array_equal(masked_a.oos, masked_b.oos)

    # Full forecaster + policy action invariance with mutated future sales AND nonconstant oos.
    baseline = SeasonalMeanBaseline.fit(cohort)
    model = LightGBMForecaster.fit(
        cohort,
        baseline,
        "history_only",
        horizon_days=1,
        seed=41,
        lgb_params=_FAST_LGB_PARAMS,
    )

    def _causal_pred(c: CohortData, end_day: int) -> np.ndarray:
        c_masked = mask_future_stock_status(c, end_day)
        bundle = model.predict_daily_matrix(c_masked, end_day=end_day)
        return bundle.mean[:, :end_day]

    _assert_no_future_leak(_causal_pred, cohort, cutoff_day)

    # Verify policy orders over [val_start, cutoff_day) are bit-identical under future mutation.
    sales_mut = cohort.hours_sale_units.copy()
    sales_mut[:, cutoff_day:, :] = rng.integers(0, 60, size=sales_mut[:, cutoff_day:, :].shape)
    cohort_mut = dataclasses.replace(cohort, hours_sale_units=sales_mut, oos=oos_mut)
    b_clean = model.predict_daily_matrix(
        mask_future_stock_status(cohort, cutoff_day), end_day=cutoff_day
    )
    b_mut = model.predict_daily_matrix(
        mask_future_stock_status(cohort_mut, cutoff_day), end_day=cutoff_day
    )
    np.testing.assert_array_equal(b_clean.hourly_table, b_mut.hourly_table)
    rec = recover_demand(cohort, "uniform_fill", seed=41)
    assump = _tiny_assumptions(case_pack=1)
    tape = build_store_tape(
        cohort,
        rec,
        assump,
        start_day=cohort.splits.val_start,
        end_day=cutoff_day,
        covariate_mode="history_only",
        seed=41,
        name="azar_v120",
    )
    n_items = tape.demand.shape[1]
    init = initial_stock_from_means(tape.suppliers, tape.item_supplier, baseline.mean_table_168)
    cfg = V2Config(enforce_case_pack=False, record_decisions=True)
    h_clean = b_clean.hourly_table[cohort.splits.val_start : cutoff_day].reshape(-1, n_items)
    h_mut = b_mut.hourly_table[cohort.splits.val_start : cutoff_day].reshape(-1, n_items)
    out_c = run_tape(
        tape,
        WasteAwareForecastPolicy(
            tape.suppliers,
            tape.item_supplier,
            hourly_forecast=h_clean,
            factors=np.ones((n_items, 6)),
        ),
        measured_start_hour=0,
        initial_on_hand=init,
        config=cfg,
    )
    out_m = run_tape(
        tape,
        WasteAwareForecastPolicy(
            tape.suppliers, tape.item_supplier, hourly_forecast=h_mut, factors=np.ones((n_items, 6))
        ),
        measured_start_hour=0,
        initial_on_hand=init,
        config=cfg,
    )
    assert out_c.decisions == out_m.decisions


def test_deliberate_leaky_negative_control_is_caught() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=2,
        series_per_store=4,
        total_days=40,
        seed=63,
        train_days=24,
        fit_start_day=8,
        val_days=8,
    )
    cutoff_day = 28

    def _leaky_predictor(c: CohortData, end_day: int) -> np.ndarray:
        # Deliberately peeks at future oos flags and sales after end_day!
        future_oos_rate = c.oos[:, end_day:, :].mean(axis=(1, 2), keepdims=True)
        future_sales = c.hours_sale_units[:, end_day:, :].mean(axis=(1, 2), keepdims=True)
        return c.hours_sale_units[:, :end_day, :].sum(axis=-1) + future_oos_rate + future_sales

    with pytest.raises(AssertionError):
        _assert_no_future_leak(_leaky_predictor, cohort, cutoff_day)


def test_exposure_profile_day_d_causality_as_of_hour() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=2,
        series_per_store=6,
        total_days=48,
        seed=55,
        train_days=30,
        fit_start_day=10,
        val_days=10,
    )
    as_of_hour = 10
    target_day = cohort.splits.eval_start + 2
    sales_mut = cohort.hours_sale_units.copy()
    oos_mut = cohort.oos.copy()
    # Mutate post-stockout hours (>= as_of_hour) on day d strictly.
    sales_mut[:, target_day, as_of_hour:] = 999.0
    oos_mut[:, target_day, as_of_hour:] = True
    cohort_mut = dataclasses.replace(cohort, hours_sale_units=sales_mut, oos=oos_mut)

    rec_clean = recover_demand(cohort, "exposure_profile", seed=55, as_of_hour=as_of_hour)
    rec_mut = recover_demand(cohort_mut, "exposure_profile", seed=55, as_of_hour=as_of_hour)
    np.testing.assert_array_equal(
        rec_clean.hourly_units[:, target_day, :as_of_hour],
        rec_mut.hourly_units[:, target_day, :as_of_hour],
    )


def test_discount_p1_p2_near_tape_end_never_pads_zero() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=1,
        series_per_store=2,
        total_days=10,
        seed=71,
        train_days=6,
        fit_start_day=2,
        val_days=2,
    )
    rec = recover_demand(cohort, "no_recovery", seed=71)
    assump = _tiny_assumptions(case_pack=1)
    # Set known_discount strictly positive (e.g. 0.85 on final day).
    disc_cohort = dataclasses.replace(
        cohort,
        discount=np.full_like(cohort.discount, 0.85, dtype=np.float64),
    )
    tape = build_store_tape(
        disc_cohort,
        rec,
        assump,
        start_day=8,
        end_day=10,  # 2-day tape so day 9 asks for discount_p1 (day 10) and discount_p2 (day 11)!
        covariate_mode="promo_known_hypothetical",
        seed=71,
        name="disc_end",
    )

    class _CovSpy:
        def __init__(self) -> None:
            self.seen_p1: list[np.ndarray] = []
            self.seen_p2: list[np.ndarray] = []

        def start(self, n_items: int) -> None:
            self._n = n_items

        def decide(self, obs: V2Observation) -> np.ndarray:
            if obs.covariates is not None:
                if "discount_p1" in obs.covariates:
                    self.seen_p1.append(obs.covariates["discount_p1"].copy())
                if "discount_p2" in obs.covariates:
                    self.seen_p2.append(obs.covariates["discount_p2"].copy())
            return np.zeros(self._n, dtype=np.int64)

    spy = _CovSpy()
    init = np.zeros(tape.demand.shape[1], dtype=np.int64)
    run_tape(
        tape,
        spy,
        measured_start_hour=0,
        initial_on_hand=init,
        config=V2Config(enforce_case_pack=False),
    )
    assert len(spy.seen_p1) > 0
    assert len(spy.seen_p2) > 0
    for arr in spy.seen_p1 + spy.seen_p2:
        assert bool((arr > 0.0).all()), f"discount padded with 0.0 near tape end: {arr}"
        np.testing.assert_allclose(arr, 0.85)
