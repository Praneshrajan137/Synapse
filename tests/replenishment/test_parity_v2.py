"""Parity v2 regressions: FFT PMF, 96h cliff, 168h clamp, conservation, L2, baselines, KG-0."""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from synapse_kernel.release.objective import PRIMARY
from synapse_replenishment.b_opt import (
    ForecastStochasticOptPolicy,
    build_causal_hourly_by_decision,
    convolve_discrete_pmfs,
    convolve_with_common_shock,
    exact_nb_pmf,
)
from synapse_replenishment.censoring import build_synthetic_planted_cohort, recover_demand
from synapse_replenishment.env import V2Config, run_common_tail_drain, run_tape
from synapse_replenishment.eval_stats import paired_store_mde
from synapse_replenishment.manifest import StoreAssumptions, SupplierSpec
from synapse_replenishment.metrics import (
    evaluate_outcome,
    monotone_age_salvage_cost,
    terminal_sensitivity_triple,
)
from synapse_replenishment.policies import (
    BSPLowEWPolicy,
    CappedBaseStockPolicy,
    DualBalancingPolicy,
    EmpiricalNewsvendorPolicy,
    WasteAwareStaticPolicy,
)
from synapse_replenishment.tape import ScenarioTape, build_store_tape, corrupt_after


def _load_crt() -> object:
    import sys

    name = "c_residual_trainer"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        name, Path("archive/replenishment_benchmarks/c_residual_trainer.py")
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


compute_counterfactual_action_costs = _load_crt().compute_counterfactual_action_costs  # type: ignore[attr-defined]


def _discrete_mean_var(pmf: np.ndarray) -> tuple[float, float]:
    d = np.arange(pmf.shape[0], dtype=np.float64)
    mu = float(np.dot(d, pmf))
    var = float(np.dot(((d - mu) ** 2), pmf))
    return mu, var


def test_cross_midnight_fft_pmf_vs_naive_shape_sum_and_common_shock() -> None:
    day_mus = (10.0, 10.0)
    phi = 0.2
    pmfs = [exact_nb_pmf(m, phi) for m in day_mus]
    conv = convolve_discrete_pmfs(pmfs)
    assert float(conv.sum()) == pytest.approx(1.0, abs=1e-12)
    assert bool((conv >= 0.0).all())
    mu_ind, var_ind = _discrete_mean_var(conv)
    # Independent days: E=20, Var = (10 + 0.2*100) + (10 + 0.2*100) = 60.
    assert mu_ind == pytest.approx(20.0, abs=0.05)
    assert var_ind == pytest.approx(60.0, abs=0.5)

    # Shared shock (Gamma-Poisson quadrature): Var = 20 + 0.2 * 20^2 = 100.
    shared = convolve_with_common_shock(day_mus, phi)
    mu_sh, var_sh = _discrete_mean_var(shared)
    assert mu_sh == pytest.approx(20.0, abs=0.1)
    assert var_sh == pytest.approx(100.0, abs=1.5)
    assert var_sh > var_ind

    # Naive shape-summing Gamma(2/phi, phi) with heterogeneous scales understates Var.
    # For independent days (2, 18), true Var = 2 + 18 + 0.2*(4 + 324) = 85.6,
    # whereas collapsing into NB(20, phi/2) gives 20 + 0.1*400 = 60.0 (< 85.6!).
    hetero = convolve_discrete_pmfs([exact_nb_pmf(2.0, phi), exact_nb_pmf(18.0, phi)])
    _, var_hetero = _discrete_mean_var(hetero)
    naive_var = 20.0 + (phi / 2.0) * (20.0**2)
    assert var_hetero == pytest.approx(85.6, abs=1.0)
    assert naive_var < var_hetero - 20.0


