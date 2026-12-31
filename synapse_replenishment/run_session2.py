"""CLI runner for Synapse Replenishment v2 Session 2 (lean, no DP/stress ceremony)."""

from __future__ import annotations

import argparse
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
import torch

from synapse_replenishment.b_opt import (
    CorrelationMode,
    ForecastStochasticOptPolicy,
    build_causal_hourly_by_decision,
    fit_overdispersion,
    quantile_ratios_from_bundle,
)
from synapse_replenishment.b_opt import _pad_hourly as _pad_hourly_with_tail
from synapse_replenishment.c_residual import (
    DEFAULT_ALPHA_GRID,
    DEFAULT_REG_LAMBDAS,
    DEFAULT_TRAIN_SEEDS,
    DeepStockResidualPolicy,
    compute_counterfactual_action_costs,
    make_residual_policy_from_checkpoint,
    save_checkpoint,
    train_residual_policy,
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
    V2Outcome,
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
from synapse_replenishment.forecast import (
    ForecastBundle,
    LightGBMForecaster,
    SeasonalMeanBaseline,
)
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
    from collections.abc import Callable, Mapping, Sequence

    from synapse_kernel.release.objective import Weights

logger = logging.getLogger(__name__)
I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]

SESSION2_MODES: Final[tuple[str, ...]] = ("exposure_profile", "synthetic_planted")
SESSION2_CASE_PACKS: Final[tuple[int, ...]] = (1, 6)
ROLLOUT_HOURS: Final[int] = 156
TRAIN_EPOCHS: Final[int] = 20
TRAIN_EVAL_EVERY: Final[int] = 5
BOPT_SAMPLES: Final[int] = 64
BOPT_CORRELATION_MODE: Final[CorrelationMode] = "independent_daily"
WEIGHTS_GRIDS: Final[tuple[str, ...]] = ("primary", "band")

_store_metric_verdict = store_metric_verdict
_holm_adjust_paired_bca = holm_adjust_paired_bca


def _git_sha(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=10
        )
        return proc.stdout.strip() if proc.returncode == 0 else "unknown"
    except OSError:
        return "unknown"


def _build_causal_predict_cohort(
    cohort_raw: CohortData, train_rec: RecoveredDemand, *, clear_train_oos: bool
) -> CohortData:
    """Use train-only recovered sales before ``val_start``; raw censored obs from ``val_start``."""
    vs = cohort_raw.splits.val_start
    sales = np.rint(np.maximum(cohort_raw.hours_sale_units, 0.0)).astype(np.float64)
    oos = cohort_raw.oos.copy()
    sales[:, :vs, :] = train_rec.hourly_units[:, :vs, :].astype(np.float64)
    if clear_train_oos:
        oos[:, :vs, :] = False
    return CohortData(
        store_ids=cohort_raw.store_ids,
        product_ids=cohort_raw.product_ids,
        category_ids=cohort_raw.category_ids,
        dates=cohort_raw.dates,
        dow=cohort_raw.dow,
        hours_sale_units=sales,
        oos=oos,
        discount=cohort_raw.discount,
        holiday_flag=cohort_raw.holiday_flag,
        activity_flag=cohort_raw.activity_flag,
        splits=cohort_raw.splits,
        source_kind=cohort_raw.source_kind,
        source_sha256=cohort_raw.source_sha256,
    )


