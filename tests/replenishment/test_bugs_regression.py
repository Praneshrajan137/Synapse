"""Regression tests proving red->green fixes for all 5 replenishment bugs."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
import pytest

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_replenishment.b_opt import (
    ForecastStochasticOptPolicy,
    _analytic_single_period_costs,
)
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Observation
from synapse_replenishment.eval_stats import store_metric_verdict
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.policies import EmpiricalNewsvendorPolicy
from synapse_replenishment.run_session2 import (
    _build_base_arm_factories,
    _build_parser,
    run_session2,
)
from synapse_replenishment.session2_eval import _load_c_residual
from synapse_replenishment.tape import ScenarioTape

DeepStockResidualPolicy = _load_c_residual().DeepStockResidualPolicy

if TYPE_CHECKING:
    from pathlib import Path

_SUP = (SupplierSpec("morning", (6,), 8),)


def _make_obs(pack: int = 6, hod: int = 22) -> V2Observation:
    return V2Observation(
        hour_of_day=hod,
        day_of_week=0,
        deciding=np.array([True]),
        sales=np.zeros((0, 1), dtype=np.int64),
        receipts=np.zeros((0, 1), dtype=np.int64),
        on_hand=np.zeros((1, 1), dtype=np.int64),
        hours_to_expiry=np.full((1, 1), -1, dtype=np.int64),
        open_qty=np.zeros((1, OPEN_ORDER_SLOTS), dtype=np.int64),
        open_age_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        landed_lead_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        case_pack=np.array([pack], dtype=np.int64),
        data_quality_ok=np.array([True]),
    )


def test_bug1_base_arm_factories_includes_all_four_or_baselines() -> None:
    """Bug 1: base_arm_factories must wire BSP-low-EW, CBS, Emp-NV, and DualBal."""
    from types import SimpleNamespace

    from synapse_replenishment.forecast import SeasonalMeanBaseline

    tape = ScenarioTape(
        name="b1",
        demand=np.ones((48, 1), dtype=np.int64),
        shelf_life_hours=np.array([48], dtype=np.int64),
        suppliers=_SUP,
        item_supplier=np.array([0], dtype=np.int64),
        case_pack=np.array([1], dtype=np.int64),
        item_names=("x",),
        store_ids=np.array([1], dtype=np.int64),
        prices=np.array([1.0], dtype=np.float64),
        arrival_override=None,
        data_quality_ok=np.ones((48, 1), dtype=bool),
        day_of_week_start=0,
        known_dow=np.array([0, 1], dtype=np.int64),
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="synthetic_planted",
        covariate_mode="history_only",
    )
    dummy_base = SimpleNamespace(mean_table_168=np.full((168, 1), 0.1))
    assert SeasonalMeanBaseline is not None
    hf = np.full((120, 1), 0.1)
    arms = _build_base_arm_factories(
        eval_tape=tape,
        baseline=dummy_base,  # type: ignore[arg-type]
        k_a=np.ones(1),
        k_b1=np.ones(1),
        k_oracle=np.ones(1),
        eval_by_dec={22: hf},
        or_eval_hourly=hf,
        oracle_eval_h=hf,
        q_ratios={"q30": np.ones(1), "q50": np.ones(1), "q90": np.ones(1)},
        overdisp=SimpleNamespace(global_phi=0.1, item_phi=np.array([0.1]), daily_ar1_rho=0.0),
        emp_resids=np.array([0.5, 1.0, 1.5]),
        emp_x_max=np.array([20.0]),
        weights=PRIMARY,
        bopt_samples=8,
        bopt_corr_mode="independent_daily",
        bopt_use_analytic=True,
        seed=1,
    )
    names = [name for name, _ in arms]
    for required in ("BSP-low-EW", "CBS", "Emp-NV", "DualBal"):
        assert required in names, f"missing OR baseline {required}"


def test_bug2_emp_nv_critical_fractile_reflects_holding_cost() -> None:
    """Bug 2: EmpiricalNewsvendorPolicy must incorporate weights.holding_per_h2."""
    hf = np.full((72, 1), 1.0)
    resids = np.array([0.2, 0.5, 1.0, 1.5, 2.0])
    p_low = EmpiricalNewsvendorPolicy(
        _SUP,
        np.array([0]),
        hourly_forecast=hf,
        residual_multipliers=resids,
        x_max=50.0,
        weights=Weights(margin=0.38, beyond=0.0, carrying=0.0),
    )
    p_high = EmpiricalNewsvendorPolicy(
        _SUP,
        np.array([0]),
        hourly_forecast=hf,
        residual_multipliers=resids,
        x_max=50.0,
        weights=Weights(margin=0.38, beyond=0.0, carrying=50.0),
    )
    assert p_high.critical_fractile < p_low.critical_fractile
    p_low.start(1)
    p_high.start(1)
    obs = _make_obs(pack=1, hod=22)
    q_low = int(p_low.decide(obs)[0])
    q_high = int(p_high.decide(obs)[0])
    assert q_high < q_low


def test_bug3_store_metric_verdict_fails_closed_on_missing_holm() -> None:
    """Bug 3: holm_rejected_bopt=None or missing key must fail CLOSED (False)."""
    sc = {
        "A": {1: 10.0, 2: 10.0, 3: 10.0},
        "B1": {1: 9.0, 2: 9.0, 3: 9.0},
        "B-Opt": {1: 8.0, 2: 8.0, 3: 8.0},
        "C-s1": {1: 5.0, 2: 5.0, 3: 5.0},
    }
    agg = {"A": 30.0, "B1": 27.0, "B-Opt": 24.0, "C-s1": 15.0}
    fill = {"A": 0.9, "B1": 0.9, "B-Opt": 0.9, "C-s1": 0.9}
    v_none = store_metric_verdict(
        sc, agg, fill, ["C-s1"], seed=1, metric_name="raw_cost", holm_rejected_bopt=None
    )
    assert v_none["seed_checks"][0]["holm_rejected_bopt"] is False
    assert v_none["seed_checks"][0]["beats_BOpt"] is False

    v_true = store_metric_verdict(
        sc,
        agg,
        fill,
        ["C-s1"],
        seed=1,
        metric_name="raw_cost",
        holm_rejected_bopt={"C-s1": True},
    )
    assert v_true["seed_checks"][0]["holm_rejected_bopt"] is True
    assert v_true["seed_checks"][0]["beats_BOpt"] is True


def test_bug4_c_null_splits_pack_rounding_from_alpha_bound_clip() -> None:
    """Bug 4: C-Null must report alpha_bound_rate == 0.0 even when pack rounding fires."""
    cn = DeepStockResidualPolicy(
        _SUP,
        np.array([0]),
        np.array([48]),
        hourly_forecast=np.full((96, 1), 0.25),
        force_null=True,
    )
    cn.start(1)
    q = cn.decide(_make_obs(pack=6, hod=22))
    diag = cn.diagnostics()
    assert int(q[0]) == 6
    assert "clip_rate" not in diag
    assert diag["pack_rounded_rate"] == pytest.approx(1.0)
    assert diag["alpha_bound_rate"] == pytest.approx(0.0)


def test_bug5_boolean_optional_action_preserves_yaml_when_omitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 5: omitted --use-analytic / --eval-drain-out must parse as None, preserving YAML."""
    args_omitted = _build_parser().parse_args([])
    assert args_omitted.use_analytic is None
    assert args_omitted.eval_drain_out is None
    args_set = _build_parser().parse_args(["--use-analytic", "--no-eval-drain-out"])
    assert args_set.use_analytic is True
    assert args_set.eval_drain_out is False

    cfg = tmp_path / "yaml_preserve.yaml"
    cfg.write_text(
        "\n".join(
            [
                "source: synthetic",
                "dataset:",
                "  max_stores: 2",
                "  max_series: 4",
                "  seed: 7",
                "  train_days: 36",
                "  fit_start_day: 6",
                "  val_days: 6",
                "  min_train_mean_units: 0.1",
                "  min_train_instock_days: 2",
                "synthetic_planted: {n_stores: 2, series_per_store: 2, total_days: 50, seed: 7}",
                "session2:",
                "  modes: [synthetic_planted]",
                "  case_packs: [1]",
                "  bopt_use_analytic: true",
                "  eval_drain_out: false",
                "  run_card: false",
                "suppliers: [{name: fresh, delivery_hours: [6], lead_time_hours: 8}]",
                "shelf_life_hours_grid: [24]",
                "lightgbm:",
                "  num_leaves: 7",
                "  min_data_in_leaf: 5",
                "  learning_rate: 0.2",
                "  n_estimators: 5",
                "  early_stopping_rounds: 3",
                "  num_threads: 1",
                "  deterministic: true",
                "  verbose: -1",
                "",
            ]
        ),
        encoding="utf-8",
        newline="\n",
    )
    import json

    monkeypatch.setenv("PYTHONHASHSEED", "0")
    out_dir = tmp_path / "out"
    run_dir = run_session2(
        cfg,
        data_dir=tmp_path,
        download=False,
        output_dir=out_dir,
        use_analytic_override=args_omitted.use_analytic,
        eval_drain_out=args_omitted.eval_drain_out,
        skip_card=True,
    )
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["bopt_use_analytic"] is True
    assert manifest["eval_drain_out"] is False