def test_96h_cliff_regression_raises_and_156h_charges_waste() -> None:
    cohort, _ = build_synthetic_planted_cohort(
        n_stores=1,
        series_per_store=2,
        total_days=28,
        seed=51,
        train_days=20,
        fit_start_day=2,
        val_days=4,
    )
    rec = recover_demand(
        cohort,
        "synthetic_planted",
        seed=51,
        planted_true_hourly=cohort.hours_sale_units.astype(np.int64),
    )
    sup = (SupplierSpec("chilled_morning", (5,), 12),)

    for shelf_h in (85, 119):  # lead+shelf = 97h and 131h (> 96h)
        assump = StoreAssumptions(suppliers=sup, shelf_life_hours_grid=(shelf_h,), case_pack=1)
        tape = build_store_tape(
            cohort,
            rec,
            assump,
            start_day=0,
            end_day=20,
            covariate_mode="history_only",
            seed=51,
            name=f"cliff_{shelf_h}",
        )
        n_items = tape.demand.shape[1]
        init = np.zeros(n_items, dtype=np.int64)
        hf = np.full((tape.demand.shape[0], n_items), 0.1, dtype=np.float64)

        with pytest.raises(ValueError, match="rollout_hours"):
            compute_counterfactual_action_costs(
                tape,
                initial_on_hand=init,
                fit_start_hour=0,
                train_end_hour=20 * 24,
                rollout_hours=96,
                b1_factors=np.ones(n_items),
                hourly_forecast=hf,
                enforce_case_pack=False,
            )

        # Explicit opt-in for M1 disambiguation succeeds.
        ds_short = compute_counterfactual_action_costs(
            tape,
            initial_on_hand=init,
            fit_start_hour=0,
            train_end_hour=20 * 24,
            rollout_hours=96,
            allow_truncated_rollout=True,
            b1_factors=np.ones(n_items),
            hourly_forecast=hf,
            enforce_case_pack=False,
        )
        assert ds_short.rollout_hours == 96

        # Full 156h rollout succeeds without opt-in and charges post-96h expiry waste.
        ds_long = compute_counterfactual_action_costs(
            tape,
            initial_on_hand=init,
            fit_start_hour=0,
            train_end_hour=20 * 24,
            rollout_hours=156,
            b1_factors=np.ones(n_items),
            hourly_forecast=hf,
            enforce_case_pack=False,
        )
        assert ds_long.rollout_hours == 156
        assert ds_long.costs.shape[0] > 0


