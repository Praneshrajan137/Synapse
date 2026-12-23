"""Tests for censoring recovery, metrics math, Fresh Case Cover, and synthetic CLI smoke."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import TYPE_CHECKING

import numpy as np
import pytest

from synapse_kernel.release.objective import PRIMARY
from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.env import V2Outcome
from synapse_replenishment.forecast import QUANTILE_KEYS, ForecastBundle, evaluate_forecasts
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.metrics import evaluate_outcome, paired_store_bootstrap
from synapse_replenishment.policies import DEFAULT_FACTOR_GRID
from synapse_replenishment.run import _summarize_tuned_factors
from synapse_replenishment.tape import ScenarioTape

if TYPE_CHECKING:
    from pathlib import Path


def test_synthetic_planted_censoring_bias_direction() -> None:
    cohort, true_hourly = build_synthetic_planted_cohort(
        n_stores=4,
        series_per_store=8,
        total_days=70,
        seed=20261223,
        train_days=42,
        fit_start_day=14,
        val_days=14,
    )
    eval_start = cohort.splits.eval_start
    true_eval_total = float(true_hourly[:, eval_start:, :].sum())
    assert true_eval_total > 0.0

    rec_none = recover_demand(cohort, "no_recovery", seed=20261223)
    rec_unif = recover_demand(cohort, "uniform_fill", seed=20261223)
    rec_exp = recover_demand(cohort, "exposure_profile", seed=20261223)
    rec_planted = recover_demand(
        cohort,
        "synthetic_planted",
        seed=20261223,
        planted_true_hourly=true_hourly,
    )

    for rec in (rec_none, rec_unif, rec_exp, rec_planted):
        assert rec.hourly_units.dtype == np.int64
        assert np.all(rec.hourly_units >= 0)
        assert rec.hourly_units.shape == true_hourly.shape

    none_total = float(rec_none.hourly_units[:, eval_start:, :].sum())
    unif_total = float(rec_unif.hourly_units[:, eval_start:, :].sum())
    exp_total = float(rec_exp.hourly_units[:, eval_start:, :].sum())

    # Stockouts censor demand downward, so no_recovery must strictly underestimate ground truth.
    assert none_total < true_eval_total
    # Both imputers recover lost sales relative to no_recovery.
    assert unif_total >= none_total
    assert exp_total >= none_total
    # Exposure-profile recovery is closer to ground truth than no_recovery.
    assert abs(exp_total - true_eval_total) < abs(none_total - true_eval_total)
    # Planted mode matches the ground truth exactly.
    np.testing.assert_array_equal(rec_planted.hourly_units, true_hourly)


def test_terminal_stock_adjusted_cost_and_fresh_case_cover() -> None:
    suppliers = (SupplierSpec("morning", (6,), 8),)
    n_items = 2
    hours = 48
    tape = ScenarioTape(
        name="metrics_test",
        demand=np.full((hours, n_items), 1, dtype=np.int64),
        shelf_life_hours=np.array([24, 48], dtype=np.int64),
        suppliers=suppliers,
        item_supplier=np.zeros(n_items, dtype=np.int64),
        case_pack=np.array([6, 6], dtype=np.int64),
        item_names=("a", "b"),
        store_ids=np.array([10, 20], dtype=np.int64),
        prices=np.array([2.0, 3.0], dtype=np.float64),
        arrival_override=None,
        data_quality_ok=np.ones((hours, n_items), dtype=bool),
        day_of_week_start=0,
        known_dow=np.array([0, 1], dtype=np.int64),
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="no_recovery",
        covariate_mode="history_only",
    )
    outcome = V2Outcome(
        demanded=np.array([10, 20], dtype=np.int64),
        sold=np.array([8, 15], dtype=np.int64),
        lost=np.array([2, 5], dtype=np.int64),
        wasted=np.array([1, 2], dtype=np.int64),
        holding2=np.array([48, 96], dtype=np.int64),
        received=np.array([10, 20], dtype=np.int64),
        end_on_hand=np.array([4, 6], dtype=np.int64),
        end_on_order=np.zeros(2, dtype=np.int64),
        received_all=np.array([10, 20], dtype=np.int64),
        wasted_all=np.array([1, 2], dtype=np.int64),
        sold_all=np.array([8, 15], dtype=np.int64),
        initial=np.array([3, 3], dtype=np.int64),
        in_stock_selling_hours=np.array([18, 20], dtype=np.int64),
        selling_hours=np.array([20, 20], dtype=np.int64),
        decisions=(),
        conserved=True,
    )
    measured_days = 2
    expected_rate = np.array([3.0, 12.0], dtype=np.float64)
    metrics = evaluate_outcome(
        tape,
        outcome,
        arm="test",
        measured_days=measured_days,
        weights=PRIMARY,
        expected_daily_rate=expected_rate,
    )

    # Exact objective.PRIMARY arithmetic check.
    expected_raw = (
        2.0 * (PRIMARY.lost_sale * 2 + PRIMARY.waste * 1 + PRIMARY.holding_per_h2 * 48)
        + 3.0 * (PRIMARY.lost_sale * 5 + PRIMARY.waste * 2 + PRIMARY.holding_per_h2 * 96)
    ) / measured_days
    assert metrics.total_cost_per_day == pytest.approx(expected_raw, rel=1e-12, abs=1e-12)
    # PREREG-1 objective already implicitly values end_on_hand at unit cost (1-m)*p_i;
    # zero-salvage writes off all leftover stock at horizon end.
    end_salvage = (2.0 * (1.0 - PRIMARY.margin) * 4 + 3.0 * (1.0 - PRIMARY.margin) * 6) / 2.0
    assert metrics.terminal_adj_cost_salvage_unit == pytest.approx(
        expected_raw,
        rel=1e-12,
        abs=1e-12,
    )
    assert metrics.terminal_adj_cost_zero_salvage == pytest.approx(
        expected_raw + end_salvage,
        rel=1e-12,
        abs=1e-12,
    )

    # Fresh Case Cover: item 0 = 6 / (3 * 1) = 2.0; item 1 = 6 / (12 * 2) = 0.25.
    assert metrics.fresh_case_cover_mean == pytest.approx((2.0 + 0.25) / 2.0)
    assert metrics.fcc_gt_1_share == pytest.approx(0.5)
    assert metrics.fill_rate == pytest.approx(23.0 / 30.0)
    assert metrics.osa_rate == pytest.approx(38.0 / 40.0)

    # Bootstrap CI direction check.
    mean_diff, lo, hi = paired_store_bootstrap(
        {10: 10.0, 20: 12.0, 30: 11.0},
        {10: 8.0, 20: 10.0, 30: 9.0},
        seed=42,
        resamples=500,
    )
    assert mean_diff == pytest.approx(-2.0)
    assert lo <= mean_diff <= hi


def test_cli_synthetic_smoke(tmp_path: Path) -> None:
    cfg_path = tmp_path / "smoke.yaml"
    cfg_path.write_text(
        "\n".join(
            [
                "dataset:",
                "  name: synthetic-smoke",
                "  max_stores: 3",
                "  max_series: 24",
                "  seed: 20261223",
                "  train_days: 48",
                "  fit_start_day: 14",
                "  val_days: 14",
                "  min_train_mean_units: 0.5",
                "  min_train_instock_days: 5",
                "source: synthetic",
                "synthetic_planted:",
                "  n_stores: 3",
                "  series_per_store: 8",
                "  total_days: 74",
                "  seed: 20261223",
                "censoring_modes:",
                "  - synthetic_planted",
                "case_packs:",
                "  - 1",
                "suppliers:",
                "  - name: fresh_morning",
                "    delivery_hours: [6]",
                "    lead_time_hours: 8",
                "  - name: chilled_morning",
                "    delivery_hours: [5]",
                "    lead_time_hours: 12",
                "  - name: hub_twice",
                "    delivery_hours: [6, 15]",
                "    lead_time_hours: 4",
                "shelf_life_hours_grid: [17, 34, 51, 85, 119]",
                "price: 1.0",
                "weights:",
                "  margin: 0.38",
                "  beyond: 0.0",
                "  carrying: 0.25",
                "lightgbm:",
                "  num_leaves: 15",
                "  min_data_in_leaf: 10",
                "  learning_rate: 0.1",
                "  n_estimators: 20",
                "  early_stopping_rounds: 10",
                "  num_threads: 1",
                "  deterministic: true",
                "",
            ]
        ),
        encoding="utf-8",
        newline="\n",
    )
    out_dir = tmp_path / "artifacts"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "synapse_replenishment.run",
            "--config",
            str(cfg_path),
            "--output-dir",
            str(out_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert proc.returncode == 0, f"stderr:\n{proc.stderr}\nstdout:\n{proc.stdout}"
    run_dirs = [p for p in out_dir.iterdir() if p.is_dir()]
    assert len(run_dirs) == 1
    run_dir = run_dirs[0]
    for name in (
        "manifest.json",
        "episodes.csv",
        "orders.csv.gz",
        "forecast_report.json",
        "summary.md",
    ):
        assert (run_dir / name).is_file(), f"missing {name}"
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert "EXPLORATORY" in manifest["exploratory_label"]
    assert "synthetic_planted" in manifest["dataset"]["datasets_by_mode"]
    ds_entry = manifest["dataset"]["datasets_by_mode"]["synthetic_planted"]
    assert ds_entry["source_kind"] == "synthetic_planted"
    assert ds_entry["training_recovery_mode"] == "exposure_profile"
    assert ds_entry["training_oos_mask"] == "cleared_recovered_all_days"
    assert "synthetic_planted_p1" in manifest["tuned_factors"]
    assert "A" in manifest["tuned_factors"]["synthetic_planted_p1"]
    assert "hit_upper_bound" in manifest["tuned_factors"]["synthetic_planted_p1"]["A"]
    assert "q30" in manifest["quantile_keys"]
    assert "q40" in manifest["quantile_keys"]
    f_rep = json.loads((run_dir / "forecast_report.json").read_text(encoding="utf-8"))
    sample_f = next(iter(f_rep.values()))
    assert "stock_hour6_22_in_stock" in sample_f
    assert "excess_variance_delta" in sample_f["in_stock"]
    summary = (run_dir / "summary.md").read_text(encoding="utf-8")
    assert "EXPLORATORY" in summary
    assert "Session 2" in summary
    assert "Tuned Factors & Grid Boundary Hits" in summary


def test_excess_variance_reduction_none_when_baseline_nonpositive() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=2,
        series_per_store=3,
        total_days=40,
        seed=5,
        train_days=20,
        fit_start_day=5,
        val_days=10,
    )
    rec = recover_demand(cohort, "no_recovery", seed=5)
    n_s, n_d = cohort.n_series, cohort.n_days
    # Flat forecast equal to a large constant forces ev_base <= 0 on Poisson noise term y/ref^2.
    daily_obs = cohort.hours_sale_units.sum(axis=-1)
    mean_mat = daily_obs.copy()
    quantiles = {q: mean_mat.copy() for q in QUANTILE_KEYS}
    bundle = ForecastBundle(
        mean=mean_mat,
        quantiles=quantiles,
        hourly_table=np.zeros((n_d, 24, n_s), dtype=np.float64),
        horizon_days=1,
        covariate_mode="history_only",
        feature_names=(),
    )
    # Perfect baseline (y == base_f) makes ev_base = -E[y/ref^2] < 0.
    report = evaluate_forecasts(
        bundle,
        cohort,
        rec,
        eval_start=30,
        eval_end=40,
        baseline_daily_mean=daily_obs,
        eval_oos_mask=cohort.oos,
    )
    for bucket in ("in_stock", "stock_hour6_22_in_stock", "all_days"):
        if report[bucket]["n_obs"] > 0:
            assert report[bucket]["excess_variance_baseline"] <= 0.0
            assert report[bucket]["excess_variance_reduction"] is None
            assert report[bucket]["excess_variance_delta"] == pytest.approx(
                report[bucket]["excess_variance"] - report[bucket]["excess_variance_baseline"]
            )


def test_synthetic_discount_multiplier_range_and_factor_bounds() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=2,
        series_per_store=5,
        total_days=40,
        seed=17,
        train_days=20,
        fit_start_day=5,
        val_days=10,
    )
    assert float(cohort.discount.min()) >= 0.70
    assert float(cohort.discount.max()) <= 1.0
    assert bool((cohort.discount < 1.0).any())
    assert bool((cohort.discount == 1.0).any())

    assert "q30" in QUANTILE_KEYS
    assert "q40" in QUANTILE_KEYS
    assert max(DEFAULT_FACTOR_GRID) == pytest.approx(4.0)

    tier_by = np.array([17, 34, 119], dtype=np.int64)
    factors = np.array([0.5, 1.5, 4.0], dtype=np.float64)
    info = _summarize_tuned_factors(factors, tier_by, DEFAULT_FACTOR_GRID)
    assert info["hit_lower_bound"] is True
    assert info["hit_upper_bound"] is True
    assert info["lower_tiers"] == ["17h"]
    assert info["upper_tiers"] == ["119h"]