def test_bopt_analytic_matches_mc64_and_reports_latency() -> None:
    """Verify analytic single-period B-Opt agrees with M=64 MC within sampling noise."""
    import time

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
    hf = np.full((144, 1), 6.0 / 17.0)
    p_an = ForecastStochasticOptPolicy(
        (spec,),
        np.array([0]),
        np.array([17]),
        overdispersion=0.25,
        hourly_forecast=hf,
        weights=PRIMARY,
        n_samples=64,
        correlation_mode="shared_rollout",
        use_analytic=True,
    )
    p_mc = ForecastStochasticOptPolicy(
        (spec,),
        np.array([0]),
        np.array([17]),
        overdispersion=0.25,
        hourly_forecast=hf,
        weights=PRIMARY,
        n_samples=64,
        correlation_mode="shared_rollout",
        use_analytic=False,
        seed=42,
    )
    p_an.start(1)
    p_mc.start(1)
    t0 = time.perf_counter()
    q_an = int(p_an.decide(obs)[0])
    t_an_ms = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    q_mc = int(p_mc.decide(obs)[0])
    t_mc_ms = (time.perf_counter() - t1) * 1000.0
    costs = _analytic_single_period_costs(
        candidates=np.arange(0, 20, dtype=np.int64),
        mu_life=6.0,
        phi=0.25,
        shelf_life=17,
        init_stock_at_arrival=0,
        price=1.0,
        weights=PRIMARY,
    )
    assert p_an.analytic_evals == 1 and p_mc.crn_evals == 1
    print(f"B-Opt latency: analytic={t_an_ms:.3f}ms q={q_an}, mc64={t_mc_ms:.3f}ms q={q_mc}")
    assert abs(q_an - q_mc) <= 2
    assert math.isfinite(float(costs[q_an])) and math.isfinite(t_an_ms) and math.isfinite(t_mc_ms)


