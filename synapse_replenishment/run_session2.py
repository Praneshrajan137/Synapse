"""CLI runner for Synapse Replenishment v2 Session 2 (+ Session 3 preview).

Runs:
1. Exact Bellman DP micro-benchmark (`exact_dp.py`): measures exact DP* vs tuned I2.
2. Head-to-head comparison on `exposure_profile` (FreshRetailNet-50K) and
   `synthetic_planted` (known hidden ground truth) across `case_pack in (1, 6)`:
   `A`, `B1`, `B-Opt`, `C-Null` (exact B1 parity), `C-Residual` (3 seeds: 101, 202, 303),
   and `O-Oracle [inadmissible]`.
3. 8-scenario operational robustness & validity stress suite (`stress.py`).
4. Inspectable single SKU-day Decision Card (`decision_card.py`).

All FreshRetailNet results are explicitly labeled EXPLORATORY (real-data-informed
simulated replay, not pristine holdout, not realized retailer savings).
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import logging
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt
import torch

from synapse_replenishment.censoring import (
    RecoveredDemand,
    build_synthetic_planted_cohort,
    recover_demand,
)
from synapse_replenishment.decision_card import (
    build_decision_card,
    write_decision_card,
)
from synapse_replenishment.env import (
    DecisionRecord,
    V2Config,
    V2Outcome,
    V2Policy,
    initial_stock_from_means,
    run_tape,
)
from synapse_replenishment.exact_dp import dp_benchmark_summary, run_dp_micro_benchmark
from synapse_replenishment.forecast import (
    ForecastBundle,
    LightGBMForecaster,
    SeasonalMeanBaseline,
)
from synapse_replenishment.learned_policy import (
    DEFAULT_ALPHA_GRID,
    DEFAULT_REG_LAMBDAS,
    DEFAULT_TRAIN_SEEDS,
    CorrelationMode,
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
from synapse_replenishment.manifest import (
    ATTRIBUTION,
    PINNED_REVISION,
    CohortData,
    StoreAssumptions,
    download_freshretailnet,
    load_cohort,
    load_config,
)
from synapse_replenishment.metrics import StoreMetrics, evaluate_outcome, paired_store_bootstrap
from synapse_replenishment.policies import (
    DEFAULT_FACTOR_GRID,
    HOURS_PER_DAY,
    WasteAwareForecastPolicy,
    WasteAwareStaticPolicy,
    tune_factors_on_validation,
)
from synapse_replenishment.run import (
    EXPLORATORY_LABEL,
    _build_oracle_hourly,
    _canonical_json,
    _cohort_from_recovered,
    _compute_warmup_days,
    _extract_dataset_settings,
    _get_git_sha,
    _get_peak_rss_mb,
    _package_versions,
    _parse_suppliers,
    _parse_weights,
    _slice_bundle,
    _write_json,
)
from synapse_replenishment.stress import (
    render_stress_markdown,
    run_stress_suite,
    stress_results_to_dict,
)
from synapse_replenishment.tape import ScenarioTape, build_store_tape

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from synapse_kernel.release.objective import Weights

logger = logging.getLogger(__name__)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]

SESSION2_MODES: Final[tuple[str, ...]] = ("exposure_profile", "synthetic_planted")
SESSION2_CASE_PACKS: Final[tuple[int, ...]] = (1, 6)
ROLLOUT_HOURS: Final[int] = 96
TRAIN_EPOCHS: Final[int] = 20
TRAIN_EVAL_EVERY: Final[int] = 5
BOPT_SAMPLES: Final[int] = 64
BOPT_MAX_CANDIDATES: Final[int] = 15
BOPT_CORRELATION_MODE: Final[CorrelationMode] = "independent_daily"


def _paired_store_stats(
    base_costs: dict[int, float],
    cand_costs: dict[int, float],
) -> tuple[float, float | None]:
    """Return ``(win_rate, cohens_d)`` for ``cand < base`` across shared store IDs."""
    shared = sorted(set(base_costs) & set(cand_costs))
    if not shared:
        return 0.0, None
    diffs = np.array([cand_costs[s] - base_costs[s] for s in shared], dtype=np.float64)
    win_rate = float(np.mean(diffs < 0.0))
    if diffs.size < 2:
        return win_rate, None
    sd = float(np.std(diffs, ddof=1))
    if sd <= 1e-12:
        return win_rate, None
    return win_rate, float(np.mean(diffs) / sd)


def _assert_same_orders(
    dec_a: Sequence[DecisionRecord],
    dec_b: Sequence[DecisionRecord],
    label: str,
) -> None:
    if len(dec_a) != len(dec_b):
        raise AssertionError(f"{label}: decision count mismatch {len(dec_a)} != {len(dec_b)}")
    for ra, rb in zip(dec_a, dec_b, strict=True):
        if ra.hour != rb.hour or ra.item_index != rb.item_index:
            raise AssertionError(f"{label}: decision key mismatch {ra} vs {rb}")
        if ra.projected_order != rb.projected_order:
            raise AssertionError(
                f"{label}: order mismatch at h={ra.hour} i={ra.item_index}: "
                f"{ra.projected_order} != {rb.projected_order}"
            )


def _load_mode_data(
    cfg: dict[str, Any],
    *,
    mode: str,
    data_dir: Path,
    download: bool,
) -> tuple[CohortData, RecoveredDemand, RecoveredDemand]:
    ds_cfg = _extract_dataset_settings(cfg)
    seed = ds_cfg["seed"]
    train_days = ds_cfg["train_days"]
    fit_start_day = ds_cfg["fit_start_day"]
    val_days = ds_cfg["val_days"]

    if mode == "synthetic_planted" or cfg.get("source") == "synthetic":
        syn_cfg = cfg.get("synthetic_planted", cfg.get("synthetic", {}))
        syn_seed = int(syn_cfg.get("seed", seed))
        cohort, true_hourly = build_synthetic_planted_cohort(
            n_stores=int(syn_cfg.get("n_stores", 8)),
            series_per_store=int(syn_cfg.get("series_per_store", 15)),
            total_days=int(syn_cfg.get("total_days", 90)),
            seed=syn_seed,
            train_days=train_days,
            fit_start_day=fit_start_day,
            val_days=val_days,
        )
        eval_rec = recover_demand(cohort, mode, seed=syn_seed, planted_true_hourly=true_hourly)
        train_rec = (
            recover_demand(
                cohort,
                "exposure_profile",
                seed=syn_seed,
                planted_true_hourly=true_hourly,
            )
            if mode == "synthetic_planted"
            else eval_rec
        )
        return cohort, eval_rec, train_rec

    parquet_path = data_dir / "train.parquet"
    if not parquet_path.is_file():
        if download:
            download_freshretailnet(data_dir)
        else:
            raise FileNotFoundError(
                f"Missing {parquet_path}; pass --download to fetch pinned FreshRetailNet-50K."
            )
    cohort = load_cohort(
        data_dir,
        max_stores=ds_cfg["max_stores"],
        max_series=ds_cfg["max_series"],
        seed=seed,
        train_days=train_days,
        fit_start_day=fit_start_day,
        val_days=val_days,
        min_train_mean_units=ds_cfg["min_train_mean_units"],
        min_train_instock_days=ds_cfg["min_train_instock_days"],
    )
    rec = recover_demand(cohort, mode, seed=seed)
    return cohort, rec, rec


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
    outcome = run_tape(
        tape,
        policy,
        measured_start_hour=measured_start_hour,
        initial_on_hand=initial_on_hand,
        config=config,
    )
    if not outcome.conserved:
        raise RuntimeError(f"Conservation failure in arm={arm}, mode={tape.censoring_mode}")
    metrics = evaluate_outcome(
        tape,
        outcome,
        arm=arm,
        measured_days=measured_days,
        weights=weights,
        expected_daily_rate=expected_daily_rate,
    )
    return outcome, metrics


def _cell_verdict(
    metrics_by_arm: dict[str, StoreMetrics],
    seed_arms: Sequence[str],
    *,
    seed: int,
    max_fill_drop: float = 0.01,
) -> dict[str, Any]:
    base_a = metrics_by_arm["A"]
    base_b1 = metrics_by_arm["B1"]
    base_bopt = metrics_by_arm["B-Opt"]

    bopt_vs_b1 = paired_store_bootstrap(base_b1.per_store_cost, base_bopt.per_store_cost, seed=seed)
    bopt_beats_b1 = (
        bopt_vs_b1[2] < 0.0 and (base_bopt.fill_rate - base_b1.fill_rate) >= -max_fill_drop
    )

    seed_checks: list[dict[str, Any]] = []
    all_beat_b1 = True
    all_beat_bopt = True
    for s_arm in seed_arms:
        m = metrics_by_arm[s_arm]
        ci_a = paired_store_bootstrap(base_a.per_store_cost, m.per_store_cost, seed=seed)
        ci_b1 = paired_store_bootstrap(base_b1.per_store_cost, m.per_store_cost, seed=seed)
        ci_bopt = paired_store_bootstrap(base_bopt.per_store_cost, m.per_store_cost, seed=seed)
        win_b1, d_b1 = _paired_store_stats(base_b1.per_store_cost, m.per_store_cost)
        win_bopt, d_bopt = _paired_store_stats(base_bopt.per_store_cost, m.per_store_cost)
        fill_ok_b1 = (m.fill_rate - base_b1.fill_rate) >= -max_fill_drop
        fill_ok_bopt = (m.fill_rate - base_bopt.fill_rate) >= -max_fill_drop
        beats_b1 = (ci_b1[2] < 0.0) and fill_ok_b1
        beats_bopt = (ci_bopt[2] < 0.0) and fill_ok_bopt
        all_beat_b1 = all_beat_b1 and beats_b1
        all_beat_bopt = all_beat_bopt and beats_bopt
        seed_checks.append(
            {
                "arm": s_arm,
                "cost_per_day": m.total_cost_per_day,
                "fill_rate": m.fill_rate,
                "delta_vs_A_ci95": list(ci_a),
                "delta_vs_B1_ci95": list(ci_b1),
                "delta_vs_BOpt_ci95": list(ci_bopt),
                "win_rate_vs_B1": win_b1,
                "cohens_d_vs_B1": d_b1,
                "win_rate_vs_BOpt": win_bopt,
                "cohens_d_vs_BOpt": d_bopt,
                "beats_B1": beats_b1,
                "beats_BOpt": beats_bopt,
            }
        )

    n_seeds = len(seed_arms)
    if all_beat_b1 and all_beat_bopt:
        verdict = "learned_policy_wins"
        rationale = (
            f"All {n_seeds} C-Residual seeds beat both B1 and B-Opt (95% CI < 0) "
            "with fill within 1 pp."
        )
    elif bopt_beats_b1 and not all_beat_bopt:
        verdict = "b_opt_captures_gain"
        rationale = (
            f"B-Opt beats B1 (95% CI < 0) and C-Residual does not consistently beat B-Opt "
            f"across all {n_seeds} seeds."
        )
    elif all_beat_b1 and not all_beat_bopt:
        verdict = "beats_b1_not_bopt"
        rationale = (
            f"C-Residual beats B1 across all {n_seeds} seeds, but does not clear B-Opt with CI < 0 "
            f"across all {n_seeds} seeds."
        )
    else:
        verdict = "b1_sufficient_or_inconclusive"
        rationale = (
            f"C-Residual does not consistently beat both B1 and B-Opt across all {n_seeds} seeds "
            "with fill within 1 pp."
        )

    mean_cost = float(np.mean([metrics_by_arm[s].total_cost_per_day for s in seed_arms]))
    std_cost = float(np.std([metrics_by_arm[s].total_cost_per_day for s in seed_arms]))
    return {
        "verdict": verdict,
        "rationale": rationale,
        "c_residual_mean_cost": mean_cost,
        "c_residual_std_cost": std_cost,
        "bopt_vs_b1_ci95": list(bopt_vs_b1),
        "bopt_beats_b1": bopt_beats_b1,
        "seed_checks": seed_checks,
    }


def _write_csv(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8", newline="\n")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _render_summary_md(
    *,
    run_id: str,
    manifest: dict[str, Any],
    dp_summary: dict[str, Any] | None,
    all_metrics: dict[tuple[str, int], dict[str, StoreMetrics]],
    diag_by_arm: dict[tuple[str, int, str], dict[str, Any]],
    verdicts: dict[tuple[str, int], dict[str, Any]],
    stress_md: str,
    card_md: str,
) -> str:
    lines: list[str] = [
        f"# Synapse Replenishment v2 — Session 2 Summary (`{run_id}`)",
        "",
        f"> **Label**: {EXPLORATORY_LABEL}",
        "",
        "## Run Metadata",
        f"- **Git SHA**: `{manifest['git_sha']}`",
        f"- **Seed**: `{manifest['seed']}` | "
        f"**Runtime**: `{manifest['runtime_seconds']:.2f}s` | "
        f"**Peak RSS**: `{manifest['peak_rss_mb']:.1f} MiB`",
        f"- **Training Seeds**: `{manifest['train_seeds']}` | "
        f"**Rollout Hours**: `{manifest['rollout_hours']}` | "
        f"**B-Opt**: `M={manifest['bopt_samples']}`, "
        f"`mode={manifest['bopt_correlation_mode']}`, "
        f"`analytic={manifest['bopt_use_analytic']}`",
        "",
    ]
    if dp_summary is not None:
        lines.extend(
            [
                "## Part 1 — Exact Bellman DP Micro-Benchmark (`DP*` vs tuned `I2`)",
                f"- Specs: `{dp_summary['count']}` | "
                f"Dominance violations: `{dp_summary['dominance_violations']}` | "
                f"Max truncation tail: `{dp_summary['max_truncation_tail_prob']:.2e}`",
                f"- Overall `i2_gap_pct`: min `{dp_summary['min_i2_gap_pct']:.2f}%`, "
                f"median `{dp_summary['median_i2_gap_pct']:.2f}%`, "
                f"mean `{dp_summary['mean_i2_gap_pct']:.2f}%`, "
                f"p90 `{dp_summary['p90_i2_gap_pct']:.2f}%`, "
                f"max `{dp_summary['max_i2_gap_pct']:.2f}%` "
                f"(worst: `{dp_summary['worst_case']['spec_name']}`)",
                f"- Worst regime: `{dp_summary['worst_regime']['regime']}` "
                f"(median `{dp_summary['worst_regime']['median_gap_pct']:.2f}%`, "
                f"max `{dp_summary['worst_regime']['max_gap_pct']:.2f}%`)",
                f"- {dp_summary['comparison_to_farrington']}",
                "",
            ]
        )
    else:
        lines.extend(["## Part 1 — Exact Bellman DP Micro-Benchmark", "- Skipped.", ""])
    lines.extend(["## Part 2 — Head-to-Head Evaluation (Unseen Eval Tape)", ""])

    for (mode, pack), m_by_arm in sorted(all_metrics.items()):
        lines.extend(
            [
                f"### Mode: `{mode}` | Case Pack: `{pack}`",
                "",
                "| Arm | Cost/day (raw) | Zero-Salv | Fill | OSA | Waste% | "
                "Override | Clip | Alpha | Violations |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        ordered = [
            "A",
            "B1",
            "C-Null",
            "B-Opt",
            "B-Opt-AR1",
            "B-Opt-SharedLegacy",
            *(f"C-Residual-s{s}" for s in manifest["train_seeds"]),
            "O-Oracle",
        ]
        for arm in ordered:
            if arm not in m_by_arm:
                continue
            m = m_by_arm[arm]
            diag = diag_by_arm.get((mode, pack, arm), {})
            ovr = f"{100.0 * float(diag['override_rate']):.1f}%" if "override_rate" in diag else "-"
            clp = f"{100.0 * float(diag['clip_rate']):.1f}%" if "clip_rate" in diag else "-"
            alp = f"{float(diag['alpha_mean']):.3f}" if "alpha_mean" in diag else "-"
            lines.append(
                f"| {arm} | {m.total_cost_per_day:.3f} | {m.terminal_adj_cost_zero_salvage:.3f} | "
                f"{m.fill_rate:.3f} | {m.osa_rate:.3f} | {100.0 * m.waste_share:.2f}% | "
                f"{ovr} | {clp} | {alp} | {m.constraint_violations} |"
            )
        vd = verdicts[(mode, pack)]
        lines.extend(
            [
                "",
                f"**Verdict (`{mode}`, pack={pack})**: `{vd['verdict']}` — {vd['rationale']} "
                f"(C-Residual mean `{vd['c_residual_mean_cost']:.3f}` ± "
                f"`{vd['c_residual_std_cost']:.3f}`; B-Opt vs B1 "
                f"`{vd['bopt_vs_b1_ci95'][0]:+.3f} "
                f"[{vd['bopt_vs_b1_ci95'][1]:+.3f}, {vd['bopt_vs_b1_ci95'][2]:+.3f}]`).",
                "",
            ]
        )
        for sc in vd["seed_checks"]:
            win_b1 = sc.get("win_rate_vs_B1")
            win_bopt = sc.get("win_rate_vs_BOpt")
            d_bopt = sc.get("cohens_d_vs_BOpt")
            win_txt = (
                f", store-win B1 `{100.0 * win_b1:.0f}%` / B-Opt `{100.0 * win_bopt:.0f}%`"
                if win_b1 is not None and win_bopt is not None
                else ""
            )
            d_txt = f", d=`{d_bopt:+.2f}`" if d_bopt is not None else ""
            lines.append(
                f"- `{sc['arm']}`: ΔvsA `{sc['delta_vs_A_ci95'][0]:+.3f} "
                f"[{sc['delta_vs_A_ci95'][1]:+.3f}, {sc['delta_vs_A_ci95'][2]:+.3f}]`, "
                f"ΔvsB1 `{sc['delta_vs_B1_ci95'][0]:+.3f} "
                f"[{sc['delta_vs_B1_ci95'][1]:+.3f}, {sc['delta_vs_B1_ci95'][2]:+.3f}]` "
                f"(beats={sc['beats_B1']}), "
                f"ΔvsB-Opt `{sc['delta_vs_BOpt_ci95'][0]:+.3f} "
                f"[{sc['delta_vs_BOpt_ci95'][1]:+.3f}, {sc['delta_vs_BOpt_ci95'][2]:+.3f}]` "
                f"(beats={sc['beats_BOpt']}){win_txt}{d_txt}"
            )
        lines.append("")

    if stress_md:
        lines.extend([stress_md.rstrip(), ""])
    if card_md:
        lines.extend(["## Part 4 — Decision Card Preview", "", card_md.rstrip()])
    lines.append("")
    return "\n".join(lines)


def _parse_corr_mode(raw: str) -> CorrelationMode:
    if raw == "independent_daily":
        return "independent_daily"
    if raw == "ar1_daily":
        return "ar1_daily"
    if raw == "shared_rollout":
        return "shared_rollout"
    raise ValueError(f"invalid bopt_correlation_mode {raw!r}")


def run_session2(
    config_path: Path,
    *,
    data_dir: Path,
    download: bool,
    output_dir: Path,
    modes_override: Sequence[str] | None = None,
    packs_override: Sequence[int] | None = None,
    bopt_samples_override: int | None = None,
    bopt_correlation_mode_override: CorrelationMode | None = None,
    skip_dp: bool = False,
    skip_stress: bool = False,
    skip_card: bool = False,
) -> Path:
    """Run Session 2 DP benchmark, head-to-head comparison, stress suite, and Decision Card."""
    t0 = time.perf_counter()

    cfg = load_config(config_path)
    s2_cfg: dict[str, Any] = dict(cfg.get("session2", {}))
    torch_threads = int(s2_cfg.get("torch_threads", 2))
    torch.set_num_threads(torch_threads)

    ds_cfg = _extract_dataset_settings(cfg)
    seed = ds_cfg["seed"]
    suppliers = _parse_suppliers(cfg["suppliers"])
    shelf_grid = tuple(int(x) for x in cfg["shelf_life_hours_grid"])
    base_price = float(cfg.get("price", 1.0))
    weights = _parse_weights(cfg.get("weights"))
    lgb_params = dict(cfg.get("lightgbm", {}))
    warmup_days = _compute_warmup_days(suppliers, shelf_grid)
    max_horizon_hours = max(shelf_grid) + max(s.lead_time_hours for s in suppliers) + 48

    rollout_hours = int(s2_cfg.get("rollout_hours", ROLLOUT_HOURS))
    train_epochs = int(s2_cfg.get("train_epochs", TRAIN_EPOCHS))
    train_eval_every = int(s2_cfg.get("eval_every", TRAIN_EVAL_EVERY))
    train_seeds = tuple(int(s) for s in s2_cfg.get("train_seeds", DEFAULT_TRAIN_SEEDS))
    bopt_samples = (
        int(bopt_samples_override)
        if bopt_samples_override is not None
        else int(s2_cfg.get("bopt_samples", BOPT_SAMPLES))
    )
    bopt_max_candidates = int(s2_cfg.get("bopt_max_candidates", BOPT_MAX_CANDIDATES))
    bopt_corr_mode: CorrelationMode = (
        bopt_correlation_mode_override
        if bopt_correlation_mode_override is not None
        else _parse_corr_mode(str(s2_cfg.get("bopt_correlation_mode", BOPT_CORRELATION_MODE)))
    )
    bopt_use_analytic = bool(s2_cfg.get("bopt_use_analytic", True))
    bopt_ablation_ar1 = bool(s2_cfg.get("bopt_ablation_ar1", False))
    bopt_ablation_shared = bool(s2_cfg.get("bopt_ablation_shared", False))
    do_dp = bool(s2_cfg.get("run_dp", True)) and not skip_dp
    do_stress = bool(s2_cfg.get("run_stress", True)) and not skip_stress
    do_card = bool(s2_cfg.get("run_card", True)) and not skip_card

    cfg_hash = hashlib.sha256(_canonical_json(cfg).encode("utf-8")).hexdigest()[:7]
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"session2_{stamp}_{cfg_hash}"
    run_dir = output_dir / run_id
    ckpt_dir = run_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    logger.info(
        "Starting Session 2 run_id=%s output=%s (bopt=%s M=%d analytic=%s seeds=%s)",
        run_id,
        run_dir,
        bopt_corr_mode,
        bopt_samples,
        bopt_use_analytic,
        list(train_seeds),
    )

    # Part 1: Exact Bellman DP micro-benchmark.
    dp_summary: dict[str, Any] | None = None
    if do_dp:
        t_dp = time.perf_counter()
        dp_results = run_dp_micro_benchmark(weights=weights)
        dp_summary = dp_benchmark_summary(dp_results)
        dp_runtime = time.perf_counter() - t_dp
        dp_payload = {
            "runtime_seconds": round(dp_runtime, 3),
            "summary": dp_summary,
            "results": [dataclasses.asdict(r) for r in dp_results],
        }
        _write_json(run_dir / "dp_benchmark.json", dp_payload)
        logger.info("DP benchmark done in %.2fs (%d specs)", dp_runtime, len(dp_results))

    # Part 2: Head-to-head comparison across configured modes x packs.
    default_modes = tuple(str(m) for m in s2_cfg.get("modes", SESSION2_MODES))
    if cfg.get("source") == "synthetic" and modes_override is None:
        modes: tuple[str, ...] = ("synthetic_planted",)
    elif modes_override is not None:
        modes = tuple(str(m) for m in modes_override)
    else:
        modes = default_modes
    default_packs = tuple(
        int(p)
        for p in s2_cfg.get("case_packs", cfg.get("session2_case_packs", SESSION2_CASE_PACKS))
    )
    packs = tuple(int(p) for p in packs_override) if packs_override is not None else default_packs
    episode_rows: list[dict[str, Any]] = []
    all_metrics: dict[tuple[str, int], dict[str, StoreMetrics]] = {}
    diag_by_arm: dict[tuple[str, int, str], dict[str, Any]] = {}
    verdicts: dict[tuple[str, int], dict[str, Any]] = {}
    checkpoints_meta: dict[str, dict[str, Any]] = {}
    datasets_by_mode: dict[str, dict[str, Any]] = {}
    tape_digests: dict[str, dict[str, str]] = {}
    overdisp_meta: dict[str, dict[str, Any]] = {}
    bopt_eval_stats: dict[str, dict[str, int]] = {}
    null_parity_checks: dict[str, bool] = {}

    stress_ctx: dict[str, Any] = {}
    card_ctx: dict[str, Any] = {}

    for mode in modes:
        logger.info("Session 2 running mode=%s", mode)
        cohort_raw, recovered, train_recovered = _load_mode_data(
            cfg, mode=mode, data_dir=data_dir, download=download
        )
        clear_oos = mode != "no_recovery"
        cohort_fit = _cohort_from_recovered(cohort_raw, train_recovered, clear_oos=clear_oos)
        splits = cohort_raw.splits
        datasets_by_mode[mode] = {
            "source_kind": cohort_raw.source_kind,
            "source_sha256": cohort_raw.source_sha256,
            "training_recovery_mode": train_recovered.mode,
            "training_oos_mask": "cleared_recovered_all_days" if clear_oos else "raw_cohort_oos",
            "train_recovery_bias_vs_planted": train_recovered.bias_vs_planted,
        }

        val_days = splits.eval_start - splits.val_start
        eval_days = splits.total_days - splits.eval_start
        eff_warmup_val = min(warmup_days, max(val_days - 2, 0))
        eff_warmup_eval = min(warmup_days, max(eval_days - 2, 0))
        eval_measured_days = eval_days - eff_warmup_eval

        t_fit = time.perf_counter()
        baseline = SeasonalMeanBaseline.fit(cohort_fit)
        model_g1 = LightGBMForecaster.fit(
            cohort_fit, baseline, "history_only", horizon_days=1, seed=seed, lgb_params=lgb_params
        )
        model_g2 = LightGBMForecaster.fit(
            cohort_fit, baseline, "history_only", horizon_days=2, seed=seed, lgb_params=lgb_params
        )
        bundle_g1: ForecastBundle = model_g1.predict_daily_matrix(cohort_fit)
        bundle_g2: ForecastBundle = model_g2.predict_daily_matrix(cohort_fit)
        logger.info("Mode %s fit+predict done in %.2fs", mode, time.perf_counter() - t_fit)

        # Quantile ratios strictly from val slice (never eval!).
        q_ratios = quantile_ratios_from_bundle(
            _slice_bundle(bundle_g2, splits.val_start, splits.eval_start),
            keys=("q30", "q50", "q90"),
        )

        # Causal hourly windows for train, val, eval.
        train_by_dec = build_causal_hourly_by_decision(
            bundle_gap1=bundle_g1,
            bundle_gap2=bundle_g2,
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.train_start,
            end_day=splits.val_start,
            day_of_week_start=int(cohort_raw.dow[splits.train_start]),
            max_horizon_hours=max_horizon_hours,
        )
        val_by_dec = build_causal_hourly_by_decision(
            bundle_gap1=bundle_g1,
            bundle_gap2=bundle_g2,
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.val_start,
            end_day=splits.eval_start,
            day_of_week_start=int(cohort_raw.dow[splits.val_start]),
            max_horizon_hours=max_horizon_hours,
        )
        eval_by_dec = build_causal_hourly_by_decision(
            bundle_gap1=bundle_g1,
            bundle_gap2=bundle_g2,
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.eval_start,
            end_day=splits.total_days,
            day_of_week_start=int(cohort_raw.dow[splits.eval_start]),
            max_horizon_hours=max_horizon_hours,
        )
        oracle_val_h = _build_oracle_hourly(
            cohort_raw, recovered, baseline, splits.val_start, splits.eval_start
        )
        oracle_eval_h = _build_oracle_hourly(
            cohort_raw, recovered, baseline, splits.eval_start, splits.total_days
        )

        # Validation-only overdispersion phi inputs (raw in-stock days when available).
        val_obs_daily = train_recovered.daily_units[:, splits.val_start : splits.eval_start]
        val_pred_daily = bundle_g1.mean[:, splits.val_start : splits.eval_start]
        val_mask_raw: npt.NDArray[np.bool_] = np.asarray(
            ~cohort_raw.oos[:, splits.val_start : splits.eval_start, :].any(axis=-1),
            dtype=np.bool_,
        )
        val_mask_eff: npt.NDArray[np.bool_] | None = (
            val_mask_raw if int(val_mask_raw.sum()) >= 30 else None
        )

        for pack in packs:
            key_str = f"{mode}_p{pack}"
            assumptions = StoreAssumptions(
                suppliers=suppliers,
                shelf_life_hours_grid=shelf_grid,
                price=base_price,
                margin=weights.margin,
                beyond=weights.beyond,
                carrying=weights.carrying,
                case_pack=pack,
            )
            train_tape = build_store_tape(
                cohort_raw,
                train_recovered,
                assumptions,
                start_day=splits.train_start,
                end_day=splits.val_start,
                covariate_mode="history_only",
                seed=seed,
                name=f"train_{key_str}",
            )
            val_tape = build_store_tape(
                cohort_raw,
                recovered,
                assumptions,
                start_day=splits.val_start,
                end_day=splits.eval_start,
                covariate_mode="history_only",
                seed=seed,
                name=f"val_{key_str}",
            )
            eval_tape = build_store_tape(
                cohort_raw,
                recovered,
                assumptions,
                start_day=splits.eval_start,
                end_day=splits.total_days,
                covariate_mode="history_only",
                seed=seed,
                name=f"eval_{key_str}",
            )
            init_stock = initial_stock_from_means(
                eval_tape.suppliers, eval_tape.item_supplier, baseline.mean_table_168
            )
            tape_digests[key_str] = {
                "val_digest": val_tape.demand_digest(),
                "eval_digest": eval_tape.demand_digest(),
            }
            eval_cfg = V2Config(enforce_case_pack=(pack > 1), record_decisions=True)
            tier_by = val_tape.shelf_life_hours

            def _static_f(
                factors: F64,
                _t: ScenarioTape = val_tape,
                _m: F64 = baseline.mean_table_168,
            ) -> V2Policy:
                return WasteAwareStaticPolicy(
                    _t.suppliers, _t.item_supplier, _m, factors, waste_aware=True
                )

            def _b1_f(
                factors: F64,
                _t: ScenarioTape = val_tape,
                _h: dict[int, F64] = val_by_dec,
            ) -> V2Policy:
                return WasteAwareForecastPolicy(
                    _t.suppliers, _t.item_supplier, hourly_by_decision=_h, factors=factors
                )

            def _ora_f(
                factors: F64,
                _t: ScenarioTape = val_tape,
                _h: F64 = oracle_val_h,
                _m: F64 = baseline.mean_table_168,
            ) -> V2Policy:
                return WasteAwareForecastPolicy(
                    _t.suppliers,
                    _t.item_supplier,
                    hourly_forecast=_h,
                    factors=factors,
                    tail_mean_168=_m,
                    day_of_week_start=_t.day_of_week_start,
                )

            t_cell = time.perf_counter()
            k_a = tune_factors_on_validation(
                val_tape,
                _static_f,
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )
            k_b1 = tune_factors_on_validation(
                val_tape,
                _b1_f,
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )
            k_oracle = tune_factors_on_validation(
                val_tape,
                _ora_f,
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )

            # Fit overdispersion phi strictly on validation days.
            overdisp = fit_overdispersion(
                val_obs_daily,
                val_pred_daily,
                val_mask=val_mask_eff,
                shelf_life_hours=eval_tape.shelf_life_hours,
                train_daily_rate=baseline.daily_rate,
                stratify_by="shelf_life",
            )
            overdisp_meta[key_str] = {
                "global_phi": float(overdisp.global_phi),
                "daily_ar1_rho": float(overdisp.daily_ar1_rho),
                "stratum_phi": {str(k): float(v) for k, v in overdisp.stratum_phi.items()},
                "stratum_counts": {str(k): int(v) for k, v in overdisp.stratum_counts.items()},
            }

            # Train-only counterfactual dataset with ZERO spillover past val_start!
            cf_fit_start_h = max(splits.fit_start, 28) * HOURS_PER_DAY
            train_end_h = int(train_tape.demand.shape[0])
            t_cf = time.perf_counter()
            cf_dataset = compute_counterfactual_action_costs(
                train_tape,
                initial_on_hand=init_stock,
                fit_start_hour=cf_fit_start_h,
                train_end_hour=train_end_h,
                rollout_hours=rollout_hours,
                b1_factors=k_b1,
                hourly_by_decision=train_by_dec,
                quantile_ratios=q_ratios,
                alpha_grid=DEFAULT_ALPHA_GRID,
                weights=weights,
                enforce_case_pack=(pack > 1),
                covariate_mode="history_only",
            )
            logger.info(
                "Cell %s tune+cf_dataset (%d rows) done in %.2fs (cf=%.2fs)",
                key_str,
                int(cf_dataset.features.shape[0]),
                time.perf_counter() - t_cell,
                time.perf_counter() - t_cf,
            )

            # Evaluate base arms on eval_tape.
            m_by_arm: dict[str, StoreMetrics] = {}
            dec_by_arm: dict[str, tuple[DecisionRecord, ...]] = {}

            pol_a = WasteAwareStaticPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                baseline.mean_table_168,
                k_a,
                waste_aware=True,
            )
            pol_b1 = WasteAwareForecastPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                hourly_by_decision=eval_by_dec,
                factors=k_b1,
            )
            pol_cnull = DeepStockResidualPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                eval_tape.shelf_life_hours,
                alpha_grid=DEFAULT_ALPHA_GRID,
                factors=k_b1,
                hourly_by_decision=eval_by_dec,
                quantile_ratios=q_ratios,
                covariate_mode="history_only",
                force_null=True,
            )
            pol_bopt = ForecastStochasticOptPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                eval_tape.shelf_life_hours,
                overdispersion=overdisp,
                hourly_by_decision=eval_by_dec,
                prices=eval_tape.prices,
                weights=weights,
                continuation_factors=k_b1,
                n_samples=bopt_samples,
                max_candidates=bopt_max_candidates,
                seed=seed,
                correlation_mode=bopt_corr_mode,
                use_analytic_when_exact=bopt_use_analytic,
            )
            pol_oracle = WasteAwareForecastPolicy(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                hourly_forecast=oracle_eval_h,
                factors=k_oracle,
                tail_mean_168=baseline.mean_table_168,
                day_of_week_start=eval_tape.day_of_week_start,
            )

            base_arms: list[tuple[str, V2Policy]] = [
                ("A", pol_a),
                ("B1", pol_b1),
                ("C-Null", pol_cnull),
                ("B-Opt", pol_bopt),
            ]
            if bopt_ablation_ar1 and bopt_corr_mode != "ar1_daily":
                base_arms.append(
                    (
                        "B-Opt-AR1",
                        ForecastStochasticOptPolicy(
                            eval_tape.suppliers,
                            eval_tape.item_supplier,
                            eval_tape.shelf_life_hours,
                            overdispersion=overdisp,
                            hourly_by_decision=eval_by_dec,
                            prices=eval_tape.prices,
                            weights=weights,
                            continuation_factors=k_b1,
                            n_samples=bopt_samples,
                            max_candidates=bopt_max_candidates,
                            seed=seed,
                            correlation_mode="ar1_daily",
                            use_analytic_when_exact=bopt_use_analytic,
                        ),
                    )
                )
            if bopt_ablation_shared and bopt_corr_mode != "shared_rollout":
                base_arms.append(
                    (
                        "B-Opt-SharedLegacy",
                        ForecastStochasticOptPolicy(
                            eval_tape.suppliers,
                            eval_tape.item_supplier,
                            eval_tape.shelf_life_hours,
                            overdispersion=overdisp,
                            hourly_by_decision=eval_by_dec,
                            prices=eval_tape.prices,
                            weights=weights,
                            continuation_factors=k_b1,
                            n_samples=min(16, bopt_samples),
                            max_candidates=11,
                            seed=seed,
                            correlation_mode="shared_rollout",
                            use_analytic_when_exact=False,
                        ),
                    )
                )
            base_arms.append(("O-Oracle", pol_oracle))

            for arm_id, pol in base_arms:
                t_arm = time.perf_counter()
                out, met = _run_arm(
                    eval_tape,
                    pol,
                    arm=arm_id,
                    measured_start_hour=eff_warmup_eval * HOURS_PER_DAY,
                    measured_days=eval_measured_days,
                    initial_on_hand=init_stock,
                    config=eval_cfg,
                    weights=weights,
                    expected_daily_rate=baseline.daily_rate,
                )
                if isinstance(pol, ForecastStochasticOptPolicy):
                    bopt_eval_stats[f"{key_str}:{arm_id}"] = {
                        "analytic_evals": pol.analytic_evals,
                        "crn_evals": pol.crn_evals,
                    }
                    logger.info(
                        "Cell %s %s eval done in %.2fs (cost=%.3f, analytic=%d, crn=%d)",
                        key_str,
                        arm_id,
                        time.perf_counter() - t_arm,
                        met.total_cost_per_day,
                        pol.analytic_evals,
                        pol.crn_evals,
                    )
                m_by_arm[arm_id] = met
                dec_by_arm[arm_id] = out.decisions
                if arm_id == "C-Null":
                    diag_by_arm[(mode, pack, arm_id)] = pol_cnull.diagnostics()

            # Assert exact bit-for-bit C-Null == B1 parity!
            _assert_same_orders(dec_by_arm["B1"], dec_by_arm["C-Null"], f"{key_str}:C-Null==B1")
            null_parity_checks[key_str] = True

            # Train & checkpoint 3 C-Residual seeds, verify exact reload parity.
            seed_arms: list[str] = []
            best_seed_ckpt: Path | None = None
            best_seed_val_cost = math.inf
            best_seed_arm = ""
            for tr_seed in train_seeds:
                s_arm = f"C-Residual-s{tr_seed}"
                seed_arms.append(s_arm)
                trained = train_residual_policy(
                    cf_dataset,
                    val_tape=val_tape,
                    val_initial_on_hand=init_stock,
                    val_measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                    b1_factors=k_b1,
                    val_hourly_by_decision=val_by_dec,
                    quantile_ratios=q_ratios,
                    seed=tr_seed,
                    reg_lambdas=DEFAULT_REG_LAMBDAS,
                    epochs=train_epochs,
                    eval_every=train_eval_every,
                    enforce_case_pack=(pack > 1),
                    weights=weights,
                )
                ckpt_path = ckpt_dir / f"{key_str}_seed{tr_seed}.json"
                file_sha = save_checkpoint(
                    ckpt_path,
                    trained.net,
                    feat_mean=trained.feat_mean,
                    feat_std=trained.feat_std,
                    alpha_grid=trained.alpha_grid,
                    feature_names=trained.feature_names,
                    covariate_mode=trained.covariate_mode,
                    metadata={
                        "mode": mode,
                        "case_pack": pack,
                        "seed": tr_seed,
                        "best_reg_lambda": trained.best_reg_lambda,
                        "best_epoch": trained.best_epoch,
                        "best_val_cost": trained.best_val_cost,
                        "train_rows": trained.train_rows,
                        "train_max_hour_accessed": trained.train_max_hour_accessed,
                        "rollout_hours": trained.rollout_hours,
                    },
                )
                checkpoints_meta[f"{key_str}:{s_arm}"] = {
                    "path": str(ckpt_path.relative_to(run_dir)),
                    "sha256": file_sha,
                    "best_reg_lambda": trained.best_reg_lambda,
                    "best_epoch": trained.best_epoch,
                    "best_val_cost": trained.best_val_cost,
                    "train_seconds": round(trained.train_seconds, 3),
                }
                pol_mem = DeepStockResidualPolicy(
                    eval_tape.suppliers,
                    eval_tape.item_supplier,
                    eval_tape.shelf_life_hours,
                    net=trained.net,
                    feat_mean=trained.feat_mean,
                    feat_std=trained.feat_std,
                    alpha_grid=trained.alpha_grid,
                    factors=k_b1,
                    hourly_by_decision=eval_by_dec,
                    quantile_ratios=q_ratios,
                    covariate_mode=trained.covariate_mode,
                )
                pol_reload = make_residual_policy_from_checkpoint(
                    ckpt_path,
                    suppliers=eval_tape.suppliers,
                    item_supplier=eval_tape.item_supplier,
                    shelf_life_hours=eval_tape.shelf_life_hours,
                    factors=k_b1,
                    hourly_by_decision=eval_by_dec,
                    quantile_ratios=q_ratios,
                )
                out_mem, met_mem = _run_arm(
                    eval_tape,
                    pol_mem,
                    arm=s_arm,
                    measured_start_hour=eff_warmup_eval * HOURS_PER_DAY,
                    measured_days=eval_measured_days,
                    initial_on_hand=init_stock,
                    config=eval_cfg,
                    weights=weights,
                    expected_daily_rate=baseline.daily_rate,
                )
                out_rel = run_tape(
                    eval_tape,
                    pol_reload,
                    measured_start_hour=eff_warmup_eval * HOURS_PER_DAY,
                    initial_on_hand=init_stock,
                    config=eval_cfg,
                )
                _assert_same_orders(
                    out_mem.decisions, out_rel.decisions, f"{key_str}:{s_arm}:reload"
                )
                logger.info(
                    "Cell %s %s done in %.2fs (eval=%.3f, val=%.3f, lam=%g, ep=%d)",
                    key_str,
                    s_arm,
                    trained.train_seconds,
                    met_mem.total_cost_per_day,
                    trained.best_val_cost,
                    trained.best_reg_lambda,
                    trained.best_epoch,
                )
                m_by_arm[s_arm] = met_mem
                dec_by_arm[s_arm] = out_mem.decisions
                diag_by_arm[(mode, pack, s_arm)] = pol_mem.diagnostics()
                if trained.best_val_cost < best_seed_val_cost:
                    best_seed_val_cost = trained.best_val_cost
                    best_seed_ckpt = ckpt_path
                    best_seed_arm = s_arm

            all_metrics[(mode, pack)] = m_by_arm
            verdicts[(mode, pack)] = _cell_verdict(m_by_arm, seed_arms, seed=seed)

            for arm_id, m in m_by_arm.items():
                d_info = diag_by_arm.get((mode, pack, arm_id), {})
                episode_rows.append(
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
                        "override_rate": (
                            f"{float(d_info['override_rate']):.6f}"
                            if "override_rate" in d_info
                            else ""
                        ),
                        "clip_rate": (
                            f"{float(d_info['clip_rate']):.6f}" if "clip_rate" in d_info else ""
                        ),
                        "alpha_mean": (
                            f"{float(d_info['alpha_mean']):.6f}" if "alpha_mean" in d_info else ""
                        ),
                    }
                )

            assert best_seed_ckpt is not None
            if mode == modes[0] and pack == 1:
                stress_ctx = {
                    "eval_tape": eval_tape,
                    "init_stock": init_stock,
                    "measured_start_hour": eff_warmup_eval * HOURS_PER_DAY,
                    "baseline": baseline,
                    "k_a": k_a,
                    "k_b1": k_b1,
                    "eval_by_dec": eval_by_dec,
                    "q_ratios": q_ratios,
                    "overdisp": overdisp,
                    "best_ckpt": best_seed_ckpt,
                    "best_arm": best_seed_arm,
                }
            if mode == modes[0] and (pack == 6 or not card_ctx):
                card_ctx = {
                    "assumptions": assumptions,
                    "eval_tape": eval_tape,
                    "daily_rate": baseline.daily_rate,
                    "measured_start_hour": eff_warmup_eval * HOURS_PER_DAY,
                    "decisions_by_arm": {
                        "A": list(dec_by_arm["A"]),
                        "B1": list(dec_by_arm["B1"]),
                        "B-Opt": list(dec_by_arm["B-Opt"]),
                        "C-Residual": list(dec_by_arm[best_seed_arm]),
                    },
                }

    # Part 3: 8-scenario stress suite on primary mode p=1.
    stress_md = ""
    if do_stress and stress_ctx:
        s_tape: ScenarioTape = stress_ctx["eval_tape"]
        s_factories: dict[str, Callable[[], V2Policy]] = {
            "A": lambda: WasteAwareStaticPolicy(
                s_tape.suppliers,
                s_tape.item_supplier,
                stress_ctx["baseline"].mean_table_168,
                stress_ctx["k_a"],
                waste_aware=True,
            ),
            "B1": lambda: WasteAwareForecastPolicy(
                s_tape.suppliers,
                s_tape.item_supplier,
                hourly_by_decision=stress_ctx["eval_by_dec"],
                factors=stress_ctx["k_b1"],
            ),
            "B-Opt": lambda: ForecastStochasticOptPolicy(
                s_tape.suppliers,
                s_tape.item_supplier,
                s_tape.shelf_life_hours,
                overdispersion=stress_ctx["overdisp"],
                hourly_by_decision=stress_ctx["eval_by_dec"],
                prices=s_tape.prices,
                weights=weights,
                continuation_factors=stress_ctx["k_b1"],
                n_samples=bopt_samples,
                max_candidates=bopt_max_candidates,
                seed=seed,
                correlation_mode=bopt_corr_mode,
                use_analytic_when_exact=bopt_use_analytic,
            ),
            "C-Residual": lambda: make_residual_policy_from_checkpoint(
                stress_ctx["best_ckpt"],
                suppliers=s_tape.suppliers,
                item_supplier=s_tape.item_supplier,
                shelf_life_hours=s_tape.shelf_life_hours,
                factors=stress_ctx["k_b1"],
                hourly_by_decision=stress_ctx["eval_by_dec"],
                quantile_ratios=stress_ctx["q_ratios"],
            ),
        }
        t_stress = time.perf_counter()
        stress_results = run_stress_suite(
            s_tape,
            stress_ctx["init_stock"],
            s_factories,
            measured_start_hour=stress_ctx["measured_start_hour"],
            weights=weights,
            expected_daily_rate=stress_ctx["baseline"].daily_rate,
            reference_arm="A",
        )
        logger.info("Stress suite (8 scenarios) done in %.2fs", time.perf_counter() - t_stress)
        stress_dict = stress_results_to_dict(stress_results)
        _write_json(run_dir / "stress_report.json", stress_dict)
        stress_md = render_stress_markdown(stress_results)

    # Part 4: Inspectable single SKU-day Decision Card.
    card_md = ""
    if do_card and card_ctx:
        card = build_decision_card(
            card_ctx["decisions_by_arm"],
            card_ctx["assumptions"],
            tape=card_ctx["eval_tape"],
            expected_daily_rate=card_ctx["daily_rate"],
            measured_start_hour=card_ctx["measured_start_hour"],
        )
        _card_json_path, card_md_path = write_decision_card(card, run_dir)
        card_md = card_md_path.read_text(encoding="utf-8")

    runtime_s = time.perf_counter() - t0
    peak_rss_mb = _get_peak_rss_mb()

    manifest: dict[str, Any] = {
        "exploratory_label": EXPLORATORY_LABEL,
        "run_id": run_id,
        "git_sha": _get_git_sha(),
        "attribution": ATTRIBUTION,
        "pinned_revision": PINNED_REVISION,
        "versions": _package_versions(),
        "seed": seed,
        "train_seeds": list(train_seeds),
        "modes": list(modes),
        "case_packs": list(packs),
        "rollout_hours": rollout_hours,
        "bopt_samples": bopt_samples,
        "bopt_max_candidates": bopt_max_candidates,
        "bopt_correlation_mode": bopt_corr_mode,
        "bopt_use_analytic": bopt_use_analytic,
        "bopt_eval_stats": bopt_eval_stats,
        "datasets_by_mode": datasets_by_mode,
        "tape_digests": tape_digests,
        "overdispersion": overdisp_meta,
        "null_parity_checks": null_parity_checks,
        "checkpoints": checkpoints_meta,
        "verdicts": {f"{m}_p{p}": v for (m, p), v in sorted(verdicts.items())},
        "runtime_seconds": round(runtime_s, 3),
        "peak_rss_mb": round(peak_rss_mb, 2),
    }
    _write_json(run_dir / "manifest.json", manifest)
    _write_csv(run_dir / "session2_episodes.csv", episode_rows)
    summary_text = _render_summary_md(
        run_id=run_id,
        manifest=manifest,
        dp_summary=dp_summary,
        all_metrics=all_metrics,
        diag_by_arm=diag_by_arm,
        verdicts=verdicts,
        stress_md=stress_md,
        card_md=card_md,
    )
    (run_dir / "summary.md").write_text(summary_text, encoding="utf-8", newline="\n")
    logger.info(
        "Completed Session 2 run_id=%s in %.2fs (peak RSS %.1f MiB)",
        run_id,
        runtime_s,
        peak_rss_mb,
    )
    return run_dir


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Synapse Replenishment v2 Session 2 suite.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("synapse_replenishment/configs/session1_dev.yaml"),
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data/freshretailnet"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/replenishment_v2"))
    parser.add_argument("--modes", type=str, default=None, help="Comma-separated modes override.")
    parser.add_argument(
        "--case-packs", type=str, default=None, help="Comma-separated case packs override."
    )
    parser.add_argument("--bopt-samples", type=int, default=None)
    parser.add_argument(
        "--bopt-correlation-mode",
        type=str,
        choices=("independent_daily", "ar1_daily", "shared_rollout"),
        default=None,
    )
    parser.add_argument("--skip-dp", action="store_true")
    parser.add_argument("--skip-stress", action="store_true")
    parser.add_argument("--skip-card", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = _build_parser().parse_args(argv)
    modes_override = [m.strip() for m in args.modes.split(",") if m.strip()] if args.modes else None
    packs_override = (
        [int(p.strip()) for p in args.case_packs.split(",") if p.strip()]
        if args.case_packs
        else None
    )
    corr_override = (
        _parse_corr_mode(args.bopt_correlation_mode) if args.bopt_correlation_mode else None
    )
    run_session2(
        args.config,
        data_dir=args.data_dir,
        download=bool(args.download),
        output_dir=args.output_dir,
        modes_override=modes_override,
        packs_override=packs_override,
        bopt_samples_override=args.bopt_samples,
        bopt_correlation_mode_override=corr_override,
        skip_dp=bool(args.skip_dp),
        skip_stress=bool(args.skip_stress),
        skip_card=bool(args.skip_card),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