def _build_shared_drain_tape(
    eval_tape: ScenarioTape, tail_mean_168: F64, *, drain_hours: int
) -> ScenarioTape:
    import dataclasses

    drain_days = max(1, math.ceil(drain_hours / HOURS_PER_DAY))
    ext_h, n_items = drain_days * HOURS_PER_DAY, eval_tape.demand.shape[1]
    start_h = int(eval_tape.demand.shape[0])
    idx = (eval_tape.day_of_week_start * HOURS_PER_DAY + start_h + np.arange(ext_h)) % 168
    tail_dem = np.rint(np.maximum(tail_mean_168[idx, :], 0.0)).astype(np.int64)
    tail_dow = (
        (eval_tape.day_of_week_start + (start_h // HOURS_PER_DAY)) + np.arange(drain_days)
    ) % 7
    tb = np.zeros((ext_h, n_items), dtype=bool)
    return dataclasses.replace(
        eval_tape,
        name=f"{eval_tape.name}_drain",
        demand=np.concatenate([eval_tape.demand, tail_dem], axis=0),
        data_quality_ok=np.concatenate(
            [eval_tape.data_quality_ok, np.ones((ext_h, n_items), bool)], 0
        ),
        known_dow=np.concatenate([eval_tape.known_dow, tail_dow.astype(np.int64)], axis=0),
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        stockout_flags=(
            np.concatenate([eval_tape.stockout_flags, tb], 0)
            if eval_tape.stockout_flags is not None
            else None
        ),
        censored_mask=(
            np.concatenate([eval_tape.censored_mask, tb], 0)
            if eval_tape.censored_mask is not None
            else None
        ),
        covariate_mode="history_only",
    )


def _eval_drain_cost(
    eval_tape: ScenarioTape,
    drain_tape: ScenarioTape,
    primary_fn: Callable[[], V2Policy],
    tail_fn: Callable[[], V2Policy],
    *,
    measured_start_hour: int,
    measured_days: float,
    initial_on_hand: I64,
    config: V2Config,
    weights: Weights,
) -> dict[int, float]:
    import dataclasses

    drain_h = max(s.lead_time_hours for s in eval_tape.suppliers) + int(
        eval_tape.shelf_life_hours.max()
    )
    out = run_common_tail_drain(
        drain_tape,
        primary_fn(),
        tail_fn(),
        measured_start_hour=measured_start_hour,
        initial_on_hand=initial_on_hand,
        decision_end_hour=int(eval_tape.demand.shape[0]),
        drain_hours=drain_h,
        config=dataclasses.replace(config, record_decisions=False),
    )
    if not out.conserved:
        raise RuntimeError(f"Conservation failure in drain-out for {eval_tape.name}")
    prices = np.asarray(drain_tape.prices, dtype=np.float64)
    p_item = (
        prices
        * (
            weights.lost_sale * out.lost
            + weights.waste * out.wasted
            + weights.holding_per_h2 * out.holding2
        )
        / measured_days
    )
    return {
        sid: math.fsum(float(p_item[int(i)]) for i in np.nonzero(drain_tape.store_ids == sid)[0])
        for sid in sorted({int(s) for s in drain_tape.store_ids})
    }


def _load_mode_data(
    cfg: dict[str, Any],
    *,
    mode: str,
    data_dir: Path,
    download: bool,
    allow_holdout_eval: bool = False,
    prereg_manifest_path: Path | None = None,
    expected_prereg_sha256: str | None = None,
) -> tuple[CohortData, RecoveredDemand, RecoveredDemand, str | None]:
    ds = extract_dataset_settings(cfg)
    if mode == "synthetic_planted" or cfg.get("source") == "synthetic":
        sc = cfg.get("synthetic_planted", cfg.get("synthetic", {}))
        s_seed = int(sc.get("seed", ds["seed"]))
        cohort, true_h = build_synthetic_planted_cohort(
            n_stores=int(sc.get("n_stores", 8)),
            series_per_store=int(sc.get("series_per_store", 15)),
            total_days=int(sc.get("total_days", 90)),
            seed=s_seed,
            train_days=ds["train_days"],
            fit_start_day=ds["fit_start_day"],
            val_days=ds["val_days"],
        )
        ev_r = recover_demand(cohort, mode, seed=s_seed, planted_true_hourly=true_h)
        tr_r = (
            recover_demand(cohort, "exposure_profile", seed=s_seed, planted_true_hourly=true_h)
            if mode == "synthetic_planted"
            else ev_r
        )
        return cohort, ev_r, tr_r, None
    fname = "eval.parquet" if allow_holdout_eval else "train.parquet"
    prereg_sha = assert_holdout_access_allowed(
        fname,
        allow_holdout_eval=allow_holdout_eval,
        prereg_manifest_path=prereg_manifest_path,
        expected_prereg_sha256=expected_prereg_sha256,
    )
    if not (data_dir / fname).is_file():
        if not download:
            raise FileNotFoundError(f"Missing {data_dir / fname}; pass --download.")
        download_freshretailnet(data_dir, files=(fname,))
    cohort = load_cohort(
        data_dir,
        max_stores=ds["max_stores"],
        max_series=ds["max_series"],
        seed=ds["seed"],
        train_days=ds["train_days"],
        fit_start_day=ds["fit_start_day"],
        val_days=ds["val_days"],
        min_train_mean_units=ds["min_train_mean_units"],
        min_train_instock_days=ds["min_train_instock_days"],
        filename=fname,
        allow_holdout_eval=allow_holdout_eval,
        prereg_manifest_path=prereg_manifest_path,
        expected_prereg_sha256=expected_prereg_sha256,
    )
    rec = recover_demand(cohort, mode, seed=ds["seed"])
    return cohort, rec, rec, prereg_sha


def _run_arm(
    tape: ScenarioTape,
    policy: V2Policy,
    *,
    arm: str,
    measured_start_hour: int,
    measured_days: int,
    initial_on_hand: I64,
    config: V2Config,
    weights: Weights,
    expected_daily_rate: F64,
) -> tuple[V2Outcome, StoreMetrics]:
    out = run_tape(
        tape,
        policy,
        measured_start_hour=measured_start_hour,
        initial_on_hand=initial_on_hand,
        config=config,
    )
    if not out.conserved:
        raise RuntimeError(f"Conservation failure in arm={arm}, mode={tape.censoring_mode}")
    met = evaluate_outcome(
        tape,
        out,
        arm=arm,
        measured_days=measured_days,
        weights=weights,
        expected_daily_rate=expected_daily_rate,
    )
    return out, met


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
    overdisp: Any,
    emp_resids: F64,
    emp_x_max: F64,
    weights: Weights,
    bopt_samples: int,
    bopt_corr_mode: CorrelationMode,
    bopt_use_analytic: bool,
    seed: int,
) -> list[tuple[str, Callable[[], V2Policy]]]:
    """Construct all base arms including all 4 OR baselines (Bug 1 fix)."""
    phi_g = float(overdisp.global_phi)
    return [
        (
            "A",
            lambda: WasteAwareStaticPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                baseline.mean_table_168,
                k_a,
                waste_aware=True,
            ),
        ),
        (
            "B1",
            lambda: WasteAwareForecastPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                hourly_by_decision=eval_by_dec,
                factors=k_b1,
            ),
        ),
        (
            "BSP-low-EW",
            lambda: BSPLowEWPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                hourly_forecast=or_eval_hourly,
                overdispersion=phi_g,
            ),
        ),
        (
            "CBS",
            lambda: CappedBaseStockPolicy(
                eval_tape.suppliers, eval_tape.item_supplier, hourly_forecast=or_eval_hourly
            ),
        ),
        (
            "Emp-NV",
            lambda: EmpiricalNewsvendorPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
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
                eval_tape.suppliers,
                eval_tape.item_supplier,
                hourly_forecast=or_eval_hourly,
                weights=weights,
                overdispersion=phi_g,
            ),
        ),
        (
            "C-Null",
            lambda: DeepStockResidualPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                eval_tape.shelf_life_hours,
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
                eval_tape.suppliers,
                eval_tape.item_supplier,
                eval_tape.shelf_life_hours,
                overdispersion=overdisp,
                hourly_by_decision=eval_by_dec,
                prices=eval_tape.prices,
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
                eval_tape.suppliers,
                eval_tape.item_supplier,
                hourly_forecast=oracle_eval_h,
                factors=k_oracle,
                tail_mean_168=baseline.mean_table_168,
                day_of_week_start=eval_tape.day_of_week_start,
            ),
        ),
    ]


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
    skip_card: bool = False,
) -> Path:
    """Run lean Session 2 evaluation (no DP/stress/dead ablations)."""
    t0 = time.perf_counter()
    cfg = load_config(config_path)
    s2 = dict(cfg.get("session2", {}))
    torch.set_num_threads(int(s2.get("torch_threads", 2)))
    ds = extract_dataset_settings(cfg)
    seed = ds["seed"]
    suppliers = parse_suppliers(cfg["suppliers"])
    shelf_grid = tuple(int(x) for x in cfg["shelf_life_hours_grid"])
    base_price, weights = float(cfg.get("price", 1.0)), parse_weights(cfg.get("weights"))
    lgb_params = dict(cfg.get("lightgbm", {}))
    warmup_days = compute_warmup_days(suppliers, shelf_grid)
    max_lead = max(s.lead_time_hours for s in suppliers)
    max_shelf = max(shelf_grid)
    max_hor = max_shelf + max_lead + max(s.review_hours for s in suppliers) + 48
    rollout_h = max(
        int(s2.get("rollout_hours", max(ROLLOUT_HOURS, max_lead + max_shelf + 24))),
        max_lead + max_shelf + 24,
    )
    train_epochs, eval_every = (
        int(s2.get("train_epochs", TRAIN_EPOCHS)),
        int(s2.get("eval_every", TRAIN_EVAL_EVERY)),
    )
    train_seeds = tuple(int(s) for s in s2.get("train_seeds", DEFAULT_TRAIN_SEEDS))
    bopt_samples = (
        int(bopt_samples_override)
        if bopt_samples_override is not None
        else int(s2.get("bopt_samples", BOPT_SAMPLES))
    )
    corr_raw = str(s2.get("bopt_correlation_mode", BOPT_CORRELATION_MODE))
    bopt_corr: CorrelationMode = (
        "ar1_daily"
        if corr_raw == "ar1_daily"
        else ("shared_rollout" if corr_raw == "shared_rollout" else "independent_daily")
    )
    # Preserve YAML when CLI flag is omitted (override is None, Bug 5 fix).
    bopt_use_analytic = (
        bool(use_analytic_override)
        if use_analytic_override is not None
        else bool(s2.get("bopt_use_analytic", False))
    )
    do_drain_out = (
        bool(eval_drain_out) if eval_drain_out is not None else bool(s2.get("eval_drain_out", True))
    )
    weights_grid = str(weights_grid_override or s2.get("weights_grid", "primary")).lower()
    if weights_grid not in WEIGHTS_GRIDS:
        raise ValueError(f"invalid weights_grid {weights_grid!r}")
    do_card = bool(s2.get("run_card", True)) and not skip_card

    cfg_sha = hashlib.sha256(canonical_json(cfg).encode("utf-8")).hexdigest()
    run_id = f"session2_{datetime.now(tz=UTC).strftime('%Y%m%dT%H%M%SZ')}_{cfg_sha[:7]}"
    run_dir = output_dir / run_id
    ckpt_dir = run_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    if run_id_file is not None:
        run_id_file.parent.mkdir(parents=True, exist_ok=True)
        run_id_file.write_text(str(run_dir) + "\n", encoding="utf-8", newline="\n")

    default_modes = tuple(str(m) for m in s2.get("modes", SESSION2_MODES))
    modes = (
        ("synthetic_planted",)
        if (cfg.get("source") == "synthetic" and modes_override is None)
        else tuple(str(m) for m in (modes_override or default_modes))
    )
    packs = tuple(int(p) for p in (packs_override or s2.get("case_packs", SESSION2_CASE_PACKS)))

    ep_rows: list[dict[str, Any]] = []
    store_rows: list[dict[str, Any]] = []
    outcomes_by_cell: dict[str, dict[str, tuple[ScenarioTape, V2Outcome, float]]] = {}
    all_metrics: dict[tuple[str, int], dict[str, StoreMetrics]] = {}
    drain_by_cell: dict[tuple[str, int], dict[str, dict[int, float]]] = {}
    seeds_by_cell: dict[tuple[str, int], list[str]] = {}
    diag_by_arm: dict[tuple[str, int, str], dict[str, Any]] = {}
    verdicts: dict[tuple[str, int], dict[str, Any]] = {}
    raw_verdicts: dict[tuple[str, int], dict[str, Any]] = {}
    zs_verdicts: dict[tuple[str, int], dict[str, Any]] = {}
    holm_series: dict[str, tuple[Mapping[int, float], Mapping[int, float]]] = {}
    datasets_by_mode: dict[str, dict[str, Any]] = {}
    overdisp_meta: dict[str, dict[str, Any]] = {}
    bopt_stats: dict[str, dict[str, int]] = {}
    prereg_verified: str | None = None
    card_ctx: dict[str, Any] = {}

    for mode in modes:
        cohort_raw, rec, tr_rec, p_sha = _load_mode_data(
            cfg,
            mode=mode,
            data_dir=data_dir,
            download=download,
            allow_holdout_eval=allow_holdout_eval,
            prereg_manifest_path=prereg_manifest_path,
            expected_prereg_sha256=expected_prereg_sha256,
        )
        prereg_verified = p_sha or prereg_verified
        clear_oos = mode != "no_recovery"
        c_fit = cohort_from_recovered(cohort_raw, tr_rec, clear_oos=clear_oos)
        c_pred = _build_causal_predict_cohort(cohort_raw, tr_rec, clear_train_oos=clear_oos)
        sp = cohort_raw.splits
        datasets_by_mode[mode] = {
            "source_kind": cohort_raw.source_kind,
            "source_sha256": cohort_raw.source_sha256,
        }
        val_d, ev_d = sp.eval_start - sp.val_start, sp.total_days - sp.eval_start
        wu_val, wu_ev = min(warmup_days, max(val_d - 2, 0)), min(warmup_days, max(ev_d - 2, 0))
        ev_mdays = ev_d - wu_ev

        base = SeasonalMeanBaseline.fit(c_fit)
        b_g1: ForecastBundle = LightGBMForecaster.fit(
            c_fit, base, "history_only", horizon_days=1, seed=seed, lgb_params=lgb_params
        ).predict_daily_matrix(c_pred)
        b_g2: ForecastBundle = LightGBMForecaster.fit(
            c_fit, base, "history_only", horizon_days=2, seed=seed, lgb_params=lgb_params
        ).predict_daily_matrix(c_pred)
        q_rat = quantile_ratios_from_bundle(slice_bundle(b_g2, sp.val_start, sp.eval_start))
        tr_dec = build_causal_hourly_by_decision(
            bundle_gap1=b_g1,
            bundle_gap2=b_g2,
            tail_mean_168=base.mean_table_168,
            suppliers=suppliers,
            start_day=sp.train_start,
            end_day=sp.val_start,
            day_of_week_start=int(cohort_raw.dow[sp.train_start]),
            max_horizon_hours=max_hor,
        )
        va_dec = build_causal_hourly_by_decision(
            bundle_gap1=b_g1,
            bundle_gap2=b_g2,
            tail_mean_168=base.mean_table_168,
            suppliers=suppliers,
            start_day=sp.val_start,
            end_day=sp.eval_start,
            day_of_week_start=int(cohort_raw.dow[sp.val_start]),
            max_horizon_hours=max_hor,
        )
        ev_dec = build_causal_hourly_by_decision(
            bundle_gap1=b_g1,
            bundle_gap2=b_g2,
            tail_mean_168=base.mean_table_168,
            suppliers=suppliers,
            start_day=sp.eval_start,
            end_day=sp.total_days,
            day_of_week_start=int(cohort_raw.dow[sp.eval_start]),
            max_horizon_hours=max_hor,
        )
        or_va_h = build_oracle_hourly(cohort_raw, rec, base, sp.val_start, sp.eval_start)
        or_ev_h = build_oracle_hourly(cohort_raw, rec, base, sp.eval_start, sp.total_days)
        val_obs = np.rint(
            np.maximum(cohort_raw.hours_sale_units[:, sp.val_start : sp.eval_start, :], 0.0)
        ).sum(axis=-1)
        val_pred = b_g1.mean[:, sp.val_start : sp.eval_start]
        val_mask = np.asarray(
            ~cohort_raw.oos[:, sp.val_start : sp.eval_start, :].any(axis=-1), bool
        )
        emp_mask = val_mask & (val_pred > 0.1)
        emp_resids = (
            np.clip((val_obs[emp_mask] / val_pred[emp_mask]), 0.0, 10.0)
            if bool(emp_mask.any())
            else np.array([1.0], float)
        )

        for pack in packs:
            key = f"{mode}_p{pack}"
            assump = StoreAssumptions(
                suppliers=suppliers,
                shelf_life_hours_grid=shelf_grid,
                price=base_price,
                margin=weights.margin,
                beyond=weights.beyond,
                carrying=weights.carrying,
                case_pack=pack,
            )
            tr_t = build_store_tape(
                cohort_raw,
                tr_rec,
                assump,
                start_day=sp.train_start,
                end_day=sp.val_start,
                covariate_mode="history_only",
                seed=seed,
                name=f"tr_{key}",
            )
            va_t = build_store_tape(
                cohort_raw,
                rec,
                assump,
                start_day=sp.val_start,
                end_day=sp.eval_start,
                covariate_mode="history_only",
                seed=seed,
                name=f"va_{key}",
            )
            ev_t = build_store_tape(
                cohort_raw,
                rec,
                assump,
                start_day=sp.eval_start,
                end_day=sp.total_days,
                covariate_mode="history_only",
                seed=seed,
                name=f"ev_{key}",
            )
            init = initial_stock_from_means(ev_t.suppliers, ev_t.item_supplier, base.mean_table_168)
            ev_cfg = V2Config(enforce_case_pack=(pack > 1), record_decisions=True)
            def _make_val_a(
                f: F64, _t: ScenarioTape = va_t, _m: F64 = base.mean_table_168
            ) -> V2Policy:
                return WasteAwareStaticPolicy(
                    _t.suppliers, _t.item_supplier, _m, f, waste_aware=True
                )

            def _make_val_b1(
                f: F64, _t: ScenarioTape = va_t, _h: dict[int, F64] = va_dec
            ) -> V2Policy:
                return WasteAwareForecastPolicy(
                    _t.suppliers, _t.item_supplier, hourly_by_decision=_h, factors=f
                )

            def _make_val_or(
                f: F64,
                _t: ScenarioTape = va_t,
                _h: F64 = or_va_h,
                _m: F64 = base.mean_table_168,
            ) -> V2Policy:
                return WasteAwareForecastPolicy(
                    _t.suppliers,
                    _t.item_supplier,
                    hourly_forecast=_h,
                    factors=f,
                    tail_mean_168=_m,
                    day_of_week_start=_t.day_of_week_start,
                )

            k_a = tune_factors_on_validation(
                va_t, _make_val_a, measured_start_hour=wu_val * 24,
                initial_on_hand=init, grid=DEFAULT_FACTOR_GRID,
                tier_by=va_t.shelf_life_hours, weights=weights,
            )
            k_b1 = tune_factors_on_validation(
                va_t, _make_val_b1, measured_start_hour=wu_val * 24,
                initial_on_hand=init, grid=DEFAULT_FACTOR_GRID,
                tier_by=va_t.shelf_life_hours, weights=weights,
            )
            k_or = tune_factors_on_validation(
                va_t, _make_val_or, measured_start_hour=wu_val * 24,
                initial_on_hand=init, grid=DEFAULT_FACTOR_GRID,
                tier_by=va_t.shelf_life_hours, weights=weights,
            )
            od = fit_overdispersion(
                val_obs,
                val_pred,
                val_mask=(val_mask if int(val_mask.sum()) >= 30 else None),
                shelf_life_hours=ev_t.shelf_life_hours,
                stratify_by="shelf_life",
            )
            overdisp_meta[key] = {
                "global_phi": float(od.global_phi),
                "daily_ar1_rho": float(od.daily_ar1_rho),
            }
            cf_ds = compute_counterfactual_action_costs(
                tr_t,
                initial_on_hand=init,
                fit_start_hour=max(sp.fit_start, 28) * 24,
                train_end_hour=int(tr_t.demand.shape[0]),
                rollout_hours=rollout_h,
                b1_factors=k_b1,
                hourly_by_decision=tr_dec,
                quantile_ratios=q_rat,
                alpha_grid=DEFAULT_ALPHA_GRID,
                weights=weights,
                enforce_case_pack=(pack > 1),
                covariate_mode="history_only",
            )

            raw_ev_g2 = b_g2.hourly_table[sp.eval_start : sp.total_days].reshape(
                -1, ev_t.demand.shape[1]
            )
            or_ev_hourly = _pad_hourly_with_tail(
                raw_ev_g2, base.mean_table_168, ev_t.day_of_week_start, ev_t.demand.shape[1]
            )
            emp_x_max = np.maximum(
                np.ceil(base.daily_rate * (ev_t.shelf_life_hours / 24.0 + max_lead / 24.0) * 4.0),
                ev_t.case_pack.astype(float),
            )
            drain_t = (
                _build_shared_drain_tape(
                    ev_t, base.mean_table_168, drain_hours=max_lead + max_shelf
                )
                if do_drain_out
                else None
            )

            def drain_tail(
                _t: ScenarioTape = ev_t,
                _m: F64 = base.mean_table_168,
                _ka: F64 = k_a,
            ) -> V2Policy:
                return WasteAwareStaticPolicy(
                    _t.suppliers, _t.item_supplier, _m, _ka, waste_aware=True
                )

            m_arm: dict[str, StoreMetrics] = {}
            dec_arm: dict[str, tuple[DecisionRecord, ...]] = {}
            c_out: dict[str, tuple[ScenarioTape, V2Outcome, float]] = {}
            c_dr: dict[str, dict[int, float]] = {}
            base_arms = _build_base_arm_factories(
                eval_tape=ev_t,
                baseline=base,
                k_a=k_a,
                k_b1=k_b1,
                k_oracle=k_or,
                eval_by_dec=ev_dec,
                or_eval_hourly=or_ev_hourly,
                oracle_eval_h=or_ev_h,
                q_ratios=q_rat,
                overdisp=od,
                emp_resids=emp_resids,
                emp_x_max=emp_x_max,
                weights=weights,
                bopt_samples=bopt_samples,
                bopt_corr_mode=bopt_corr,
                bopt_use_analytic=bopt_use_analytic,
                seed=seed,
            )
            for arm_id, pfn in base_arms:
                pol = pfn()
                ta = time.perf_counter()
                out, met = _run_arm(
                    ev_t,
                    pol,
                    arm=arm_id,
                    measured_start_hour=wu_ev * 24,
                    measured_days=ev_mdays,
                    initial_on_hand=init,
                    config=ev_cfg,
                    weights=weights,
                    expected_daily_rate=base.daily_rate,
                )
                ams = (time.perf_counter() - ta) * 1000.0
                dr = (
                    _eval_drain_cost(
                        ev_t,
                        drain_t,
                        pfn,
                        drain_tail,
                        measured_start_hour=wu_ev * 24,
                        measured_days=float(ev_mdays),
                        initial_on_hand=init,
                        config=ev_cfg,
                        weights=weights,
                    )
                    if (drain_t is not None and arm_id != "O-Oracle")
                    else None
                )
                if dr is not None:
                    c_dr[arm_id] = dr
                if isinstance(pol, ForecastStochasticOptPolicy):
                    bopt_stats[f"{key}:{arm_id}"] = {
                        "analytic_evals": pol.analytic_evals,
                        "crn_evals": pol.crn_evals,
                    }
                if arm_id == "C-Null" and isinstance(pol, DeepStockResidualPolicy):
                    diag_by_arm[(mode, pack, arm_id)] = pol.diagnostics()
                m_arm[arm_id], dec_arm[arm_id], c_out[arm_id] = (
                    met,
                    out.decisions,
                    (ev_t, out, float(ev_mdays)),
                )
                store_rows.extend(
                    per_store_rows_for_arm(
                        ev_t,
                        out,
                        cell=key,
                        seed=seed,
                        arm=arm_id,
                        measured_days=float(ev_mdays),
                        weights=weights,
                        drain_by_store=dr,
                        arm_latency_ms=ams,
                    )
                )

            assert_same_orders(dec_arm["B1"], dec_arm["C-Null"], f"{key}:C-Null==B1")
            seed_arms: list[str] = []
            best_val, best_arm = math.inf, ""
            for tr_s in train_seeds:
                sa = f"C-Residual-s{tr_s}"
                seed_arms.append(sa)
                tr_b = train_residual_policy(
                    cf_ds,
                    val_tape=va_t,
                    val_initial_on_hand=init,
                    val_measured_start_hour=wu_val * 24,
                    b1_factors=k_b1,
                    val_hourly_by_decision=va_dec,
                    quantile_ratios=q_rat,
                    seed=tr_s,
                    reg_lambdas=DEFAULT_REG_LAMBDAS,
                    epochs=train_epochs,
                    eval_every=eval_every,
                    enforce_case_pack=(pack > 1),
                    weights=weights,
                )
                ckp = ckpt_dir / f"{key}_seed{tr_s}.json"
                save_checkpoint(
                    ckp,
                    tr_b.net,
                    feat_mean=tr_b.feat_mean,
                    feat_std=tr_b.feat_std,
                    alpha_grid=tr_b.alpha_grid,
                    feature_names=tr_b.feature_names,
                    covariate_mode=tr_b.covariate_mode,
                )
                pm = DeepStockResidualPolicy(
                    ev_t.suppliers,
                    ev_t.item_supplier,
                    ev_t.shelf_life_hours,
                    net=tr_b.net,
                    feat_mean=tr_b.feat_mean,
                    feat_std=tr_b.feat_std,
                    alpha_grid=tr_b.alpha_grid,
                    factors=k_b1,
                    hourly_by_decision=ev_dec,
                    quantile_ratios=q_rat,
                    covariate_mode=tr_b.covariate_mode,
                )
                ta = time.perf_counter()
                out_m, met_m = _run_arm(
                    ev_t,
                    pm,
                    arm=sa,
                    measured_start_hour=wu_ev * 24,
                    measured_days=ev_mdays,
                    initial_on_hand=init,
                    config=ev_cfg,
                    weights=weights,
                    expected_daily_rate=base.daily_rate,
                )
                sms = (time.perf_counter() - ta) * 1000.0
                def pr_fn(
                    _ck: Path = ckp,
                    _t: ScenarioTape = ev_t,
                    _k: F64 = k_b1,
                    _h: dict[int, F64] = ev_dec,
                    _q: dict[str, F64] = q_rat,
                ) -> DeepStockResidualPolicy:
                    return make_residual_policy_from_checkpoint(
                        _ck,
                        suppliers=_t.suppliers,
                        item_supplier=_t.item_supplier,
                        shelf_life_hours=_t.shelf_life_hours,
                        factors=_k,
                        hourly_by_decision=_h,
                        quantile_ratios=_q,
                    )
                dr_s = (
                    _eval_drain_cost(
                        ev_t,
                        drain_t,
                        pr_fn,
                        drain_tail,
                        measured_start_hour=wu_ev * 24,
                        measured_days=float(ev_mdays),
                        initial_on_hand=init,
                        config=ev_cfg,
                        weights=weights,
                    )
                    if drain_t is not None
                    else None
                )
                if dr_s is not None:
                    c_dr[sa] = dr_s
                assert_same_orders(
                    out_m.decisions,
                    run_tape(
                        ev_t,
                        pr_fn(),
                        measured_start_hour=wu_ev * 24,
                        initial_on_hand=init,
                        config=ev_cfg,
                    ).decisions,
                    f"{key}:{sa}:reload",
                )
                m_arm[sa], dec_arm[sa], c_out[sa], diag_by_arm[(mode, pack, sa)] = (
                    met_m,
                    out_m.decisions,
                    (ev_t, out_m, float(ev_mdays)),
                    pm.diagnostics(),
                )
                store_rows.extend(
                    per_store_rows_for_arm(
                        ev_t,
                        out_m,
                        cell=key,
                        seed=tr_s,
                        arm=sa,
                        measured_days=float(ev_mdays),
                        weights=weights,
                        drain_by_store=dr_s,
                        arm_latency_ms=sms,
                    )
                )
                if tr_b.best_val_cost < best_val:
                    best_val, best_arm = tr_b.best_val_cost, sa

            (
                all_metrics[(mode, pack)],
                outcomes_by_cell[key],
                drain_by_cell[(mode, pack)],
                seeds_by_cell[(mode, pack)],
            ) = m_arm, c_out, c_dr, seed_arms
            raw_verdicts[(mode, pack)] = store_metric_verdict(
                {a: m.per_store_cost for a, m in m_arm.items()},
                {a: m.total_cost_per_day for a, m in m_arm.items()},
                {a: m.fill_rate for a, m in m_arm.items()},
                seed_arms,
                seed=seed,
                metric_name="raw_cost",
                holm_rejected_bopt={s: False for s in seed_arms},
            )
            zs_store = {
                a: {
                    sid: m_arm[a].per_store_cost[sid]
                    + math.fsum(
                        float(t_a.prices[int(i)] * weights.waste * o_a.end_on_hand[int(i)] / md_a)
                        for i in np.nonzero(t_a.store_ids == sid)[0]
                    )
                    for sid in m_arm[a].per_store_cost
                }
                for a, (t_a, o_a, md_a) in c_out.items()
            }
            zs_verdicts[(mode, pack)] = store_metric_verdict(
                zs_store,
                {a: m.terminal_adj_cost_zero_salvage for a, m in m_arm.items()},
                {a: m.fill_rate for a, m in m_arm.items()},
                seed_arms,
                seed=seed,
                metric_name="zs_cost",
                holm_rejected_bopt={s: False for s in seed_arms},
            )
            p_map = (
                c_dr
                if (do_drain_out and all(a in c_dr for a in ("A", "B1", "B-Opt", *seed_arms)))
                else {a: m.per_store_cost for a, m in m_arm.items()}
            )
            for sa in seed_arms:
                holm_series[f"{key}:{sa}"] = (p_map["B-Opt"], p_map[sa])
            for arm_id, m in m_arm.items():
                di = diag_by_arm.get((mode, pack, arm_id), {})
                ep_rows.append(
                    {
                        "mode": mode,
                        "case_pack": pack,
                        "arm": arm_id,
                        "total_cost_per_day": f"{m.total_cost_per_day:.6f}",
                        "terminal_adj_cost_zero_salvage": f"{m.terminal_adj_cost_zero_salvage:.6f}",
                        "waste_units": m.waste_units,
                        "waste_share": f"{m.waste_share:.6f}",
                        "lost_units": m.lost_units,
                        "fill_rate": f"{m.fill_rate:.6f}",
                        "osa_rate": f"{m.osa_rate:.6f}",
                        "fallback_count": m.fallback_count,
                        "constraint_violations": m.constraint_violations,
                        "override_rate": f"{float(di['override_rate']):.6f}"
                        if "override_rate" in di
                        else "",
                        "pack_rounded_rate": f"{float(di['pack_rounded_rate']):.6f}"
                        if "pack_rounded_rate" in di
                        else "",
                        "alpha_bound_rate": f"{float(di['alpha_bound_rate']):.6f}"
                        if "alpha_bound_rate" in di
                        else "",
                        "alpha_mean": f"{float(di['alpha_mean']):.6f}"
                        if "alpha_mean" in di
                        else "",
                    }
                )
            if mode == modes[0] and (pack == 6 or not card_ctx):
                card_ctx = {
                    "assumptions": assump,
                    "eval_tape": ev_t,
                    "daily_rate": base.daily_rate,
                    "measured_start_hour": wu_ev * 24,
                    "decisions_by_arm": {
                        "A": list(dec_arm["A"]),
                        "B1": list(dec_arm["B1"]),
                        "B-Opt": list(dec_arm["B-Opt"]),
                        "C-Residual": list(dec_arm[best_arm]),
                    },
                }

    card_md = ""
    if do_card and card_ctx:
        _, card_mp = write_decision_card(
            build_decision_card(
                card_ctx["decisions_by_arm"],
                card_ctx["assumptions"],
                tape=card_ctx["eval_tape"],
                expected_daily_rate=card_ctx["daily_rate"],
                measured_start_hour=card_ctx["measured_start_hour"],
            ),
            run_dir,
        )
        card_md = card_mp.read_text(encoding="utf-8")
    v_holm = holm_adjust_paired_bca(holm_series, seed=seed)
    hyps = v_holm["hypotheses"]
    for ct, m_arm in sorted(all_metrics.items()):
        key, sa_list, cd = f"{ct[0]}_p{ct[1]}", seeds_by_cell[ct], drain_by_cell[ct]
        hf = {
            sa: bool(hyps.get(f"{key}:{sa}", {}).get("holm_rejected_025", False)) for sa in sa_list
        }
        if do_drain_out and all(a in cd for a in ("A", "B1", "B-Opt", *sa_list)):
            verdicts[ct] = store_metric_verdict(
                cd,
                {
                    a: math.fsum(float(v) for v in cd[a].values())
                    for a in ("A", "B1", "B-Opt", *sa_list)
                },
                {a: m.fill_rate for a, m in m_arm.items()},
                sa_list,
                seed=seed,
                metric_name="drain_cost",
                holm_rejected_bopt=hf,
            )
        else:
            verdicts[ct] = store_metric_verdict(
                {a: m.per_store_cost for a, m in m_arm.items()},
                {a: m.total_cost_per_day for a, m in m_arm.items()},
                {a: m.fill_rate for a, m in m_arm.items()},
                sa_list,
                seed=seed,
                metric_name="raw_cost",
                holm_rejected_bopt=hf,
            )
    if weights_grid == "band" and outcomes_by_cell:
        write_json(run_dir / "band_sensitivity.json", evaluate_band_sensitivity(outcomes_by_cell))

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
        "train_seeds": list(train_seeds),
        "modes": list(modes),
        "case_packs": list(packs),
        "rollout_hours": rollout_h,
        "weights_grid": weights_grid,
        "eval_drain_out": do_drain_out,
        "primary_verdict_metric": "drain_cost" if do_drain_out else "raw_cost",
        "bopt_samples": bopt_samples,
        "bopt_correlation_mode": bopt_corr,
        "bopt_use_analytic": bopt_use_analytic,
        "bopt_eval_stats": bopt_stats,
        "overdispersion": overdisp_meta,
        "datasets_by_mode": datasets_by_mode,
        "prereg_manifest_sha256": prereg_verified,
        "peak_rss_mb": round(get_peak_rss_mb(), 2),
        "runtime_seconds": round(time.perf_counter() - t0, 3),
        "verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(verdicts.items())},
        "raw_cost_verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(raw_verdicts.items())},
        "zs_cost_verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(zs_verdicts.items())},
        "verdicts_holm": v_holm,
    }
    write_json(run_dir / "manifest.json", manifest)
    write_csv(run_dir / "session2_episodes.csv", ep_rows)
    write_csv(run_dir / "store_metrics.csv", store_rows)
    (run_dir / "summary.md").write_text(
        render_summary_md(
            run_id=run_id,
            manifest=manifest,
            all_metrics=all_metrics,
            diag_by_arm=diag_by_arm,
            verdicts=verdicts,
            card_md=card_md,
        ),
        encoding="utf-8",
        newline="\n",
    )
    return run_dir


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run Synapse Replenishment v2 Session 2 suite.")
    p.add_argument(
        "--config", type=Path, default=Path("synapse_replenishment/configs/session1_dev.yaml")
    )
    p.add_argument("--data-dir", type=Path, default=Path("data/freshretailnet"))
    p.add_argument("--download", action="store_true")
    p.add_argument("--output-dir", type=Path, default=Path("artifacts/replenishment_v2"))
    p.add_argument("--modes", type=str, default=None)
    p.add_argument("--case-packs", type=str, default=None)
    p.add_argument("--bopt-samples", type=int, default=None)
    p.add_argument("--weights-grid", type=str, choices=WEIGHTS_GRIDS, default=None)
    p.add_argument("--use-analytic", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--eval-drain-out", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--allow-holdout-eval", action="store_true")
    p.add_argument("--prereg-manifest", type=Path, default=None)
    p.add_argument("--prereg-sha256", type=str, default=None)
    p.add_argument("--run-id-file", type=Path, default=None)
    p.add_argument("--skip-card", action="store_true")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    args = _build_parser().parse_args(argv)
    run_session2(
        args.config,
        data_dir=args.data_dir,
        download=bool(args.download),
        output_dir=args.output_dir,
        modes_override=[m.strip() for m in args.modes.split(",") if m.strip()]
        if args.modes
        else None,
        packs_override=[int(p.strip()) for p in args.case_packs.split(",") if p.strip()]
        if args.case_packs
        else None,
        bopt_samples_override=args.bopt_samples,
        use_analytic_override=args.use_analytic,
        weights_grid_override=args.weights_grid,
        eval_drain_out=args.eval_drain_out,
        allow_holdout_eval=bool(args.allow_holdout_eval),
        prereg_manifest_path=args.prereg_manifest,
        expected_prereg_sha256=args.prereg_sha256,
        run_id_file=args.run_id_file,
        skip_card=bool(args.skip_card),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
