"""CLI runner for Synapse Replenishment v2 Session 2 (lean eval, optional C-Residual ckpt)."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import logging
import math
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_replenishment.b_opt import (
    CorrelationMode,
    ForecastStochasticOptPolicy,
    OverdispersionModel,
    _pad_hourly,
    build_causal_hourly_by_decision,
    fit_overdispersion,
    quantile_ratios_from_bundle,
)
from synapse_replenishment.c_residual import (
    DEFAULT_ALPHA_GRID,
    DeepStockResidualPolicy,
    make_residual_policy_from_checkpoint,
)
from synapse_replenishment.censoring import (
    RecoveredDemand,
    build_synthetic_planted_cohort,
    recover_demand,
)
from synapse_replenishment.decision_card import build_decision_card, write_decision_card
from synapse_replenishment.env import (
    DecisionRecord,
    V2Config,
    V2Policy,
    initial_stock_from_means,
    run_common_tail_drain,
    run_tape,
)
from synapse_replenishment.eval_stats import (
    EXPLORATORY_LABEL,
    assert_same_orders,
    build_oracle_hourly,
    canonical_json,
    cohort_from_recovered,
    compute_warmup_days,
    evaluate_band_sensitivity,
    extract_dataset_settings,
    holm_adjust_paired_bca,
    parse_suppliers,
    parse_weights,
    per_store_rows_for_arm,
    render_summary_md,
    slice_bundle,
    store_metric_verdict,
    write_csv,
    write_json,
)
from synapse_replenishment.forecast import LightGBMForecaster, SeasonalMeanBaseline
from synapse_replenishment.manifest import (
    ATTRIBUTION,
    PINNED_REVISION,
    CohortData,
    StoreAssumptions,
    assert_holdout_access_allowed,
    download_freshretailnet,
    load_cohort,
    load_config,
)
from synapse_replenishment.metrics import StoreMetrics, evaluate_outcome, get_peak_rss_mb
from synapse_replenishment.policies import (
    DEFAULT_FACTOR_GRID,
    HOURS_PER_DAY,
    BSPLowEWPolicy,
    CappedBaseStockPolicy,
    DualBalancingPolicy,
    EmpiricalNewsvendorPolicy,
    WasteAwareForecastPolicy,
    WasteAwareStaticPolicy,
    tune_factors_on_validation,
)
from synapse_replenishment.tape import ScenarioTape, build_store_tape

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from synapse_kernel.release.objective import Weights

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
SESSION2_MODES: Final = ("exposure_profile", "synthetic_planted")
SESSION2_CASE_PACKS: Final = (1, 6)
WEIGHTS_GRIDS: Final = ("primary", "band")
_store_metric_verdict = store_metric_verdict
_holm_adjust_paired_bca = holm_adjust_paired_bca


def _git_sha(root: Path) -> str:
    try:
        cmd = ["git", "rev-parse", "HEAD"]
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=10)
        return p.stdout.strip() if p.returncode == 0 else "unknown"
    except OSError:
        return "unknown"


def _drain_tape(tape: ScenarioTape, tail_168: F64, drain_h: int) -> ScenarioTape:
    d_days = max(1, math.ceil(drain_h / HOURS_PER_DAY))
    ext_h, n_it, sh = d_days * HOURS_PER_DAY, tape.demand.shape[1], int(tape.demand.shape[0])
    idx = (tape.day_of_week_start * HOURS_PER_DAY + sh + np.arange(ext_h)) % 168
    t_dem = np.rint(np.maximum(tail_168[idx, :], 0.0)).astype(np.int64)
    t_dow = ((tape.day_of_week_start + sh // HOURS_PER_DAY) + np.arange(d_days)) % 7
    tb = np.zeros((ext_h, n_it), dtype=bool)
    sf = np.concatenate([tape.stockout_flags, tb], 0) if tape.stockout_flags is not None else None
    cm = np.concatenate([tape.censored_mask, tb], 0) if tape.censored_mask is not None else None
    return dataclasses.replace(
        tape,
        name=f"{tape.name}_drain",
        demand=np.concatenate([tape.demand, t_dem], 0),
        data_quality_ok=np.concatenate([tape.data_quality_ok, np.ones((ext_h, n_it), bool)], 0),
        known_dow=np.concatenate([tape.known_dow, t_dow.astype(np.int64)], 0),
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        stockout_flags=sf,
        censored_mask=cm,
        covariate_mode="history_only",
    )


def _eval_drain(
    ev_t: ScenarioTape,
    dr_t: ScenarioTape,
    pfn: Callable[[], V2Policy],
    tfn: Callable[[], V2Policy],
    start_h: int,
    mdays: float,
    init: I64,
    cfg: V2Config,
    w: Weights,
) -> dict[int, float]:
    dh = max(s.lead_time_hours for s in ev_t.suppliers) + int(ev_t.shelf_life_hours.max())
    d_cfg = dataclasses.replace(cfg, record_decisions=False)
    out = run_common_tail_drain(
        dr_t,
        pfn(),
        tfn(),
        measured_start_hour=start_h,
        initial_on_hand=init,
        decision_end_hour=int(ev_t.demand.shape[0]),
        drain_hours=dh,
        config=d_cfg,
    )
    if not out.conserved:
        raise RuntimeError(f"Conservation failure in drain-out for {ev_t.name}")
    p = np.asarray(dr_t.prices, float)
    w_tot = w.lost_sale * out.lost + w.waste * out.wasted + w.holding_per_h2 * out.holding2
    pi = p * w_tot / mdays
    stores = sorted({int(s) for s in dr_t.store_ids})
    return {
        sid: math.fsum(float(pi[int(i)]) for i in np.nonzero(dr_t.store_ids == sid)[0])
        for sid in stores
    }


def _load_mode(
    cfg: dict[str, Any],
    mode: str,
    data_dir: Path,
    download: bool,
    allow_holdout: bool,
    prereg_path: Path | None,
    prereg_sha: str | None,
) -> tuple[CohortData, RecoveredDemand, RecoveredDemand, str | None]:
    ds = extract_dataset_settings(cfg)
    if mode == "synthetic_planted" or cfg.get("source") == "synthetic":
        sc = cfg.get("synthetic_planted", cfg.get("synthetic", {}))
        ss = int(sc.get("seed", ds["seed"]))
        coh, th = build_synthetic_planted_cohort(
            n_stores=int(sc.get("n_stores", 8)),
            series_per_store=int(sc.get("series_per_store", 15)),
            total_days=int(sc.get("total_days", 90)),
            seed=ss,
            train_days=ds["train_days"],
            fit_start_day=ds["fit_start_day"],
            val_days=ds["val_days"],
        )
        ev_r = recover_demand(coh, mode, seed=ss, planted_true_hourly=th)
        tr_r = (
            ev_r
            if mode != "synthetic_planted"
            else recover_demand(coh, "exposure_profile", seed=ss, planted_true_hourly=th)
        )
        return coh, ev_r, tr_r, None
    fn = "eval.parquet" if allow_holdout else "train.parquet"
    v_sha = assert_holdout_access_allowed(
        fn,
        allow_holdout_eval=allow_holdout,
        prereg_manifest_path=prereg_path,
        expected_prereg_sha256=prereg_sha,
    )
    if not (data_dir / fn).is_file():
        if not download:
            raise FileNotFoundError(f"Missing {data_dir / fn}; pass --download.")
        download_freshretailnet(data_dir, files=(fn,))
    coh = load_cohort(
        data_dir,
        max_stores=ds["max_stores"],
        max_series=ds["max_series"],
        seed=ds["seed"],
        train_days=ds["train_days"],
        fit_start_day=ds["fit_start_day"],
        val_days=ds["val_days"],
        min_train_mean_units=ds["min_train_mean_units"],
        min_train_instock_days=ds["min_train_instock_days"],
        filename=fn,
        allow_holdout_eval=allow_holdout,
        prereg_manifest_path=prereg_path,
        expected_prereg_sha256=prereg_sha,
    )
    rec = recover_demand(coh, mode, seed=ds["seed"])
    return coh, rec, rec, v_sha


def _build_base_arm_factories(
    *,
    eval_tape: ScenarioTape,
    baseline: SeasonalMeanBaseline,
    k_a: F64,
    k_b1: F64,
    k_oracle: F64,
    eval_by_dec: dict[int, F64],
    or_eval_hourly: F64,
    oracle_eval_h: F64,
    q_ratios: dict[str, F64],
    overdisp: OverdispersionModel,
    emp_resids: F64,
    emp_x_max: F64,
    weights: Weights,
    bopt_samples: int,
    bopt_corr_mode: CorrelationMode,
    bopt_use_analytic: bool,
    seed: int,
) -> list[tuple[str, Callable[[], V2Policy]]]:
    """Build all base arms including all 4 OR baselines (Bug 1 fix)."""
    phi_g, sups, isup = float(overdisp.global_phi), eval_tape.suppliers, eval_tape.item_supplier
    sl = eval_tape.shelf_life_hours
    m168, dow0, pr = baseline.mean_table_168, eval_tape.day_of_week_start, eval_tape.prices
    return [
        ("A", lambda: WasteAwareStaticPolicy(sups, isup, m168, k_a, waste_aware=True)),
        (
            "B1",
            lambda: WasteAwareForecastPolicy(
                sups, isup, hourly_by_decision=eval_by_dec, factors=k_b1
            ),
        ),
        (
            "BSP-low-EW",
            lambda: BSPLowEWPolicy(
                sups, isup, hourly_forecast=or_eval_hourly, overdispersion=phi_g
            ),
        ),
        ("CBS", lambda: CappedBaseStockPolicy(sups, isup, hourly_forecast=or_eval_hourly)),
        (
            "Emp-NV",
            lambda: EmpiricalNewsvendorPolicy(
                sups,
                isup,
                hourly_forecast=or_eval_hourly,
                residual_multipliers=emp_resids,
                x_max=emp_x_max,
                weights=weights,
                overdispersion=phi_g,
            ),
        ),
        (
            "DualBal",
            lambda: DualBalancingPolicy(
                sups, isup, hourly_forecast=or_eval_hourly, weights=weights, overdispersion=phi_g
            ),
        ),
        (
            "C-Null",
            lambda: DeepStockResidualPolicy(
                sups,
                isup,
                sl,
                alpha_grid=DEFAULT_ALPHA_GRID,
                factors=k_b1,
                hourly_by_decision=eval_by_dec,
                quantile_ratios=q_ratios,
                covariate_mode="history_only",
                force_null=True,
            ),
        ),
        (
            "B-Opt",
            lambda: ForecastStochasticOptPolicy(
                sups,
                isup,
                sl,
                overdispersion=overdisp,
                hourly_by_decision=eval_by_dec,
                prices=pr,
                weights=weights,
                continuation_factors=k_b1,
                n_samples=bopt_samples,
                max_candidates=0,
                seed=seed,
                correlation_mode=bopt_corr_mode,
                use_analytic_when_exact=bopt_use_analytic,
            ),
        ),
        (
            "O-Oracle",
            lambda: WasteAwareForecastPolicy(
                sups,
                isup,
                hourly_forecast=oracle_eval_h,
                factors=k_oracle,
                tail_mean_168=m168,
                day_of_week_start=dow0,
            ),
        ),
    ]


def _run_cell(
    key: str,
    mode: str,
    pack: int,
    c_raw: CohortData,
    rec: RecoveredDemand,
    base: SeasonalMeanBaseline,
    b2_h: F64,
    va_d: dict[int, F64],
    ev_d: dict[int, F64],
    or_v: F64,
    or_e: F64,
    q_rat: dict[str, F64],
    v_obs: F64,
    v_pred: F64,
    v_msk: npt.NDArray[np.bool_],
    emp_r: F64,
    *,
    sups: tuple[Any, ...],
    shelf_grid: tuple[int, ...],
    price: float,
    w: Weights,
    wu_v: int,
    wu_e: int,
    max_lt: int,
    max_sl: int,
    bopt_m: int,
    bopt_corr: CorrelationMode,
    use_an: bool,
    do_drain: bool,
    seed: int,
    ckpt: Path | None,
) -> tuple[
    dict[str, StoreMetrics],
    dict[str, tuple[DecisionRecord, ...]],
    dict[str, Any],
    dict[str, dict[int, float]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    StoreAssumptions,
    ScenarioTape,
]:
    sp = c_raw.splits
    ev_md = sp.total_days - sp.eval_start - wu_e
    asmp = StoreAssumptions(
        suppliers=sups,
        shelf_life_hours_grid=shelf_grid,
        price=price,
        margin=w.margin,
        beyond=w.beyond,
        carrying=w.carrying,
        case_pack=pack,
    )
    va_t = build_store_tape(
        c_raw,
        rec,
        asmp,
        start_day=sp.val_start,
        end_day=sp.eval_start,
        covariate_mode="history_only",
        seed=seed,
        name=f"va_{key}",
    )
    ev_t = build_store_tape(
        c_raw,
        rec,
        asmp,
        start_day=sp.eval_start,
        end_day=sp.total_days,
        covariate_mode="history_only",
        seed=seed,
        name=f"ev_{key}",
    )
    init, ev_cfg = (
        initial_stock_from_means(sups, ev_t.item_supplier, base.mean_table_168),
        V2Config(enforce_case_pack=(pack > 1), record_decisions=True),
    )

    def _va_a(f: F64) -> V2Policy:
        return WasteAwareStaticPolicy(
            sups, va_t.item_supplier, base.mean_table_168, f, waste_aware=True
        )

    def _va_b1(f: F64) -> V2Policy:
        return WasteAwareForecastPolicy(
            sups, va_t.item_supplier, hourly_by_decision=va_d, factors=f
        )

    def _va_or(f: F64) -> V2Policy:
        return WasteAwareForecastPolicy(
            sups,
            va_t.item_supplier,
            hourly_forecast=or_v,
            factors=f,
            tail_mean_168=base.mean_table_168,
            day_of_week_start=va_t.day_of_week_start,
        )

    k_a = tune_factors_on_validation(
        va_t,
        _va_a,
        measured_start_hour=wu_v * 24,
        initial_on_hand=init,
        grid=DEFAULT_FACTOR_GRID,
        tier_by=va_t.shelf_life_hours,
        weights=w,
    )
    k_b1 = tune_factors_on_validation(
        va_t,
        _va_b1,
        measured_start_hour=wu_v * 24,
        initial_on_hand=init,
        grid=DEFAULT_FACTOR_GRID,
        tier_by=va_t.shelf_life_hours,
        weights=w,
    )
    k_or = tune_factors_on_validation(
        va_t,
        _va_or,
        measured_start_hour=wu_v * 24,
        initial_on_hand=init,
        grid=DEFAULT_FACTOR_GRID,
        tier_by=va_t.shelf_life_hours,
        weights=w,
    )
    od = fit_overdispersion(
        v_obs,
        v_pred,
        val_mask=(v_msk if int(v_msk.sum()) >= 30 else None),
        shelf_life_hours=ev_t.shelf_life_hours,
    )
    or_h = _pad_hourly(b2_h, base.mean_table_168, ev_t.day_of_week_start, ev_t.demand.shape[1])
    emp_x = np.maximum(
        np.ceil(base.daily_rate * (ev_t.shelf_life_hours / 24.0 + max_lt / 24.0) * 4.0),
        ev_t.case_pack.astype(float),
    )
    dr_t = _drain_tape(ev_t, base.mean_table_168, max_lt + max_sl) if do_drain else None

    def _dtail() -> V2Policy:
        return WasteAwareStaticPolicy(
            sups, ev_t.item_supplier, base.mean_table_168, k_a, waste_aware=True
        )

    arms = _build_base_arm_factories(
        eval_tape=ev_t,
        baseline=base,
        k_a=k_a,
        k_b1=k_b1,
        k_oracle=k_or,
        eval_by_dec=ev_d,
        or_eval_hourly=or_h,
        oracle_eval_h=or_e,
        q_ratios=q_rat,
        overdisp=od,
        emp_resids=emp_r,
        emp_x_max=emp_x,
        weights=w,
        bopt_samples=bopt_m,
        bopt_corr_mode=bopt_corr,
        bopt_use_analytic=use_an,
        seed=seed,
    )
    s_arms: list[str] = []
    if ckpt is not None:
        s_arms.append("C-Residual")
        arms.append(
            (
                "C-Residual",
                lambda: make_residual_policy_from_checkpoint(
                    ckpt,
                    suppliers=sups,
                    item_supplier=ev_t.item_supplier,
                    shelf_life_hours=ev_t.shelf_life_hours,
                    factors=k_b1,
                    hourly_by_decision=ev_d,
                    quantile_ratios=q_rat,
                ),
            )
        )
    ma, da, co, cd, diags, st_rows, ep_rows, bopt_st = {}, {}, {}, {}, {}, [], [], {}
    for a_id, pfn in arms:
        pol, ta = pfn(), time.perf_counter()
        out = run_tape(
            ev_t, pol, measured_start_hour=wu_e * 24, initial_on_hand=init, config=ev_cfg
        )
        if not out.conserved:
            raise RuntimeError(f"Conservation failure arm={a_id} cell={key}")
        met = evaluate_outcome(
            ev_t, out, arm=a_id, measured_days=ev_md, weights=w, expected_daily_rate=base.daily_rate
        )
        ams = (time.perf_counter() - ta) * 1000.0
        dr = (
            _eval_drain(ev_t, dr_t, pfn, _dtail, wu_e * 24, float(ev_md), init, ev_cfg, w)
            if (dr_t is not None and a_id != "O-Oracle")
            else None
        )
        if dr is not None:
            cd[a_id] = dr
        if isinstance(pol, ForecastStochasticOptPolicy):
            bopt_st[f"{key}:{a_id}"] = {
                "analytic_evals": pol.analytic_evals,
                "crn_evals": pol.crn_evals,
            }
        di = pol.diagnostics() if isinstance(pol, DeepStockResidualPolicy) else {}
        if di:
            diags[a_id] = di
        ma[a_id], da[a_id], co[a_id] = met, out.decisions, (ev_t, out, float(ev_md))
        st_rows.extend(
            per_store_rows_for_arm(
                ev_t,
                out,
                cell=key,
                seed=seed,
                arm=a_id,
                measured_days=float(ev_md),
                weights=w,
                drain_by_store=dr,
                arm_latency_ms=ams,
            )
        )
        ep_rows.append(
            {
                "mode": mode,
                "case_pack": pack,
                "arm": a_id,
                "total_cost_per_day": f"{met.total_cost_per_day:.6f}",
                "terminal_adj_cost_zero_salvage": f"{met.terminal_adj_cost_zero_salvage:.6f}",
                "waste_units": met.waste_units,
                "waste_share": f"{met.waste_share:.6f}",
                "lost_units": met.lost_units,
                "fill_rate": f"{met.fill_rate:.6f}",
                "osa_rate": f"{met.osa_rate:.6f}",
                "fallback_count": met.fallback_count,
                "constraint_violations": met.constraint_violations,
                "override_rate": f"{float(di['override_rate']):.6f}" if di else "",
                "pack_rounded_rate": f"{float(di['pack_rounded_rate']):.6f}" if di else "",
                "alpha_bound_rate": f"{float(di['alpha_bound_rate']):.6f}" if di else "",
                "alpha_mean": f"{float(di['alpha_mean']):.6f}" if di else "",
            }
        )
    assert_same_orders(da["B1"], da["C-Null"], f"{key}:C-Null==B1")
    return (
        ma,
        da,
        co,
        cd,
        st_rows,
        ep_rows,
        {"s_arms": s_arms, "diags": diags, "bopt_st": bopt_st},
        {"global_phi": float(od.global_phi), "daily_ar1_rho": float(od.daily_ar1_rho)},
        {},
        asmp,
        ev_t,
    )


def run_session2(
    config_path: Path,
    *,
    data_dir: Path,
    download: bool,
    output_dir: Path,
    modes_override: Sequence[str] | None = None,
    packs_override: Sequence[int] | None = None,
    bopt_samples_override: int | None = None,
    use_analytic_override: bool | None = None,
    weights_grid_override: str | None = None,
    eval_drain_out: bool | None = None,
    allow_holdout_eval: bool = False,
    prereg_manifest_path: Path | None = None,
    expected_prereg_sha256: str | None = None,
    run_id_file: Path | None = None,
    c_residual_checkpoint: Path | None = None,
    skip_card: bool = False,
) -> Path:
    """Run lean Session 2 eval across all 8 active arms + optional C-Residual checkpoint."""
    t0, cfg = time.perf_counter(), load_config(config_path)
    s2, ds = dict(cfg.get("session2", {})), extract_dataset_settings(cfg)
    seed, sups = ds["seed"], parse_suppliers(cfg["suppliers"])
    shelf_grid = tuple(int(x) for x in cfg["shelf_life_hours_grid"])
    price, w = float(cfg.get("price", 1.0)), parse_weights(cfg.get("weights"))
    lgb_p, wu = dict(cfg.get("lightgbm", {})), compute_warmup_days(sups, shelf_grid)
    max_lt, max_sl = max(s.lead_time_hours for s in sups), max(shelf_grid)
    max_hor = max_sl + max_lt + max(s.review_hours for s in sups) + 48
    bopt_m = int(
        bopt_samples_override if bopt_samples_override is not None else s2.get("bopt_samples", 64)
    )
    cr = str(s2.get("bopt_correlation_mode", "independent_daily"))
    bopt_corr: CorrelationMode = (
        "ar1_daily"
        if cr == "ar1_daily"
        else ("shared_rollout" if cr == "shared_rollout" else "independent_daily")
    )
    use_an = (
        bool(use_analytic_override)
        if use_analytic_override is not None
        else bool(s2.get("bopt_use_analytic", False))
    )
    do_drain = (
        bool(eval_drain_out) if eval_drain_out is not None else bool(s2.get("eval_drain_out", True))
    )
    w_grid = str(weights_grid_override or s2.get("weights_grid", "primary")).lower()
    if w_grid not in WEIGHTS_GRIDS:
        raise ValueError(f"invalid weights_grid {w_grid!r}")
    cfg_sha = hashlib.sha256(canonical_json(cfg).encode()).hexdigest()
    run_id = f"session2_{datetime.now(tz=UTC).strftime('%Y%m%dT%H%M%SZ')}_{cfg_sha[:7]}"
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    if run_id_file is not None:
        run_id_file.parent.mkdir(parents=True, exist_ok=True)
        run_id_file.write_text(f"{run_dir}\n", encoding="utf-8", newline="\n")
    def_m = tuple(str(m) for m in s2.get("modes", SESSION2_MODES))
    modes = (
        ("synthetic_planted",)
        if (cfg.get("source") == "synthetic" and modes_override is None)
        else tuple(str(m) for m in (modes_override or def_m))
    )
    packs = tuple(int(p) for p in (packs_override or s2.get("case_packs", SESSION2_CASE_PACKS)))
    ep_rows, st_rows, out_cell, all_m, dr_cell, s_cell = [], [], {}, {}, {}, {}
    p_ver: str | None = None
    card_ctx: dict[str, Any] = {}
    diags: dict[tuple[str, int, str], dict[str, Any]] = {}
    raw_v: dict[tuple[str, int], dict[str, Any]] = {}
    zs_v: dict[tuple[str, int], dict[str, Any]] = {}
    holm_s: dict[str, tuple[dict[int, float], dict[int, float]]] = {}
    ds_meta: dict[str, dict[str, Any]] = {}
    od_meta: dict[str, dict[str, float]] = {}
    bopt_st: dict[str, dict[str, int]] = {}
    for mode in modes:
        c_raw, rec, tr_r, p_sha = _load_mode(
            cfg,
            mode,
            data_dir,
            download,
            allow_holdout_eval,
            prereg_manifest_path,
            expected_prereg_sha256,
        )
        p_ver, sp, clr = p_sha or p_ver, c_raw.splits, mode != "no_recovery"
        c_fit = cohort_from_recovered(c_raw, tr_r, clear_oos=clr)
        raw_s = np.rint(np.maximum(c_raw.hours_sale_units, 0.0)).astype(float)
        raw_s[:, : sp.val_start, :] = tr_r.hourly_units[:, : sp.val_start, :].astype(float)
        c_oos = c_raw.oos.copy()
        if clr:
            c_oos[:, : sp.val_start, :] = False
        c_pred = dataclasses.replace(c_raw, hours_sale_units=raw_s, oos=c_oos)
        ds_meta[mode] = {"source_kind": c_raw.source_kind, "source_sha256": c_raw.source_sha256}
        wu_v, wu_e = (
            min(wu, max(sp.eval_start - sp.val_start - 2, 0)),
            min(wu, max(sp.total_days - sp.eval_start - 2, 0)),
        )
        base = SeasonalMeanBaseline.fit(c_fit)
        b1 = LightGBMForecaster.fit(
            c_fit, base, "history_only", horizon_days=1, seed=seed, lgb_params=lgb_p
        ).predict_daily_matrix(c_pred)
        b2 = LightGBMForecaster.fit(
            c_fit, base, "history_only", horizon_days=2, seed=seed, lgb_params=lgb_p
        ).predict_daily_matrix(c_pred)
        q_rat = quantile_ratios_from_bundle(slice_bundle(b2, sp.val_start, sp.eval_start))
        va_d = build_causal_hourly_by_decision(
            bundle_gap1=b1,
            bundle_gap2=b2,
            tail_mean_168=base.mean_table_168,
            suppliers=sups,
            start_day=sp.val_start,
            end_day=sp.eval_start,
            day_of_week_start=int(c_raw.dow[sp.val_start]),
            max_horizon_hours=max_hor,
        )
        ev_d = build_causal_hourly_by_decision(
            bundle_gap1=b1,
            bundle_gap2=b2,
            tail_mean_168=base.mean_table_168,
            suppliers=sups,
            start_day=sp.eval_start,
            end_day=sp.total_days,
            day_of_week_start=int(c_raw.dow[sp.eval_start]),
            max_horizon_hours=max_hor,
        )
        or_v, or_e = (
            build_oracle_hourly(c_raw, rec, base, sp.val_start, sp.eval_start),
            build_oracle_hourly(c_raw, rec, base, sp.eval_start, sp.total_days),
        )
        v_obs = np.rint(
            np.maximum(c_raw.hours_sale_units[:, sp.val_start : sp.eval_start, :], 0.0)
        ).sum(-1)
        v_pred, v_msk = (
            b1.mean[:, sp.val_start : sp.eval_start],
            np.asarray(~c_raw.oos[:, sp.val_start : sp.eval_start, :].any(-1), bool),
        )
        em = v_msk & (v_pred > 0.1)
        emp_r = (
            np.clip(v_obs[em] / v_pred[em], 0.0, 10.0) if bool(em.any()) else np.array([1.0], float)
        )
        b2_h = b2.hourly_table[sp.eval_start : sp.total_days].reshape(-1, c_raw.n_series)
        for pack in packs:
            key = f"{mode}_p{pack}"
            ma, da, co, cd, sr, er, info, odm, _, asmp, ev_t = _run_cell(
                key,
                mode,
                pack,
                c_raw,
                rec,
                base,
                b2_h,
                va_d,
                ev_d,
                or_v,
                or_e,
                q_rat,
                v_obs,
                v_pred,
                v_msk,
                emp_r,
                sups=sups,
                shelf_grid=shelf_grid,
                price=price,
                w=w,
                wu_v=wu_v,
                wu_e=wu_e,
                max_lt=max_lt,
                max_sl=max_sl,
                bopt_m=bopt_m,
                bopt_corr=bopt_corr,
                use_an=use_an,
                do_drain=do_drain,
                seed=seed,
                ckpt=c_residual_checkpoint,
            )
            sa = info["s_arms"]
            (
                all_m[(mode, pack)],
                out_cell[key],
                dr_cell[(mode, pack)],
                s_cell[(mode, pack)],
                od_meta[key],
            ) = ma, co, cd, sa, odm
            st_rows.extend(sr)
            ep_rows.extend(er)
            bopt_st.update(info["bopt_st"])
            diags.update({(mode, pack, a): d for a, d in info["diags"].items()})
            raw_v[(mode, pack)] = store_metric_verdict(
                {a: m.per_store_cost for a, m in ma.items()},
                {a: m.total_cost_per_day for a, m in ma.items()},
                {a: m.fill_rate for a, m in ma.items()},
                sa,
                seed=seed,
                metric_name="raw_cost",
                holm_rejected_bopt={s: False for s in sa},
            )
            zs_s = {
                a: {
                    sid: ma[a].per_store_cost[sid]
                    + math.fsum(
                        float(ta.prices[int(i)] * w.waste * oa.end_on_hand[int(i)] / mda)
                        for i in np.nonzero(ta.store_ids == sid)[0]
                    )
                    for sid in ma[a].per_store_cost
                }
                for a, (ta, oa, mda) in co.items()
            }
            zs_v[(mode, pack)] = store_metric_verdict(
                zs_s,
                {a: m.terminal_adj_cost_zero_salvage for a, m in ma.items()},
                {a: m.fill_rate for a, m in ma.items()},
                sa,
                seed=seed,
                metric_name="zs_cost",
                holm_rejected_bopt={s: False for s in sa},
            )
            pmap = (
                cd
                if (do_drain and all(a in cd for a in ("A", "B1", "B-Opt", *sa)))
                else {a: m.per_store_cost for a, m in ma.items()}
            )
            holm_s.update({f"{key}:{s}": (pmap["B-Opt"], pmap[s]) for s in sa})
            if mode == modes[0] and (pack == 6 or not card_ctx):
                decs: dict[str, list[DecisionRecord]] = {
                    k: list(da[k]) for k in ("A", "B1", "B-Opt", "C-Residual") if k in da
                }
                card_ctx = {
                    "assumptions": asmp,
                    "eval_tape": ev_t,
                    "daily_rate": base.daily_rate,
                    "measured_start_hour": wu_e * 24,
                    "decisions_by_arm": decs,
                }
    card_md = (
        write_decision_card(
            build_decision_card(
                card_ctx["decisions_by_arm"],
                card_ctx["assumptions"],
                tape=card_ctx["eval_tape"],
                expected_daily_rate=card_ctx["daily_rate"],
                measured_start_hour=card_ctx["measured_start_hour"],
            ),
            run_dir,
        )[1].read_text(encoding="utf-8")
        if (bool(s2.get("run_card", True)) and not skip_card and card_ctx)
        else ""
    )
    v_holm = holm_adjust_paired_bca(holm_s, seed=seed)
    verdicts = {
        ct: store_metric_verdict(
            cd
            if (do_drain and all(a in cd for a in ("A", "B1", "B-Opt", *s_cell[ct])))
            else {a: m.per_store_cost for a, m in ma.items()},
            {
                a: math.fsum(
                    float(v)
                    for v in (
                        cd
                        if (do_drain and all(a in cd for a in ("A", "B1", "B-Opt", *s_cell[ct])))
                        else {a: m.per_store_cost for a, m in ma.items()}
                    )[a].values()
                )
                for a in ("A", "B1", "B-Opt", *s_cell[ct])
            },
            {a: m.fill_rate for a, m in ma.items()},
            s_cell[ct],
            seed=seed,
            metric_name=(
                "drain_cost"
                if (do_drain and all(a in cd for a in ("A", "B1", "B-Opt", *s_cell[ct])))
                else "raw_cost"
            ),
            holm_rejected_bopt={
                s: bool(
                    v_holm["hypotheses"]
                    .get(f"{ct[0]}_p{ct[1]}:{s}", {})
                    .get("holm_rejected_025", False)
                )
                for s in s_cell[ct]
            },
        )
        for ct, ma in sorted(all_m.items())
        for cd in (dr_cell[ct],)
    }
    if w_grid == "band" and out_cell:
        write_json(run_dir / "band_sensitivity.json", evaluate_band_sensitivity(out_cell))
    manifest: dict[str, Any] = {
        "exploratory_label": EXPLORATORY_LABEL
        if not allow_holdout_eval
        else "HOLDOUT_EVAL_PREREGISTERED",
        "run_id": run_id,
        "git_sha": _git_sha(Path(__file__).resolve().parents[1]),
        "config_sha256": cfg_sha,
        "attribution": ATTRIBUTION,
        "pinned_revision": PINNED_REVISION,
        "seed": seed,
        "train_seeds": [],
        "modes": list(modes),
        "case_packs": list(packs),
        "weights_grid": w_grid,
        "eval_drain_out": do_drain,
        "primary_verdict_metric": "drain_cost" if do_drain else "raw_cost",
        "bopt_samples": bopt_m,
        "bopt_correlation_mode": bopt_corr,
        "bopt_use_analytic": use_an,
        "bopt_eval_stats": bopt_st,
        "overdispersion": od_meta,
        "datasets_by_mode": ds_meta,
        "prereg_manifest_sha256": p_ver,
        "peak_rss_mb": round(get_peak_rss_mb(), 2),
        "runtime_seconds": round(time.perf_counter() - t0, 3),
        "verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(verdicts.items())},
        "raw_cost_verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(raw_v.items())},
        "zs_cost_verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(zs_v.items())},
        "verdicts_holm": v_holm,
    }
    write_json(run_dir / "manifest.json", manifest)
    write_csv(run_dir / "session2_episodes.csv", ep_rows)
    write_csv(run_dir / "store_metrics.csv", st_rows)
    (run_dir / "summary.md").write_text(
        render_summary_md(
            run_id=run_id,
            manifest=manifest,
            all_metrics=all_m,
            diag_by_arm=diags,
            verdicts=verdicts,
            card_md=card_md,
        ),
        encoding="utf-8",
        newline="\n",
    )
    return run_dir


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run Synapse Replenishment v2 Session 2 suite.")
    for flags, kw in (
        (
            ("--config",),
            {"type": Path, "default": Path("synapse_replenishment/configs/session1_dev.yaml")},
        ),
        (("--data-dir",), {"type": Path, "default": Path("data/freshretailnet")}),
        (("--download",), {"action": "store_true"}),
        (("--output-dir",), {"type": Path, "default": Path("artifacts/replenishment_v2")}),
        (("--modes",), {"type": str, "default": None}),
        (("--case-packs",), {"type": str, "default": None}),
        (("--bopt-samples",), {"type": int, "default": None}),
        (("--weights-grid",), {"type": str, "choices": WEIGHTS_GRIDS, "default": None}),
        (("--use-analytic",), {"action": argparse.BooleanOptionalAction, "default": None}),
        (("--eval-drain-out",), {"action": argparse.BooleanOptionalAction, "default": None}),
        (("--allow-holdout-eval",), {"action": "store_true"}),
        (("--prereg-manifest",), {"type": Path, "default": None}),
        (("--prereg-sha256",), {"type": str, "default": None}),
        (("--run-id-file",), {"type": Path, "default": None}),
        (("--c-residual-checkpoint",), {"type": Path, "default": None}),
        (("--skip-card",), {"action": "store_true"}),
    ):
        p.add_argument(*flags, **kw)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    a = _build_parser().parse_args(argv)
    run_session2(
        a.config,
        data_dir=a.data_dir,
        download=bool(a.download),
        output_dir=a.output_dir,
        modes_override=[m.strip() for m in a.modes.split(",") if m.strip()] if a.modes else None,
        packs_override=[int(p.strip()) for p in a.case_packs.split(",") if p.strip()]
        if a.case_packs
        else None,
        bopt_samples_override=a.bopt_samples,
        use_analytic_override=a.use_analytic,
        weights_grid_override=a.weights_grid,
        eval_drain_out=a.eval_drain_out,
        allow_holdout_eval=bool(a.allow_holdout_eval),
        prereg_manifest_path=a.prereg_manifest,
        expected_prereg_sha256=a.prereg_sha256,
        run_id_file=a.run_id_file,
        c_residual_checkpoint=a.c_residual_checkpoint,
        skip_card=bool(a.skip_card),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
