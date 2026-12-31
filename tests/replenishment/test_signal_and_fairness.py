"""Tests for Phase 0/1: OR fairness, causal covariate signal, weather hard-block, workflow."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from synapse_kernel.release.objective import PRIMARY
from synapse_replenishment import session2_eval as s2e
from synapse_replenishment.b_opt import build_causal_hourly_by_decision, quantile_ratios_from_bundle
from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.eval_stats import build_oracle_hourly, cohort_from_recovered
from synapse_replenishment.forecast import (
    FORBIDDEN_WEATHER,
    CausalLeakageError,
    LightGBMForecaster,
    SeasonalMeanBaseline,
    validate_feature_columns,
)
from synapse_replenishment.manifest import StoreAssumptions, SupplierSpec
from synapse_replenishment.policies import DEFAULT_FACTOR_GRID
from synapse_replenishment.run_session2 import _build_parser
from synapse_replenishment.tape import build_store_tape

_ROOT = Path(__file__).resolve().parents[2]
_SUP = (SupplierSpec("morning", (6,), 8),)
_LGB: dict[str, Any] = {
    "num_leaves": 7, "min_data_in_leaf": 5, "learning_rate": 0.2, "n_estimators": 20,
    "early_stopping_rounds": 10, "num_threads": 1, "deterministic": True, "verbose": -1,
}
def test_all_four_or_arms_tuned_with_shelf_life_tiers_and_cbs_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All 4 OR arms receive tier_by=shelf_life_hours; CBS tunes cap_factor per tier."""
    coh, th = build_synthetic_planted_cohort(
        n_stores=1, series_per_store=4, total_days=48, seed=19,
        train_days=24, fit_start_day=8, val_days=12,
    )
    rec = recover_demand(coh, "exposure_profile", seed=19, planted_true_hourly=th)
    sp = coh.splits
    base = SeasonalMeanBaseline.fit(coh)
    b1 = LightGBMForecaster.fit(
        coh, base, "history_only", horizon_days=1, seed=19, lgb_params=_LGB
    ).predict_daily_matrix(coh)
    b2 = LightGBMForecaster.fit(
        coh, base, "history_only", horizon_days=2, seed=19, lgb_params=_LGB
    ).predict_daily_matrix(coh)
    bkw: dict[str, Any] = {
        "bundle_gap1": b1, "bundle_gap2": b2, "tail_mean_168": base.mean_table_168,
        "suppliers": _SUP, "max_horizon_hours": 192,
    }
    va_d = build_causal_hourly_by_decision(
        start_day=sp.val_start, end_day=sp.eval_start,
        day_of_week_start=int(coh.dow[sp.val_start]), **bkw,
    )
    ev_d = build_causal_hourly_by_decision(
        start_day=sp.eval_start, end_day=sp.total_days,
        day_of_week_start=int(coh.dow[sp.eval_start]), **bkw,
    )
    or_v = build_oracle_hourly(coh, rec, base, sp.val_start, sp.eval_start)
    or_e = build_oracle_hourly(coh, rec, base, sp.eval_start, sp.total_days)
    v_obs = np.rint(np.maximum(coh.hours_sale_units[:, sp.val_start : sp.eval_start, :], 0)).sum(-1)
    v_pred = b1.mean[:, sp.val_start : sp.eval_start]
    v_msk = np.asarray(~coh.oos[:, sp.val_start : sp.eval_start, :].any(-1), bool)
    emp_r, q_rat = np.array([0.4, 0.9, 1.3, 1.8]), quantile_ratios_from_bundle(b2)
    b2_h = b2.hourly_table[sp.eval_start : sp.total_days].reshape(-1, coh.n_series)
    cc: dict[str, Any] = {
        "sups": _SUP, "shelf_grid": (17, 119), "price": 1.0, "w": PRIMARY,
        "wu_v": 4, "wu_e": 4, "max_lt": 8, "max_sl": 119, "bopt_m": 8,
        "bopt_corr": "independent_daily", "use_an": True, "do_drain": False,
        "seed": 19, "ckpt": None, "covariate_mode": "history_only",
    }

    tier_calls: list[np.ndarray | None] = []
    orig_tune = s2e.tune_factors_on_validation
    def _spy_tune(*args: Any, **kwargs: Any) -> Any:
        tb = kwargs.get("tier_by")
        tier_calls.append(None if tb is None else np.asarray(tb, dtype=np.int64).copy())
        return orig_tune(*args, **kwargs)
    captured: dict[str, Any] = {}
    orig_build = s2e._build_base_arm_factories
    def _spy_build(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return orig_build(**kwargs)
    monkeypatch.setattr(s2e, "tune_factors_on_validation", _spy_tune)
    monkeypatch.setattr(s2e, "_build_base_arm_factories", _spy_build)
    s2e._run_cell(
        "fair_p1", "exposure_profile", 1, coh, rec, base, b2_h,
        va_d, ev_d, or_v, or_e, q_rat, v_obs, v_pred, v_msk, emp_r, cc,
    )
    assert len(tier_calls) == 6 and all(tc is not None for tc in tier_calls)
    for key in ("cbs_factors", "cbs_caps", "emp_taus", "dual_taus"):
        assert captured.get(key) is not None
    assert all(float(x) in DEFAULT_FACTOR_GRID for x in captured["cbs_factors"])
    assert all(float(x) in s2e._CBS_CAP_GRID for x in captured["cbs_caps"])
    assert all(float(x) in s2e._TAU_GRID for x in captured["emp_taus"])
    assert all(float(x) in s2e._TAU_GRID for x in captured["dual_taus"])
    asmp = StoreAssumptions(suppliers=_SUP, shelf_life_hours_grid=(17, 119), price=1.0)
    va_t = build_store_tape(
        coh, rec, asmp, start_day=sp.val_start, end_day=sp.eval_start,
        covariate_mode="history_only", seed=19, name="va_tier",
    )
    n_h, n_it = va_t.demand.shape
    sl = np.array([17, 17, 119, 119], dtype=np.int64)
    dem = np.zeros((n_h, n_it), dtype=np.int64)
    dem[0::24, :2] = 20  # short-life spiky -> prefers low factor/tight cap
    dem[:, 2:] = 3  # long-life steady high -> prefers high factor/higher cap
    va_2 = dataclasses.replace(va_t, demand=dem, shelf_life_hours=sl)
    init, dum = np.zeros(n_it, dtype=np.int64), np.zeros((1, n_it), dtype=np.float64)
    fcst = {k: np.full_like(v, 0.25) for k, v in va_d.items()}
    va_cbd = s2e._precomp_cbd(fcst)
    bf, bc = s2e._tune_cbs_tiered(va_2, va_cbd, _SUP, va_2.item_supplier, dum, init, PRIMARY, 2)
    assert bf[0] == bf[1] and bf[2] == bf[3] and bc[0] == bc[1] and bc[2] == bc[3]
    assert (bf[0], bc[0]) != (bf[2], bc[2])
    # Verify Emp-NV / DualBal also receive distinct optimal taus when tiers diverge.
    from synapse_kernel.release.objective import Weights
    from synapse_replenishment.policies import DualBalancingPolicy

    tau_2 = s2e.tune_factors_on_validation(
        va_2, lambda f: s2e._ByDecisionAdapter(DualBalancingPolicy(
            _SUP, va_2.item_supplier, hourly_forecast=dum,
            weights=Weights(margin=float(f[0]), beyond=0.0, carrying=PRIMARY.carrying),
            overdispersion=0.1,
        ), va_cbd),
        measured_start_hour=48, initial_on_hand=init, grid=s2e._TAU_GRID,
        tier_by=sl, weights=PRIMARY,
    )
    assert tau_2[0] == tau_2[1] and tau_2[2] == tau_2[3] and tau_2[0] != tau_2[2]


def test_c_null_runs_without_torch_and_matches_b1(monkeypatch: pytest.MonkeyPatch) -> None:
    """C-Null must run with torch blocked, match B1 bit-for-bit, and report zero alpha clipping."""
    import sys

    from synapse_replenishment.b_opt_math import OverdispersionModel
    from synapse_replenishment.env import run_tape

    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.delitem(sys.modules, "synapse_replenishment_archived_c_residual", raising=False)
    coh, th = build_synthetic_planted_cohort(
        n_stores=1, series_per_store=4, total_days=40, seed=23,
        train_days=20, fit_start_day=6, val_days=10,
    )
    rec = recover_demand(coh, "exposure_profile", seed=23, planted_true_hourly=th)
    sp = coh.splits
    base = SeasonalMeanBaseline.fit(coh)
    b1 = LightGBMForecaster.fit(
        coh, base, "history_only", horizon_days=1, seed=23, lgb_params=_LGB
    ).predict_daily_matrix(coh)
    b2 = LightGBMForecaster.fit(
        coh, base, "history_only", horizon_days=2, seed=23, lgb_params=_LGB
    ).predict_daily_matrix(coh)
    ev_d = build_causal_hourly_by_decision(
        start_day=sp.eval_start, end_day=sp.total_days,
        day_of_week_start=int(coh.dow[sp.eval_start]), bundle_gap1=b1, bundle_gap2=b2,
        tail_mean_168=base.mean_table_168, suppliers=_SUP, max_horizon_hours=192,
    )
    or_e = build_oracle_hourly(coh, rec, base, sp.eval_start, sp.total_days)
    asmp = StoreAssumptions(suppliers=_SUP, shelf_life_hours_grid=(17, 119), price=1.0)
    ev_t = build_store_tape(
        coh, rec, asmp, start_day=sp.eval_start, end_day=sp.total_days,
        covariate_mode="history_only", seed=23, name="ev_notorch",
    )
    ones = np.ones(coh.n_series, dtype=np.float64)
    arms = dict(s2e._build_base_arm_factories(
        eval_tape=ev_t, baseline=base, k_a=ones, k_b1=ones, k_oracle=ones,
        eval_by_dec=ev_d, oracle_eval_h=or_e, q_ratios=quantile_ratios_from_bundle(b2),
        overdisp=OverdispersionModel(
            global_phi=0.1, stratum_phi={}, stratum_counts={}, stratify_by="global",
            item_phi=np.full(coh.n_series, 0.1), daily_ar1_rho=0.0,
        ),
        emp_resids=np.array([0.8, 1.0, 1.2]), emp_x_max=np.full(coh.n_series, 10.0),
        weights=PRIMARY, bopt_samples=4, bopt_corr_mode="independent_daily",
        bopt_use_analytic=True, seed=23,
    ))
    from synapse_replenishment.env import V2Config

    cfg = V2Config()
    init = np.zeros(coh.n_series, dtype=np.int64)
    p_b1, p_cn = arms["B1"](), arms["C-Null"]()
    out_b1 = run_tape(ev_t, p_b1, measured_start_hour=24, initial_on_hand=init, config=cfg)
    out_cn = run_tape(ev_t, p_cn, measured_start_hour=24, initial_on_hand=init, config=cfg)
    assert np.array_equal(out_b1.decisions, out_cn.decisions)
    diag = p_cn.diagnostics()  # type: ignore[attr-defined]
    assert diag == {
        "override_rate": 0.0, "pack_rounded_rate": 0.0,
        "alpha_bound_rate": 0.0, "alpha_mean": 1.0,
    }


def test_promo_known_changes_predictions_while_history_only_ignores() -> None:
    """Flipping discount/activity_flag shifts promo_known_hypothetical only, never history_only."""
    coh, _ = build_synthetic_planted_cohort(
        n_stores=2, series_per_store=8, total_days=48, seed=31,
        train_days=28, fit_start_day=6, val_days=10,
    )
    rng = np.random.default_rng(31)
    act = (rng.random((coh.n_series, coh.n_days)) < 0.4).astype(np.int64)
    disc = np.where(act == 1, 0.65, 1.0).astype(np.float64)
    # Strongly lift sales on promo days so LGBM learns discount/activity signal.
    sales = coh.hours_sale_units.copy() * np.where(act == 1, 2.5, 0.7)[:, :, None]
    coh_sig = dataclasses.replace(coh, hours_sale_units=sales, activity_flag=act, discount=disc)
    base = SeasonalMeanBaseline.fit(coh_sig)

    m_hist = LightGBMForecaster.fit(
        coh_sig, base, "history_only", horizon_days=1, seed=31, lgb_params=_LGB
    )
    m_promo = LightGBMForecaster.fit(
        coh_sig, base, "promo_known_hypothetical", horizon_days=1, seed=31, lgb_params=_LGB
    )
    ev = coh_sig.splits.eval_start
    act_flip = act.copy()
    act_flip[:, ev:] = 1 - act_flip[:, ev:]
    disc_flip = np.where(act_flip == 1, 0.65, 1.0).astype(np.float64)
    coh_flip = dataclasses.replace(coh_sig, activity_flag=act_flip, discount=disc_flip)

    np.testing.assert_array_equal(
        m_hist.predict_daily_matrix(coh_sig).mean[:, ev:],
        m_hist.predict_daily_matrix(coh_flip).mean[:, ev:],
    )
    diff = np.abs(
        m_promo.predict_daily_matrix(coh_sig).mean[:, ev:]
        - m_promo.predict_daily_matrix(coh_flip).mean[:, ev:]
    )
    assert float(diff.max()) > 0.1
    parsed = _build_parser().parse_args(["--covariate-mode", "promo_known_hypothetical"])
    assert parsed.covariate_mode == "promo_known_hypothetical"
    assert _build_parser().parse_args([]).covariate_mode is None


def test_realized_weather_blocked_in_all_modes_and_mnar_not_double_dropped() -> None:
    """Realized weather fails in weather_lag1_ablation; lag1 weather allowed only there at h=1."""
    for col in FORBIDDEN_WEATHER:
        with pytest.raises(CausalLeakageError):
            validate_feature_columns([col], "weather_lag1_ablation")
    with pytest.raises(CausalLeakageError):
        validate_feature_columns(["precpt_lag1"], "promo_known_hypothetical")
    with pytest.raises(CausalLeakageError):
        validate_feature_columns(["temp_lag1"], "history_only")
    with pytest.raises(CausalLeakageError):
        validate_feature_columns(["precpt_lag1"], "weather_lag1_ablation", horizon_days=2)
    validate_feature_columns(["precpt_lag1", "temp_lag1"], "weather_lag1_ablation", horizon_days=1)

    coh, th = build_synthetic_planted_cohort(
        n_stores=2, series_per_store=6, total_days=48, seed=41,
        train_days=28, fit_start_day=6, val_days=10,
    )
    rec = recover_demand(coh, "exposure_profile", seed=41, planted_true_hourly=th)
    c_fit = cohort_from_recovered(coh, rec, clear_oos=True)
    m = LightGBMForecaster.fit(
        c_fit, SeasonalMeanBaseline.fit(c_fit), "weather_lag1_ablation",
        horizon_days=1, seed=41, lgb_params=_LGB,
    )
    assert m.diagnostics["mnar_complete_case_conditioning"] is False
    assert m.diagnostics["mnar_fit_dropped_rows"] == 0
    assert m.diagnostics["mnar_val_dropped_rows"] == 0


def test_workflow_yaml_budget_triggers_and_explicit_skip() -> None:
    """Workflow stays workflow_dispatch-only, no paths:, 18+12=30 min, explicit skip message."""
    wf_path = _ROOT / ".github" / "workflows" / "replenishment-scale.yml"
    raw = wf_path.read_text(encoding="utf-8")
    doc = yaml.safe_load(raw)
    triggers = doc.get(True, doc.get("on"))
    assert isinstance(triggers, dict) and list(triggers.keys()) == ["workflow_dispatch"]
    assert "paths" not in triggers["workflow_dispatch"]
    assert "paths-ignore" not in triggers["workflow_dispatch"]
    jobs = doc["jobs"]
    assert set(jobs.keys()) == {"frn-signal", "darkstore-hardsuite"}
    m_sig = jobs["frn-signal"]["timeout-minutes"]
    m_ds = jobs["darkstore-hardsuite"]["timeout-minutes"]
    assert m_sig == 18 and m_ds == 12 and m_sig + m_ds == 30
    cmd = "python -m synapse_darkstore.eval_suite --reps 30 --output-dir artifacts/darkstore"
    assert cmd in raw and "SKIPPED_NO_CREDENTIALS" in raw