def test_or_baseline_fairness_and_oracle_drain(monkeypatch: pytest.MonkeyPatch) -> None:
    """All 4 OR baselines get val-tuned knobs + B1-aligned ev_d; O-Oracle gets real drain_cost."""
    from synapse_replenishment import session2_eval as s2e
    from synapse_replenishment.b_opt import (
        _cum_hourly,
        build_causal_hourly_by_decision,
        quantile_ratios_from_bundle,
    )
    from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
    from synapse_replenishment.eval_stats import build_oracle_hourly
    from synapse_replenishment.forecast import LightGBMForecaster, SeasonalMeanBaseline
    from synapse_replenishment.policies import DEFAULT_FACTOR_GRID

    sups = (SupplierSpec("morning", (6,), 8),)
    coh, th = build_synthetic_planted_cohort(
        n_stores=1,
        series_per_store=4,
        total_days=48,
        seed=17,
        train_days=24,
        fit_start_day=8,
        val_days=12,
    )
    rec = recover_demand(coh, "exposure_profile", seed=17, planted_true_hourly=th)
    sp = coh.splits
    base = SeasonalMeanBaseline.fit(coh)
    lgb = {
        "num_leaves": 7,
        "min_data_in_leaf": 5,
        "learning_rate": 0.2,
        "n_estimators": 5,
        "early_stopping_rounds": 3,
        "num_threads": 1,
        "deterministic": True,
        "verbose": -1,
    }
    b1 = LightGBMForecaster.fit(
        coh, base, "history_only", horizon_days=1, seed=17, lgb_params=lgb
    ).predict_daily_matrix(coh)
    b2 = LightGBMForecaster.fit(
        coh, base, "history_only", horizon_days=2, seed=17, lgb_params=lgb
    ).predict_daily_matrix(coh)
    bkw = {
        "bundle_gap1": b1,
        "bundle_gap2": b2,
        "tail_mean_168": base.mean_table_168,
        "suppliers": sups,
        "max_horizon_hours": 144,
    }
    va_d = build_causal_hourly_by_decision(
        start_day=sp.val_start,
        end_day=sp.eval_start,
        day_of_week_start=int(coh.dow[sp.val_start]),
        **bkw,
    )
    ev_d = build_causal_hourly_by_decision(
        start_day=sp.eval_start,
        end_day=sp.total_days,
        day_of_week_start=int(coh.dow[sp.eval_start]),
        **bkw,
    )
    or_v = build_oracle_hourly(coh, rec, base, sp.val_start, sp.eval_start)
    or_e = build_oracle_hourly(coh, rec, base, sp.eval_start, sp.total_days)
    v_obs = np.rint(np.maximum(coh.hours_sale_units[:, sp.val_start : sp.eval_start, :], 0.0)).sum(
        -1
    )
    v_pred = b1.mean[:, sp.val_start : sp.eval_start]
    v_msk = np.asarray(~coh.oos[:, sp.val_start : sp.eval_start, :].any(-1), bool)
    emp_r = np.array([0.4, 0.9, 1.3, 1.8], dtype=np.float64)
    q_rat = quantile_ratios_from_bundle(b2)
    b2_h = b2.hourly_table[sp.eval_start : sp.total_days].reshape(-1, coh.n_series)
    cc = {
        "sups": sups,
        "shelf_grid": (24, 72),
        "price": 1.0,
        "w": PRIMARY,
        "wu_v": 4,
        "wu_e": 4,
        "max_lt": 8,
        "max_sl": 72,
        "bopt_m": 8,
        "bopt_corr": "independent_daily",
        "use_an": True,
        "do_drain": True,
        "seed": 17,
        "ckpt": None,
    }
    captured: dict[str, object] = {}
    orig_build = s2e._build_base_arm_factories

    def _spy(**kwargs: object) -> object:
        captured.update(kwargs)
        built = orig_build(**kwargs)  # type: ignore[arg-type]
        captured["built"] = {name: fn() for name, fn in built}
        return built

    monkeypatch.setattr(s2e, "_build_base_arm_factories", _spy)
    args = ("exp_p1", "exposure_profile", 1, coh, rec, base)
    tail = (va_d, ev_d, or_v, or_e, q_rat, v_obs, v_pred, v_msk, emp_r, cc)
    ma1, _, _, cd1, sr1, *_ = s2e._run_cell(*args, b2_h, *tail)
    ma2, *_ = s2e._run_cell(*args, np.full_like(b2_h, 999.0), *tail)

    assert captured["k_bsp"] is not None
    assert captured["emp_weights"] is not None and captured["dual_weights"] is not None
    assert float(captured["cbs_factor"]) in DEFAULT_FACTOR_GRID  # type: ignore[arg-type]
    assert float(captured["emp_weights"].margin) in s2e._TAU_GRID  # type: ignore[attr-defined]
    assert float(captured["dual_weights"].margin) in s2e._TAU_GRID  # type: ignore[attr-defined]
    built = captured["built"]
    ev_h0 = next(iter(ev_d))
    for arm in ("BSP-low-EW", "CBS", "Emp-NV", "DualBal"):
        pol = built[arm]  # type: ignore[index]
        assert isinstance(pol, s2e._ByDecisionAdapter)
        np.testing.assert_allclose(pol._cbd[ev_h0], _cum_hourly(ev_d[ev_h0]))
        assert ma1[arm].total_cost_per_day == pytest.approx(ma2[arm].total_cost_per_day)
    assert ma1["O-Oracle"].total_cost_per_day > 0.0
    assert "O-Oracle" in cd1
    or_rows = [r for r in sr1 if r["arm"] == "O-Oracle"]
    assert or_rows and all(math.isfinite(float(r["drain_cost"])) for r in or_rows)
    assert all(float(r["drain_cost"]) > 0.0 for r in or_rows)