def test_168h_clamp_regression_sees_demand_in_hours_168_to_179() -> None:
    from synapse_replenishment.forecast import QUANTILE_KEYS, ForecastBundle

    # Build a synthetic forecast bundle with strong positive demand on days 7-8 (hours 168..215).
    n_series, n_days = 1, 12
    hourly = np.zeros((n_days, 24, n_series), dtype=np.float64)
    hourly[7, :, 0] = 5.0
    hourly[8, :, 0] = 5.0
    mean = hourly.sum(axis=1).T
    bundle = ForecastBundle(
        mean=mean,
        quantiles={k: mean.copy() for k in QUANTILE_KEYS},
        hourly_table=hourly,
        horizon_days=1,
        covariate_mode="history_only",
        feature_names=(),
    )
    sup = (SupplierSpec("chilled_morning", (5,), 12),)
    by_dec = build_causal_hourly_by_decision(
        bundle_gap1=bundle,
        bundle_gap2=bundle,
        tail_mean_168=np.full((168, 1), 3.0, dtype=np.float64),
        suppliers=sup,
        start_day=0,
        end_day=3,
        day_of_week_start=0,
        shelf_life_hours=np.array([119], dtype=np.int64),
    )
    sample_win = next(iter(by_dec.values()))
    assert sample_win.shape[0] >= 179
    assert float(sample_win[168:179].sum()) > 0.0
    np.testing.assert_allclose(sample_win[168:179], 3.0)

    # ForecastStochasticOptPolicy rejects an undersized window rather than silently clamping to 0.
    short_hf = np.full((100, 1), 1.0, dtype=np.float64)
    pol = ForecastStochasticOptPolicy(
        sup,
        np.array([0], dtype=np.int64),
        np.array([119], dtype=np.int64),
        overdispersion=0.05,
        hourly_forecast=short_hf,
        n_samples=8,
        use_analytic_when_exact=False,
    )
    tape = ScenarioTape(
        name="clamp168",
        demand=np.zeros((48, 1), dtype=np.int64),
        shelf_life_hours=np.array([119], dtype=np.int64),
        suppliers=sup,
        item_supplier=np.array([0], dtype=np.int64),
        case_pack=np.array([1], dtype=np.int64),
        item_names=("s0",),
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
    with pytest.raises(ValueError, match="horizon|window|clamp|exceeds"):
        run_tape(
            tape,
            pol,
            measured_start_hour=0,
            initial_on_hand=np.array([0], dtype=np.int64),
            config=V2Config(enforce_case_pack=True),
        )


def test_open_order_conservation_drain_out_and_monotone_age_salvage() -> None:
    sup = (SupplierSpec("chilled_morning", (5,), 12),)
    hours = 120
    n_items = 1
    demand = np.full((hours, n_items), 1, dtype=np.int64)
    tape = ScenarioTape(
        name="drain_test",
        demand=demand,
        shelf_life_hours=np.array([48], dtype=np.int64),
        suppliers=sup,
        item_supplier=np.array([0], dtype=np.int64),
        case_pack=np.array([2], dtype=np.int64),
        item_names=("s0",),
        store_ids=np.array([1], dtype=np.int64),
        prices=np.array([2.0], dtype=np.float64),
        arrival_override=None,
        data_quality_ok=np.ones((hours, n_items), dtype=bool),
        day_of_week_start=0,
        known_dow=np.arange(hours // 24, dtype=np.int64) % 7,
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="synthetic_planted",
        covariate_mode="history_only",
    )
    # Run short enough that an order placed near horizon end has due >= horizon.
    short_tape = ScenarioTape(
        name="open_end",
        demand=demand[:24],
        shelf_life_hours=tape.shelf_life_hours,
        suppliers=sup,
        item_supplier=tape.item_supplier,
        case_pack=tape.case_pack,
        item_names=tape.item_names,
        store_ids=tape.store_ids,
        prices=tape.prices,
        arrival_override=None,
        data_quality_ok=np.ones((24, 1), dtype=bool),
        day_of_week_start=0,
        known_dow=np.array([0], dtype=np.int64),
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="synthetic_planted",
        covariate_mode="history_only",
    )
    static_pol = WasteAwareStaticPolicy(
        sup, tape.item_supplier, np.full((168, 1), 2.0), np.ones((1, 6))
    )
    out_short = run_tape(
        short_tape,
        static_pol,
        measured_start_hour=0,
        initial_on_hand=np.array([0], dtype=np.int64),
        config=V2Config(enforce_case_pack=False),
    )
    assert out_short.conserved is True
    assert int(out_short.end_on_order[0]) > 0
    assert int(out_short.ordered_total[0]) == int(
        out_short.received_all[0] + out_short.end_on_order[0]
    )
    assert int(out_short.end_age_vectors.sum()) == int(out_short.end_on_hand[0])

    # Common-tail drain-out conservation.
    tail_pol = WasteAwareStaticPolicy(
        sup, tape.item_supplier, np.full((168, 1), 1.0), np.ones((1, 6))
    )
    out_drain = run_common_tail_drain(
        tape,
        static_pol,
        tail_pol,
        measured_start_hour=0,
        initial_on_hand=np.array([2], dtype=np.int64),
        decision_end_hour=48,
        drain_hours=60,  # >= 12 + 48
        config=V2Config(enforce_case_pack=False),
    )
    assert out_drain.conserved is True

    # Monotone age-salvage orientation: col 0 = oldest (<=24h), col L-1 = freshest.
    # For V2Outcome with end_age_vectors = [[10, 0]] (all expiring) vs [[0, 10]] (all fresh),
    # expiring stock MUST incur strictly higher write-off at gamma_0 = 1.0!
    from dataclasses import replace

    out_old = replace(out_short, end_age_vectors=np.array([[10, 0]], dtype=np.int64))
    out_fresh = replace(out_short, end_age_vectors=np.array([[0, 10]], dtype=np.int64))
    w_old = monotone_age_salvage_cost(out_old, unit_costs=[1.0], gamma_0=1.0)
    w_fresh = monotone_age_salvage_cost(out_fresh, unit_costs=[1.0], gamma_0=1.0)
    assert w_old > w_fresh
    assert w_fresh == pytest.approx(0.0)
    assert w_old == pytest.approx(10.0)

    triple = terminal_sensitivity_triple(short_tape, out_short, measured_days=1.0, weights=PRIMARY)
    assert triple["monotone_age_salvage"]["gamma_0"] >= triple["monotone_age_salvage"]["gamma_1"]


def test_l2_penalty_second_moment_bimodal_regression() -> None:
    import torch

    alpha_grid = torch.tensor([0.5, 1.0, 1.5], dtype=torch.float32)
    probs = torch.tensor([[0.5, 0.0, 0.5]], dtype=torch.float32)
    # Old buggy formula: (E[alpha] - 1)^2 = (1.0 - 1.0)^2 = 0.0.
    buggy = ((probs * alpha_grid).sum(dim=-1) - 1.0).pow(2).mean().item()
    # True second moment in learned_policy.py: E[(alpha - 1)^2] = 0.5*0.25 + 0.5*0.25 = 0.25.
    exact = (probs * ((alpha_grid - 1.0) ** 2)).sum(dim=-1).mean().item()
    assert buggy == pytest.approx(0.0)
    assert exact == pytest.approx(0.25)

    # Confirm archived c_residual_trainer.py uses the second-moment formula (not expected_alpha).
    src = Path("archive/replenishment_benchmarks/c_residual_trainer.py").read_text(encoding="utf-8")
    compact = "".join(src.split())
    assert "(probs*((at-1.0)**2)).sum(dim=-1).mean()" in compact
    assert "((expected_alpha-1.0)**2)" not in compact


def test_waste_share_nan_when_sold_zero_and_wasted_positive() -> None:
    sup = (SupplierSpec("morning", (6,), 8),)
    tape = ScenarioTape(
        name="zero_sold_waste",
        demand=np.zeros((48, 1), dtype=np.int64),
        shelf_life_hours=np.array([24], dtype=np.int64),
        suppliers=sup,
        item_supplier=np.array([0], dtype=np.int64),
        case_pack=np.array([1], dtype=np.int64),
        item_names=("s0",),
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
    out = run_tape(
        tape,
        WasteAwareStaticPolicy(sup, tape.item_supplier, np.zeros((168, 1)), np.ones((1, 6))),
        measured_start_hour=0,
        initial_on_hand=np.array([5], dtype=np.int64),
    )
    assert int(out.sold[0]) == 0
    assert int(out.wasted[0]) == 5
    metrics = evaluate_outcome(tape, out, arm="zero_sold", measured_days=2.0)
    assert math.isnan(metrics.waste_share)


def test_new_baselines_pack_moq_conservation_and_no_future_peeking() -> None:
    sup = (SupplierSpec("morning", (6,), 8),)
    hours = 120
    rng = np.random.default_rng(77)
    demand = rng.poisson(2.0, size=(hours, 2)).astype(np.int64)
    tape_clean = ScenarioTape(
        name="bl_clean",
        demand=demand,
        shelf_life_hours=np.array([48, 72], dtype=np.int64),
        suppliers=sup,
        item_supplier=np.array([0, 0], dtype=np.int64),
        case_pack=np.array([4, 4], dtype=np.int64),
        item_names=("a", "b"),
        store_ids=np.array([1, 2], dtype=np.int64),
        prices=np.array([1.0, 2.0], dtype=np.float64),
        arrival_override=None,
        data_quality_ok=np.ones((hours, 2), dtype=bool),
        day_of_week_start=0,
        known_dow=np.arange(hours // 24, dtype=np.int64) % 7,
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="synthetic_planted",
        covariate_mode="history_only",
    )
    cutoff_h = 48
    tape_corrupt = corrupt_after(tape_clean, cutoff_hour=cutoff_h, seed=999)
    hf = np.full((hours + 48, 2), 0.15, dtype=np.float64)
    init = np.array([4, 4], dtype=np.int64)
    cfg = V2Config(enforce_case_pack=True, record_decisions=True)

    factories = {
        "BSP-low-EW": lambda: BSPLowEWPolicy(
            sup, tape_clean.item_supplier, hourly_forecast=hf, overdispersion=0.1, moq=4
        ),
        "CBS": lambda: CappedBaseStockPolicy(
            sup, tape_clean.item_supplier, hourly_forecast=hf, moq=4
        ),
        "Emp-NV": lambda: EmpiricalNewsvendorPolicy(
            sup,
            tape_clean.item_supplier,
            hourly_forecast=hf,
            residual_multipliers=np.array([0.5, 1.0, 1.5, 2.0]),
            x_max=np.array([20.0, 20.0]),
            moq=4,
        ),
        "DualBal": lambda: DualBalancingPolicy(
            sup, tape_clean.item_supplier, hourly_forecast=hf, overdispersion=0.1, moq=4
        ),
    }
    for name, fn in factories.items():
        oc = run_tape(tape_clean, fn(), measured_start_hour=0, initial_on_hand=init, config=cfg)
        ox = run_tape(tape_corrupt, fn(), measured_start_hour=0, initial_on_hand=init, config=cfg)
        assert oc.conserved is True, name
        for d in oc.decisions:
            assert d.projected_order == 0 or (d.projected_order >= 4 and d.projected_order % 4 == 0)
        early_c = [d for d in oc.decisions if d.hour <= cutoff_h]
        early_x = [d for d in ox.decisions if d.hour <= cutoff_h]
        assert early_c == early_x, f"{name} peeked past cutoff_h"


def test_paired_store_mde_helper() -> None:
    mde_rows = paired_store_mde(sigma_store_rel=0.04, holm_family_size=4)
    assert len(mde_rows) == 5
    for row in mde_rows:
        assert row["required_stores_holm"] >= row["required_stores_single"]
    assert mde_rows[0]["required_stores_holm"] >= mde_rows[-1]["required_stores_holm"]


def test_notebook_json_no_raw_bang_and_workflow_yaml_valid() -> None:
    nb_path = Path("notebooks/replenishment_v2_scale.ipynb")
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    for idx, cell in enumerate(nb["cells"]):
        if cell.get("cell_type") != "code":
            continue
        for line in cell.get("source", []):
            assert not line.lstrip().startswith("!"), f"raw !cmd in cell {idx}: {line!r}"

    wf_path = Path(".github/workflows/replenishment-scale.yml")
    wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    on_block = wf.get("on", wf.get(True))
    assert list(on_block.keys()) == ["workflow_dispatch"]
    assert "paths" not in on_block.get("workflow_dispatch", {})
    assert wf["permissions"] == {"contents": "read"}


def test_p0_p1_p2_skeptic_regressions() -> None:
    # P0 #3: convolve_with_common_shock at phi=3.0 (shape=1/3 < 0.5) must match Var=690.00.
    for phi, exp_var in ((0.005, 16.125), (0.5, 127.5), (3.0, 690.0)):
        pmf = convolve_with_common_shock((10.0, 5.0), phi)
        assert float(pmf.sum()) == pytest.approx(1.0, abs=1e-10)
        mu, var = _discrete_mean_var(pmf)
        assert mu == pytest.approx(15.0, abs=0.2)
        assert abs(var - exp_var) / exp_var < 0.01

    # P0 #4: run_session2.py primary_verdict_metric='drain_cost' when eval_drain_out=True,
    # preserves raw_cost_verdicts / zs_cost_verdicts, and _holm_adjust_paired_bca works cleanly.
    from synapse_replenishment.run_session2 import _holm_adjust_paired_bca

    rs2_src = Path("synapse_replenishment/run_session2.py").read_text(encoding="utf-8")
    assert '"primary_verdict_metric": "drain_cost" if do_drain else "raw_cost"' in rs2_src
    assert '"raw_cost_verdicts":' in rs2_src
    assert '"zs_cost_verdicts":' in rs2_src
    holm_out = _holm_adjust_paired_bca(
        {
            "win": ({1: 10.0, 2: 11.0, 3: 10.5, 4: 11.5}, {1: 5.0, 2: 6.0, 3: 5.5, 4: 6.5}),
            "tie": ({1: 10.0, 2: 10.0, 3: 10.0, 4: 10.0}, {1: 10.0, 2: 10.0, 3: 10.0, 4: 10.0}),
        },
        seed=42,
    )
    assert holm_out["method"] == "paired_bca_proof_holm"
    assert holm_out["hypotheses"]["win"]["holm_rejected_025"] is True
    assert holm_out["hypotheses"]["tie"]["holm_rejected_025"] is False

    # P1 #7: session2_gate genuinely gates on use_holm=True & uses normalized waste ratio CVaR95.
    from synapse_replenishment.metrics import StoreMetrics, session2_gate

    def _sm(arm: str, store_costs: dict[int, float], waste_ratio: float) -> StoreMetrics:
        tot = sum(store_costs.values()) / len(store_costs)
        return StoreMetrics(
            arm=arm,
            censoring_mode="synthetic_planted",
            case_pack=1,
            total_cost_per_day=tot,
            terminal_adj_cost_salvage_unit=tot,
            terminal_adj_cost_zero_salvage=tot,
            waste_units=1,
            waste_share=0.1,
            waste_cost_per_day=tot * waste_ratio,
            lost_units=1,
            lost_cost_per_day=tot * 0.1,
            holding_cost_per_day=0.0,
            fill_rate=0.95,
            osa_rate=0.95,
            turnover=1.0,
            fresh_case_cover_mean=0.5,
            fcc_gt_1_share=0.0,
            fallback_count=0,
            clipped_count=0,
            constraint_violations=0,
            per_store_cost=store_costs,
            per_store_fill={k: 0.95 for k in store_costs},
            per_store_waste={k: 0.1 for k in store_costs},
            waste_cvar95=tot * waste_ratio,
            per_store_waste_cost={k: v * waste_ratio for k, v in store_costs.items()},
            waste_cost_ratio_cvar95=waste_ratio,
            per_store_waste_cost_ratio={k: waste_ratio for k in store_costs},
        )

    base_sc = {i: 100.0 for i in range(1, 9)}
    # Peer arms sit at null/worse (101.0) so B1 faces strict Holm step-1 alpha=0.025/5=0.005.
    cand_sc = {1: 88.0, 2: 89.0, 3: 90.0, 4: 92.0, 5: 93.0, 6: 94.0, 7: 95.0, 8: 105.0}
    gate_arms = {
        "A": _sm("A", base_sc, 0.10),
        "B1": _sm("B1", cand_sc, 0.12),
        "CBS": _sm("CBS", {i: 101.0 for i in range(1, 9)}, 0.10),
        "Emp-NV": _sm("Emp-NV", {i: 101.0 for i in range(1, 9)}, 0.10),
        "DualBal": _sm("DualBal", {i: 101.0 for i in range(1, 9)}, 0.10),
        "B-Opt": _sm("B-Opt", {i: 101.0 for i in range(1, 9)}, 0.10),
    }
    g_no_holm = session2_gate(gate_arms, use_holm=False, resamples=2000, delta_waste=0.05)
    g_holm = session2_gate(gate_arms, use_holm=True, resamples=2000, delta_waste=0.05)
    assert g_holm["delta_waste_metric"] == "waste_cost_ratio_cvar95"
    assert g_no_holm["causal_beats_A"] is True
    assert g_holm["causal_beats_A"] is False
    assert g_holm["holm_rejected"] == []

    # P1 #10: _update_soldout_ema_state does not double-subtract FIFO-sold expiring units.
    from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Observation
    from synapse_replenishment.session2_eval import _load_c_residual

    _update_soldout_ema_state = _load_c_residual()._update_soldout_ema_state

    prev_qty = np.array([[4, 0]], dtype=np.int64)
    prev_hte = np.array([[10, -1]], dtype=np.int64)
    obs_sold_exp = V2Observation(
        hour_of_day=12,
        day_of_week=0,
        deciding=np.array([True]),
        sales=np.full((12, 1), 0, dtype=np.int64),
        receipts=np.zeros((13, 1), dtype=np.int64),
        on_hand=np.array([[0, 0]], dtype=np.int64),
        hours_to_expiry=np.array([[-1, -1]], dtype=np.int64),
        open_qty=np.zeros((1, OPEN_ORDER_SLOTS), dtype=np.int64),
        open_age_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        landed_lead_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        case_pack=np.array([1], dtype=np.int64),
        data_quality_ok=np.array([True]),
    )
    sales_4 = np.zeros((12, 1), dtype=np.int64)
    sales_4[0, 0] = 4  # All 4 expiring units sold cleanly before expiry!
    obs_sold_exp = V2Observation(
        hour_of_day=obs_sold_exp.hour_of_day,
        day_of_week=obs_sold_exp.day_of_week,
        deciding=obs_sold_exp.deciding,
        sales=sales_4,
        receipts=obs_sold_exp.receipts,
        on_hand=obs_sold_exp.on_hand,
        hours_to_expiry=obs_sold_exp.hours_to_expiry,
        open_qty=obs_sold_exp.open_qty,
        open_age_hours=obs_sold_exp.open_age_hours,
        landed_lead_hours=obs_sold_exp.landed_lead_hours,
        case_pack=obs_sold_exp.case_pack,
        data_quality_ok=obs_sold_exp.data_quality_ok,
    )
    ema_new, _, _, _ = _update_soldout_ema_state(
        obs_sold_exp,
        zero_ema=np.zeros(1, dtype=np.float64),
        prev_oh=np.array([4], dtype=np.int64),
        prev_qty=prev_qty,
        prev_hte=prev_hte,
        has_prev=True,
    )
    assert float(ema_new[0]) > 0.0  # True stockout via sales, NOT misclassified as expiry!

    # P2: EmpiricalNewsvendorPolicy clamps post-pack-rounding orders <= floor(x_max).
    sup = (SupplierSpec("morning", (6,), 8),)
    emp_pol = EmpiricalNewsvendorPolicy(
        sup,
        np.array([0, 0], dtype=np.int64),
        hourly_forecast=np.full((72, 2), 1.0, dtype=np.float64),
        residual_multipliers=np.array([1.0, 2.0]),
        x_max=np.array([10.0, 4.0]),
    )
    emp_pol.start(2)
    emp_obs = V2Observation(
        hour_of_day=22,
        day_of_week=0,
        deciding=np.array([True, True]),
        sales=np.zeros((0, 2), dtype=np.int64),
        receipts=np.zeros((0, 2), dtype=np.int64),
        on_hand=np.zeros((2, 1), dtype=np.int64),
        hours_to_expiry=np.full((2, 1), -1, dtype=np.int64),
        open_qty=np.zeros((2, OPEN_ORDER_SLOTS), dtype=np.int64),
        open_age_hours=np.full((2, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        landed_lead_hours=np.full((2, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        case_pack=np.array([6, 6], dtype=np.int64),
        data_quality_ok=np.array([True, True]),
    )
    orders = emp_pol.decide(emp_obs)
    assert int(orders[0]) <= 10 and int(orders[0]) % 6 == 0
    assert int(orders[1]) == 0
