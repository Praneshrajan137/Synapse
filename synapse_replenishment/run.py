"""CLI runner for Synapse Replenishment v2 Session 1 experiments.

Runs causal forecasting and waste-aware replenishment policy benchmarks across configured
censoring modes and case-pack constraints on FreshRetailNet-50K (pinned revision) or a
synthetic planted-demand cohort.

Every FreshRetailNet output is explicitly labeled:
    "EXPLORATORY: real-data-informed simulated replay (not pristine holdout, not realized
    retailer savings)"
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import dataclasses
import gzip
import hashlib
import importlib.metadata
import json
import logging
import math
import subprocess
import sys
import time
import tracemalloc
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_replenishment.censoring import (
    RecoveredDemand,
    build_synthetic_planted_cohort,
    recover_demand,
)
from synapse_replenishment.env import (
    DecisionRecord,
    V2Config,
    V2Outcome,
    V2Policy,
    initial_stock_from_means,
    run_tape,
)
from synapse_replenishment.forecast import (
    QUANTILE_KEYS,
    ForecastBundle,
    LightGBMForecaster,
    SeasonalMeanBaseline,
    evaluate_forecasts,
)
from synapse_replenishment.manifest import (
    ATTRIBUTION,
    PINNED_REVISION,
    PINNED_SHA256,
    CohortData,
    StoreAssumptions,
    SupplierSpec,
    download_freshretailnet,
    load_cohort,
    load_config,
)
from synapse_replenishment.metrics import (
    StoreMetrics,
    evaluate_outcome,
    paired_store_bootstrap,
    session2_gate,
)
from synapse_replenishment.policies import (
    DEFAULT_FACTOR_GRID,
    HOURS_PER_DAY,
    HOURS_PER_WEEK,
    WasteAwareForecastPolicy,
    WasteAwareQuantilePolicy,
    WasteAwareStaticPolicy,
    select_quantile_on_validation,
    tune_factors_on_validation,
)
from synapse_replenishment.tape import CovariateMode, ScenarioTape, build_store_tape

if TYPE_CHECKING:
    from collections.abc import Sequence

logger = logging.getLogger(__name__)

EXPLORATORY_LABEL: Final[str] = (
    "EXPLORATORY: real-data-informed simulated replay "
    "(not pristine holdout, not realized retailer savings)"
)
MAX_ORDERS_LOG_ROWS: Final[int] = 350_000

CUTOFF_ALIGNMENT_NOTE: Final[str] = (
    "Conservative causal cutoff alignment: fresh_morning (cutoff 22:00 -> 06:00 next day, lead "
    "8h), chilled_morning (cutoff 17:00 -> 05:00 next day, lead 12h), hub_twice (cutoffs "
    "02:00->06:00 and 11:00->15:00, lead 4h). For B1/B2 decisions on day d, hours in day d read "
    "LightGBM(horizon_days=1) (sales <= d-1), hours in day d+1 read LightGBM(horizon_days=2) "
    "(sales <= d-1), and hours >= d+2 use train-only baseline.mean_table_168, so no decision ever "
    "reads incomplete day-d sales. B1-Q uses LightGBM(horizon_days=2) across the window so day d+1 "
    "never reads incomplete day-d sales; O-Oracle [inadmissible] reads realized tape daily demand "
    "multiplied by train-only hourly profiles."
)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(_canonical_json(obj) + "\n", encoding="utf-8", newline="\n")


def _get_git_sha() -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except OSError:
        pass
    return "unknown"


def _package_versions() -> dict[str, str]:
    versions: dict[str, str] = {"python": sys.version.split()[0]}
    for pkg in ("numpy", "pandas", "lightgbm", "pyarrow", "scikit-learn", "scipy"):
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = "not-installed"
    return versions


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _get_peak_rss_mb() -> float:
    """Return peak process RSS in MiB using stdlib only (Windows ctypes / POSIX resource)."""
    if sys.platform == "win32":
        try:
            counters = _ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(counters)
            kernel32 = ctypes.windll.kernel32
            get_current = kernel32.GetCurrentProcess
            get_current.argtypes = ()
            get_current.restype = ctypes.c_void_p
            handle = get_current()
            get_mem = getattr(kernel32, "K32GetProcessMemoryInfo", None)
            if get_mem is None:
                get_mem = ctypes.windll.psapi.GetProcessMemoryInfo
            get_mem.argtypes = (
                ctypes.c_void_p,
                ctypes.POINTER(_ProcessMemoryCounters),
                ctypes.c_ulong,
            )
            get_mem.restype = ctypes.c_int
            if get_mem(handle, ctypes.byref(counters), counters.cb):
                return float(counters.PeakWorkingSetSize) / (1024.0 * 1024.0)
        except (AttributeError, OSError):
            pass
    else:
        try:
            import resource

            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if sys.platform == "darwin":
                return float(rss) / (1024.0 * 1024.0)
            return float(rss) / 1024.0
        except (ImportError, OSError):
            pass
    if tracemalloc.is_tracing():
        _, peak = tracemalloc.get_traced_memory()
        return float(peak) / (1024.0 * 1024.0)
    return 0.0


def _digest_array(arr: npt.NDArray[Any]) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def _parse_suppliers(raw_suppliers: Sequence[dict[str, Any]]) -> tuple[SupplierSpec, ...]:
    return tuple(
        SupplierSpec(
            name=str(entry["name"]),
            delivery_hours=tuple(int(h) for h in entry["delivery_hours"]),
            lead_time_hours=int(entry["lead_time_hours"]),
        )
        for entry in raw_suppliers
    )


def _parse_weights(raw_weights: dict[str, Any] | None) -> Weights:
    if not raw_weights:
        return PRIMARY
    return Weights(
        margin=float(raw_weights.get("margin", PRIMARY.margin)),
        beyond=float(raw_weights.get("beyond", PRIMARY.beyond)),
        carrying=float(raw_weights.get("carrying", PRIMARY.carrying)),
    )


def _compute_warmup_days(suppliers: Sequence[SupplierSpec], shelf_life_grid: Sequence[int]) -> int:
    longest_life = max(int(s) for s in shelf_life_grid)
    longest_lead = max(s.lead_time_hours for s in suppliers)
    return math.ceil((longest_life + longest_lead) / HOURS_PER_DAY)


def _slice_bundle(bundle: ForecastBundle, start_day: int, end_day: int) -> ForecastBundle:
    """Slice a ForecastBundle to days ``[start_day, end_day)``."""
    return ForecastBundle(
        mean=np.ascontiguousarray(bundle.mean[:, start_day:end_day]),
        quantiles={
            k: np.ascontiguousarray(v[:, start_day:end_day]) for k, v in bundle.quantiles.items()
        },
        hourly_table=np.ascontiguousarray(bundle.hourly_table[start_day:end_day]),
        horizon_days=bundle.horizon_days,
        covariate_mode=bundle.covariate_mode,
        feature_names=bundle.feature_names,
    )


def _build_causal_hourly_by_decision(
    *,
    bundle_gap1: ForecastBundle,
    bundle_gap2: ForecastBundle,
    tail_mean_168: F64,
    suppliers: Sequence[SupplierSpec],
    start_day: int,
    end_day: int,
    day_of_week_start: int,
    max_horizon_hours: int,
) -> dict[int, F64]:
    """Build per-decision-hour causal hourly forecast windows for ``[start_day, end_day)``.

    At any decision hour ``rel_h`` on cohort day ``d = start_day + rel_h // 24``:
      - Remaining hours of day ``d`` read ``bundle_gap1.hourly_table[d]`` (sales ``<= d - 1``).
      - All 24 hours of day ``d + 1`` read ``bundle_gap2.hourly_table[d + 1]`` (sales ``<= d - 1``).
      - Hours from ``d + 2`` onward read train-only ``tail_mean_168`` indexed by week-hour.
    """
    n_days = end_day - start_day
    n_hours = n_days * HOURS_PER_DAY
    n_items = tail_mean_168.shape[1]
    cutoff_hours = sorted({h for spec in suppliers for h in spec.cutoff_hours})
    window_len = max(HOURS_PER_WEEK, max_horizon_hours)
    by_decision: dict[int, F64] = {}

    for rel_day in range(n_days):
        cohort_day = start_day + rel_day
        for hod in cutoff_hours:
            rel_h = rel_day * HOURS_PER_DAY + hod
            if rel_h >= n_hours:
                continue
            parts: list[F64] = []
            # Day d remainder: hours [hod, 24).
            rem_d = np.asarray(bundle_gap1.hourly_table[cohort_day, hod:, :], dtype=np.float64)
            parts.append(rem_d)
            consumed = rem_d.shape[0]
            # Day d+1: all 24h from horizon_days=2 if inside cohort range, else train-only tail.
            if cohort_day + 1 < bundle_gap2.hourly_table.shape[0]:
                day_p1 = np.asarray(
                    bundle_gap2.hourly_table[cohort_day + 1, :, :], dtype=np.float64
                )
                parts.append(day_p1)
                consumed += HOURS_PER_DAY
            # Tail from train-only baseline mean_table_168.
            tail_needed = max(0, window_len - consumed)
            if tail_needed > 0:
                start_wh = (day_of_week_start * HOURS_PER_DAY + rel_h + consumed) % HOURS_PER_WEEK
                idx = (start_wh + np.arange(tail_needed)) % HOURS_PER_WEEK
                parts.append(np.asarray(tail_mean_168[idx, :], dtype=np.float64))
            local = np.ascontiguousarray(np.concatenate(parts, axis=0), dtype=np.float64)
            if local.shape[1] != n_items:
                raise ValueError(f"unexpected item width {local.shape[1]} != {n_items}")
            by_decision[rel_h] = local
    return by_decision


def _build_oracle_hourly(
    cohort: CohortData,
    recovered: RecoveredDemand,
    baseline: SeasonalMeanBaseline,
    start_day: int,
    end_day: int,
) -> F64:
    """Build INADMISSIBLE oracle hourly table: true tape daily demand * train hourly profile."""
    daily_true = recovered.daily_units[:, start_day:end_day]  # (S, D)
    days = end_day - start_day
    n_series = cohort.hours_sale_units.shape[0]
    pi = np.asarray(baseline.category_dow_hourly_pi, dtype=np.float64)  # (G, 7, 24)
    groups = np.asarray(baseline.series_group_idx, dtype=np.int64)  # (S,)
    dow_slice = np.asarray(cohort.dow[start_day:end_day], dtype=np.int64)  # (D,)
    out = np.zeros((days, HOURS_PER_DAY, n_series), dtype=np.float64)
    for d in range(days):
        w = int(dow_slice[d]) % 7
        prof = pi[groups, w, :]
        prof_sum = prof.sum(axis=1, keepdims=True)
        prof_norm = np.where(
            prof_sum > 1e-12, prof / np.maximum(prof_sum, 1e-12), 1.0 / HOURS_PER_DAY
        )
        out[d] = (daily_true[:, d : d + 1] * prof_norm).T
    return np.ascontiguousarray(out.reshape(-1, n_series), dtype=np.float64)


def _cohort_from_recovered(
    cohort: CohortData,
    recovered: RecoveredDemand,
    *,
    clear_oos: bool,
) -> CohortData:
    """Return a CohortData view whose hourly sales are the recovered demand units.

    When ``clear_oos=True`` (used for recovered training cohorts in ``exposure_profile``,
    ``uniform_fill``, and the realistic ``synthetic_planted`` training view), ``oos`` is cleared so
    recovered high-demand MNAR days remain in baseline and LightGBM training. Evaluation scoring
    still passes ``eval_oos_mask=cohort_raw.oos`` into ``evaluate_forecasts``.
    """
    new_oos = np.zeros_like(cohort.oos) if clear_oos else cohort.oos
    return dataclasses.replace(
        cohort,
        hours_sale_units=recovered.hourly_units.astype(np.float64),
        oos=new_oos,
    )


def _baseline_daily_matrix(baseline: SeasonalMeanBaseline, dow: I64) -> F64:
    """Weekday-adjusted static baseline matching ``mean_table_168``, shape ``(S, D)``."""
    dow_mod = np.asarray(dow, dtype=np.int64) % 7
    daily_by_dow = baseline.mean_table_168.reshape(7, HOURS_PER_DAY, -1).sum(axis=1)  # (7, S)
    return np.ascontiguousarray(daily_by_dow[dow_mod].T, dtype=np.float64)


def _summarize_tuned_factors(
    factors: F64,
    tier_by: I64 | None,
    grid: Sequence[float],
) -> dict[str, Any]:
    lo = float(min(grid))
    hi = float(max(grid))
    if tier_by is None:
        val = float(factors[0])
        return {
            "values": {"global": val},
            "min": val,
            "max": val,
            "hit_lower_bound": math.isclose(val, lo, rel_tol=0.0, abs_tol=1e-12),
            "hit_upper_bound": math.isclose(val, hi, rel_tol=0.0, abs_tol=1e-12),
            "lower_tiers": ["global"] if math.isclose(val, lo, rel_tol=0.0, abs_tol=1e-12) else [],
            "upper_tiers": ["global"] if math.isclose(val, hi, rel_tol=0.0, abs_tol=1e-12) else [],
        }
    tiers = sorted({int(t) for t in tier_by})
    values: dict[str, float] = {}
    lower_tiers: list[str] = []
    upper_tiers: list[str] = []
    for t in tiers:
        idx = int(np.nonzero(tier_by == t)[0][0])
        val = float(factors[idx])
        key = f"{t}h"
        values[key] = val
        if math.isclose(val, lo, rel_tol=0.0, abs_tol=1e-12):
            lower_tiers.append(key)
        if math.isclose(val, hi, rel_tol=0.0, abs_tol=1e-12):
            upper_tiers.append(key)
    all_vals = list(values.values())
    return {
        "values": values,
        "min": min(all_vals),
        "max": max(all_vals),
        "hit_lower_bound": bool(lower_tiers),
        "hit_upper_bound": bool(upper_tiers),
        "lower_tiers": lower_tiers,
        "upper_tiers": upper_tiers,
    }


def _run_and_evaluate(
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


def _make_static_factory(
    tape: ScenarioTape,
    mean_table_168: F64,
    *,
    waste_aware: bool = True,
) -> Any:
    def factory(factors: F64) -> V2Policy:
        return WasteAwareStaticPolicy(
            suppliers=tape.suppliers,
            item_supplier=tape.item_supplier,
            mean_table_168=mean_table_168,
            factors=factors,
            waste_aware=waste_aware,
        )

    return factory


def _make_causal_forecast_factory(
    tape: ScenarioTape,
    hourly_by_decision: dict[int, F64],
) -> Any:
    def factory(factors: F64) -> V2Policy:
        return WasteAwareForecastPolicy(
            suppliers=tape.suppliers,
            item_supplier=tape.item_supplier,
            hourly_by_decision=hourly_by_decision,
            factors=factors,
        )

    return factory


def _make_fixed_forecast_factory(
    tape: ScenarioTape,
    hourly_forecast: F64,
    tail_mean_168: F64,
) -> Any:
    def factory(factors: F64) -> V2Policy:
        return WasteAwareForecastPolicy(
            suppliers=tape.suppliers,
            item_supplier=tape.item_supplier,
            hourly_forecast=hourly_forecast,
            factors=factors,
            tail_mean_168=tail_mean_168,
            day_of_week_start=tape.day_of_week_start,
        )

    return factory


def _episode_row(
    metrics: StoreMetrics,
    *,
    arm_label: str,
    track: str,
    q_key: str,
) -> dict[str, Any]:
    return {
        "censoring_mode": metrics.censoring_mode,
        "case_pack": metrics.case_pack,
        "arm": metrics.arm,
        "arm_label": arm_label,
        "track": track,
        "selected_q": q_key,
        "total_cost_per_day": f"{metrics.total_cost_per_day:.6f}",
        "terminal_adj_cost_salvage_unit": f"{metrics.terminal_adj_cost_salvage_unit:.6f}",
        "terminal_adj_cost_zero_salvage": f"{metrics.terminal_adj_cost_zero_salvage:.6f}",
        "waste_units": metrics.waste_units,
        "waste_share": f"{metrics.waste_share:.6f}",
        "waste_cost_per_day": f"{metrics.waste_cost_per_day:.6f}",
        "lost_units": metrics.lost_units,
        "lost_cost_per_day": f"{metrics.lost_cost_per_day:.6f}",
        "holding_cost_per_day": f"{metrics.holding_cost_per_day:.6f}",
        "fill_rate": f"{metrics.fill_rate:.6f}",
        "osa_rate": f"{metrics.osa_rate:.6f}",
        "turnover": f"{metrics.turnover:.6f}",
        "fresh_case_cover_mean": f"{metrics.fresh_case_cover_mean:.6f}",
        "fcc_gt_1_share": f"{metrics.fcc_gt_1_share:.6f}",
        "fallback_count": metrics.fallback_count,
        "clipped_count": metrics.clipped_count,
        "constraint_violations": metrics.constraint_violations,
    }


def _append_orders(
    rows_out: list[tuple[Any, ...]],
    tape: ScenarioTape,
    arm: str,
    decisions: Sequence[DecisionRecord],
    measured_start_hour: int,
    remaining_budget: int,
) -> int:
    if remaining_budget <= 0:
        return 0
    written = 0
    for rec in decisions:
        if rec.hour < measured_start_hour:
            continue
        if written >= remaining_budget:
            break
        mu_str = "" if rec.forecast_mu is None else f"{rec.forecast_mu:.4f}"
        q_str = "" if rec.forecast_q is None else f"{rec.forecast_q:.4f}"
        out_str = "" if rec.expected_outdating is None else f"{rec.expected_outdating:.4f}"
        rows_out.append(
            (
                tape.censoring_mode,
                int(tape.case_pack[rec.item_index]),
                arm,
                rec.hour,
                rec.item_index,
                tape.item_names[rec.item_index],
                int(tape.store_ids[rec.item_index]),
                rec.on_hand,
                rec.on_order,
                rec.oldest_hours_to_expiry,
                rec.raw_order,
                rec.projected_order,
                int(rec.used_fallback),
                mu_str,
                q_str,
                out_str,
            )
        )
        written += 1
    return written


def _write_episodes_csv(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8", newline="\n")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _write_orders_gz(path: Path, rows: Sequence[tuple[Any, ...]]) -> None:
    header = (
        "censoring_mode",
        "case_pack",
        "arm",
        "hour",
        "item_index",
        "item_name",
        "store_id",
        "on_hand",
        "on_order",
        "oldest_hours_to_expiry",
        "raw_order",
        "projected_order",
        "used_fallback",
        "forecast_mu",
        "forecast_q",
        "expected_outdating",
    )
    with (
        path.open("wb") as file_obj,
        gzip.GzipFile(filename="", mode="wb", fileobj=file_obj, mtime=0) as gz,
    ):
        gz.write((",".join(header) + "\n").encode("utf-8"))
        for row in rows:
            gz.write((",".join(str(v) for v in row) + "\n").encode("utf-8"))


def _render_summary_md(
    *,
    run_id: str,
    manifest: dict[str, Any],
    all_metrics: dict[tuple[str, int], dict[str, StoreMetrics]],
    bootstrap_vs_a: dict[tuple[str, int, str], tuple[float, float, float]],
    selected_quantiles: dict[tuple[str, int], str],
    gates: dict[tuple[str, int], dict[str, Any]],
    forecast_report: dict[str, Any],
) -> str:
    datasets_by_mode: dict[str, Any] = manifest["dataset"].get("datasets_by_mode", {})
    tuned_factors: dict[str, dict[str, Any]] = manifest.get("tuned_factors", {})
    lines: list[str] = [
        f"# Synapse Replenishment v2 — Session 1 Summary (`{run_id}`)",
        "",
        f"> **Label**: {EXPLORATORY_LABEL}",
        "",
        "## Run Metadata",
        f"- **Git SHA**: `{manifest['git_sha']}`",
        f"- **Dataset Sources**: `{manifest['dataset']['source_kind']}` "
        f"(revision `{manifest['dataset']['pinned_revision']}`)",
        f"- **Splits**: train=[{manifest['splits']['train_start']}, "
        f"{manifest['splits']['val_start']}), "
        f"fit_start={manifest['splits']['fit_start']}, "
        f"val=[{manifest['splits']['val_start']}, {manifest['splits']['eval_start']}), "
        f"eval=[{manifest['splits']['eval_start']}, {manifest['splits']['total_days']}), "
        f"warmup_days={manifest['splits']['warmup_days']}",
        f"- **Factor Grid**: `{manifest['factor_grid']}` | **Quantile Keys**: "
        f"`{list(QUANTILE_KEYS)}`",
        f"- **Seed**: `{manifest['seed']}` | "
        f"**Runtime**: `{manifest['runtime_seconds']:.2f}s` | "
        f"**Peak RSS**: `{manifest['peak_rss_mb']:.1f} MiB` | "
        f"**Orders Logged**: `{manifest['orders_rows_written']}`",
        f"- **Cutoff Alignment**: {CUTOFF_ALIGNMENT_NOTE}",
        "- **Training & Censoring Methodology**: For `no_recovery`, training keeps raw "
        "`cohort.oos` mask. For `exposure_profile` and `uniform_fill`, recovered training cohorts "
        "clear `oos` so high-demand MNAR recovered days enter baseline and LightGBM training, "
        "while "
        "`evaluate_forecasts` still scores `in_stock` (24h) and `stock_hour6_22_in_stock` (6..21) "
        "strictly on raw `cohort_raw.oos`. For `synthetic_planted`, models train on the censored "
        "cohort recovered via `exposure_profile` (no peeking at `planted_true_hourly`), while "
        "evaluation tapes execute hidden ground-truth `planted_true_hourly`.",
        "",
        "### Per-Mode Dataset Provenance & Recovery Notes",
        "",
    ]
    for mode_name in sorted(datasets_by_mode):
        dinfo = datasets_by_mode[mode_name]
        bias_txt = ""
        if dinfo.get("train_recovery_bias_vs_planted") is not None:
            bias_val = dinfo["train_recovery_bias_vs_planted"].get("day_total_bias")
            if bias_val is not None:
                bias_txt = f" | train recovery day_total_bias={bias_val:+.2%}"
        lines.append(
            f"- **`{mode_name}`** (`{dinfo['source_kind']}`, "
            f"sha256=`{dinfo['source_sha256']}`, "
            f"train_oos_mask=`{dinfo['training_oos_mask']}`{bias_txt}): "
            f"{dinfo.get('recovery_notes', '')}"
        )
    lines.append("")

    arm_display = {
        "A0": "A0 (flat static)",
        "A": "A (I2-static tiered)",
        "B1": "B1 (history_only)",
        "B1-Q": "B1-Q (quantile, k=1)",
        "B2": "B2 [hypothetical promo]",
        "O-Oracle": "O-Oracle [inadmissible]",
    }

    for (mode, pack), m_by_arm in sorted(all_metrics.items()):
        q_sel = selected_quantiles.get((mode, pack), "")
        lines.extend(
            [
                f"## Mode: `{mode}` | Case Pack: `{pack}`",
                "",
                "| Arm | Cost/day (raw) | Cost/day (zero-salv) | Fill | OSA | Waste% | "
                "FCC mean | FCC>1 | Δ vs A (95% CI) | Fallbacks | Violations |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for arm in ("A0", "A", "B1", "B1-Q", "B2", "O-Oracle"):
            if arm not in m_by_arm:
                continue
            m = m_by_arm[arm]
            label = arm_display.get(arm, arm)
            if arm == "B1-Q" and q_sel:
                label = f"B1-Q ({q_sel}, k=1)"
            if arm == "A":
                delta_str = "ref"
            elif (mode, pack, arm) in bootstrap_vs_a:
                mu, lo, hi = bootstrap_vs_a[(mode, pack, arm)]
                delta_str = f"{mu:+.3f} [{lo:+.3f}, {hi:+.3f}]"
            else:
                delta_str = "n/a"
            lines.append(
                f"| {label} | {m.total_cost_per_day:.3f} | "
                f"{m.terminal_adj_cost_zero_salvage:.3f} | {m.fill_rate:.3f} | {m.osa_rate:.3f} | "
                f"{100.0 * m.waste_share:.2f}% | {m.fresh_case_cover_mean:.3f} | "
                f"{100.0 * m.fcc_gt_1_share:.1f}% | {delta_str} | {m.fallback_count} | "
                f"{m.constraint_violations} |"
            )
        gate = gates.get((mode, pack), {})
        lines.extend(
            [
                "",
                f"**Session 2 Gate (`{mode}`, pack={pack})**: `{gate.get('branch', 'n/a')}` — "
                f"{gate.get('rationale', '')}",
                "",
            ]
        )

    lines.extend(
        [
            "## Censoring Sensitivity Matrix",
            "",
            "| Mode | Pack | A Cost/day | B1 Cost/day | B1 vs A (%) | B2 Cost/day | "
            "Oracle Cost/day |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for (mode, pack), m_by_arm in sorted(all_metrics.items()):
        ca = m_by_arm["A"].total_cost_per_day if "A" in m_by_arm else float("nan")
        cb1 = m_by_arm["B1"].total_cost_per_day if "B1" in m_by_arm else float("nan")
        cb2 = m_by_arm["B2"].total_cost_per_day if "B2" in m_by_arm else float("nan")
        co = m_by_arm["O-Oracle"].total_cost_per_day if "O-Oracle" in m_by_arm else float("nan")
        pct = ((cb1 - ca) / ca * 100.0) if (math.isfinite(ca) and ca > 0.0) else float("nan")
        lines.append(
            f"| {mode} | {pack} | {ca:.3f} | {cb1:.3f} | {pct:+.2f}% | {cb2:.3f} | {co:.3f} |"
        )

    lines.extend(
        [
            "## Tuned Factors & Grid Boundary Hits",
            "",
            "| Mode | Pack | Arm | Factors | Hit Low | Hit High |",
            "| --- | ---: | --- | --- | :---: | :---: |",
        ]
    )
    for mode, pack in sorted(all_metrics):
        key_str = f"{mode}_p{pack}"
        tf_arms = tuned_factors.get(key_str, {})
        for arm in ("A0", "A", "B1", "B2", "O-Oracle"):
            if arm not in tf_arms:
                continue
            info = tf_arms[arm]
            vals_str = ", ".join(f"{k}={v:.3f}" for k, v in info["values"].items())
            low_str = ",".join(info["lower_tiers"]) if info["lower_tiers"] else "no"
            high_str = ",".join(info["upper_tiers"]) if info["upper_tiers"] else "no"
            lines.append(f"| {mode} | {pack} | {arm} | {vals_str} | {low_str} | {high_str} |")

    lines.extend(
        [
            "",
            "## Forecast Report (Eval In-Stock 24h vs 06-22 vs All-Days)",
            "",
            "| Mode | Covariate Mode | Gap | 24h WAPE | 6-22 WAPE | Base WAPE | Bias | "
            "EV Δ | EV Red. | All-Days WAPE | Pinball q80 | Cov90 |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for key in sorted(forecast_report):
        entry = forecast_report[key]
        ins = entry.get("in_stock", {})
        s622 = entry.get("stock_hour6_22_in_stock", {})
        alld = entry.get("all_days", {})
        ev_red = ins.get("excess_variance_reduction")
        ev_red_str = "n/a" if ev_red is None else f"{float(ev_red):+.3f}"
        lines.append(
            f"| {entry.get('censoring_mode', '')} | {entry.get('covariate_mode', '')} | "
            f"{entry.get('horizon_days', '')} | "
            f"{ins.get('wape', float('nan')):.4f} | "
            f"{s622.get('wape', float('nan')):.4f} | "
            f"{ins.get('baseline_wape', float('nan')):.4f} | "
            f"{ins.get('signed_bias', float('nan')):+.4f} | "
            f"{ins.get('excess_variance_delta', float('nan')):+.4f} | "
            f"{ev_red_str} | "
            f"{alld.get('wape', float('nan')):.4f} | "
            f"{ins.get('pinball_q80', float('nan')):.4f} | "
            f"{ins.get('coverage_q90_upper', float('nan')):.3f} |"
        )

    lines.append("")
    return "\n".join(lines)


def _extract_dataset_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    ds = cfg.get("dataset", {})
    cohort = cfg.get("cohort", {})
    splits = cfg.get("splits", {})
    return {
        "max_stores": int(ds.get("max_stores", cohort.get("max_stores", 16))),
        "max_series": int(ds.get("max_series", cohort.get("max_series", 240))),
        "seed": int(ds.get("seed", cfg.get("seed", 20261223))),
        "train_days": int(ds.get("train_days", splits.get("train_days", 54))),
        "fit_start_day": int(ds.get("fit_start_day", splits.get("fit_start_day", 14))),
        "val_days": int(ds.get("val_days", splits.get("val_days", 14))),
        "min_train_mean_units": float(
            ds.get("min_train_mean_units", cohort.get("min_train_mean_units", 1.0))
        ),
        "min_train_instock_days": int(
            ds.get("min_train_instock_days", cohort.get("min_train_instock_days", 10))
        ),
    }


def _load_or_build_cohort(
    cfg: dict[str, Any],
    *,
    mode: str,
    data_dir: Path,
    download: bool,
    ds_cfg: dict[str, Any],
) -> tuple[CohortData, RecoveredDemand, RecoveredDemand]:
    """Return ``(cohort_raw, eval_recovered, train_recovered)`` for ``mode``."""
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
        planted = true_hourly if mode == "synthetic_planted" else None
        eval_rec = recover_demand(cohort, mode, seed=syn_seed, planted_true_hourly=planted)
        # Realistic training pipeline: recover censored synthetic sales with exposure_profile
        # strictly fit on train < val_start (never peek at hidden planted_true_hourly!).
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
            logger.info("Downloading pinned FreshRetailNet-50K to %s", data_dir)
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


def run_experiment(
    config_path: Path,
    *,
    data_dir: Path,
    download: bool,
    output_dir: Path,
) -> Path:
    """Execute the configured Session 1 benchmark and write all evidence artifacts."""
    tracemalloc.start()
    t0 = time.perf_counter()

    cfg = load_config(config_path)
    ds_cfg = _extract_dataset_settings(cfg)
    seed = ds_cfg["seed"]
    suppliers = _parse_suppliers(cfg["suppliers"])
    shelf_grid = tuple(int(x) for x in cfg["shelf_life_hours_grid"])
    base_price = float(cfg.get("price", 1.0))
    weights = _parse_weights(cfg.get("weights"))
    censoring_modes = tuple(str(m) for m in cfg["censoring_modes"])
    case_packs = tuple(int(p) for p in cfg["case_packs"])
    lgb_params = dict(cfg.get("lightgbm", {}))
    warmup_days = _compute_warmup_days(suppliers, shelf_grid)
    max_horizon_hours = max(shelf_grid) + max(s.lead_time_hours for s in suppliers) + 48

    cfg_hash = hashlib.sha256(_canonical_json(cfg).encode("utf-8")).hexdigest()[:7]
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"session1_{stamp}_{cfg_hash}"
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Starting Session 1 run_id=%s output=%s", run_id, run_dir)

    episode_rows: list[dict[str, Any]] = []
    order_rows: list[tuple[Any, ...]] = []
    remaining_order_budget = MAX_ORDERS_LOG_ROWS
    forecast_report: dict[str, Any] = {}
    all_metrics: dict[tuple[str, int], dict[str, StoreMetrics]] = {}
    bootstrap_vs_a: dict[tuple[str, int, str], tuple[float, float, float]] = {}
    selected_quantiles: dict[tuple[str, int], str] = {}
    gates: dict[tuple[str, int], dict[str, Any]] = {}
    tape_digests: dict[str, dict[str, str]] = {}
    init_digests: dict[str, str] = {}
    tuned_factors_meta: dict[str, dict[str, Any]] = {}
    datasets_by_mode: dict[str, dict[str, Any]] = {}
    source_kinds_seen: list[str] = []
    source_meta: dict[str, Any] = {
        "source_kind": "unknown",
        "datasets_by_mode": datasets_by_mode,
        "attribution": ATTRIBUTION,
        "pinned_revision": PINNED_REVISION,
        "pinned_sha256": dict(PINNED_SHA256),
    }
    splits_meta: dict[str, int] = {}

    for mode in censoring_modes:
        logger.info("Running censoring_mode=%s", mode)
        cohort_raw, recovered, train_recovered = _load_or_build_cohort(
            cfg,
            mode=mode,
            data_dir=data_dir,
            download=download,
            ds_cfg=ds_cfg,
        )
        clear_oos = mode != "no_recovery"
        cohort_fit = _cohort_from_recovered(cohort_raw, train_recovered, clear_oos=clear_oos)
        splits = cohort_raw.splits
        if cohort_raw.source_kind not in source_kinds_seen:
            source_kinds_seen.append(cohort_raw.source_kind)
        datasets_by_mode[mode] = {
            "source_kind": cohort_raw.source_kind,
            "source_sha256": cohort_raw.source_sha256,
            "training_recovery_mode": train_recovered.mode,
            "training_oos_mask": "cleared_recovered_all_days" if clear_oos else "raw_cohort_oos",
            "recovery_notes": train_recovered.notes,
            "train_recovery_bias_vs_planted": train_recovered.bias_vs_planted,
        }
        source_meta["source_kind"] = "+".join(sorted(source_kinds_seen))
        splits_meta = {
            "train_start": splits.train_start,
            "fit_start": splits.fit_start,
            "val_start": splits.val_start,
            "eval_start": splits.eval_start,
            "total_days": splits.total_days,
            "warmup_days": warmup_days,
        }

        val_days = splits.eval_start - splits.val_start
        eval_days = splits.total_days - splits.eval_start
        eff_warmup_val = min(warmup_days, max(val_days - 2, 0))
        eff_warmup_eval = min(warmup_days, max(eval_days - 2, 0))
        eval_measured_days = eval_days - eff_warmup_eval

        # Fit train-only seasonal baseline strictly on days < val_start.
        baseline = SeasonalMeanBaseline.fit(cohort_fit)
        baseline_daily_mat = _baseline_daily_matrix(baseline, cohort_raw.dow)

        # Fit causal LightGBM forecasters for gap=1 (day d) and gap=2 (day d+1).
        bundles_g1: dict[CovariateMode, ForecastBundle] = {}
        bundles_g2: dict[CovariateMode, ForecastBundle] = {}
        for cov_mode in ("history_only", "promo_known_hypothetical"):
            cov_typed: CovariateMode = cov_mode
            model_g1 = LightGBMForecaster.fit(
                cohort_fit,
                baseline,
                cov_typed,
                horizon_days=1,
                seed=seed,
                lgb_params=lgb_params,
            )
            bundle_g1 = model_g1.predict_daily_matrix(cohort_fit)
            bundles_g1[cov_typed] = bundle_g1

            model_g2 = LightGBMForecaster.fit(
                cohort_fit,
                baseline,
                cov_typed,
                horizon_days=2,
                seed=seed,
                lgb_params=lgb_params,
            )
            bundle_g2 = model_g2.predict_daily_matrix(cohort_fit)
            bundles_g2[cov_typed] = bundle_g2

            for gap_label, bnd in (("g1", bundle_g1), ("g2", bundle_g2)):
                f_eval = evaluate_forecasts(
                    bnd,
                    cohort_raw,
                    recovered,
                    eval_start=splits.eval_start,
                    eval_end=splits.total_days,
                    baseline_daily_mean=baseline_daily_mat,
                    eval_oos_mask=cohort_raw.oos,
                )
                f_eval["censoring_mode"] = mode
                f_eval["covariate_mode"] = cov_mode
                forecast_report[f"{mode}__{cov_mode}__{gap_label}"] = f_eval

        oracle_val_h = _build_oracle_hourly(
            cohort_raw, recovered, baseline, splits.val_start, splits.eval_start
        )
        oracle_eval_h = _build_oracle_hourly(
            cohort_raw, recovered, baseline, splits.eval_start, splits.total_days
        )

        val_dow_start = int(cohort_raw.dow[splits.val_start])
        eval_dow_start = int(cohort_raw.dow[splits.eval_start])
        b1_val_by_dec = _build_causal_hourly_by_decision(
            bundle_gap1=bundles_g1["history_only"],
            bundle_gap2=bundles_g2["history_only"],
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.val_start,
            end_day=splits.eval_start,
            day_of_week_start=val_dow_start,
            max_horizon_hours=max_horizon_hours,
        )
        b1_eval_by_dec = _build_causal_hourly_by_decision(
            bundle_gap1=bundles_g1["history_only"],
            bundle_gap2=bundles_g2["history_only"],
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.eval_start,
            end_day=splits.total_days,
            day_of_week_start=eval_dow_start,
            max_horizon_hours=max_horizon_hours,
        )
        b2_val_by_dec = _build_causal_hourly_by_decision(
            bundle_gap1=bundles_g1["promo_known_hypothetical"],
            bundle_gap2=bundles_g2["promo_known_hypothetical"],
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.val_start,
            end_day=splits.eval_start,
            day_of_week_start=val_dow_start,
            max_horizon_hours=max_horizon_hours,
        )
        b2_eval_by_dec = _build_causal_hourly_by_decision(
            bundle_gap1=bundles_g1["promo_known_hypothetical"],
            bundle_gap2=bundles_g2["promo_known_hypothetical"],
            tail_mean_168=baseline.mean_table_168,
            suppliers=suppliers,
            start_day=splits.eval_start,
            end_day=splits.total_days,
            day_of_week_start=eval_dow_start,
            max_horizon_hours=max_horizon_hours,
        )
        # B1-Q uses horizon_days=2 so protection intervals spanning d -> d+1 stay strictly causal.
        b1q_val_bundle = _slice_bundle(
            bundles_g2["history_only"], splits.val_start, splits.eval_start
        )
        b1q_eval_bundle = _slice_bundle(
            bundles_g2["history_only"], splits.eval_start, splits.total_days
        )

        for pack in case_packs:
            assumptions = StoreAssumptions(
                suppliers=suppliers,
                shelf_life_hours_grid=shelf_grid,
                price=base_price,
                margin=weights.margin,
                beyond=weights.beyond,
                carrying=weights.carrying,
                case_pack=pack,
            )
            val_tape = build_store_tape(
                cohort_raw,
                recovered,
                assumptions,
                start_day=splits.val_start,
                end_day=splits.eval_start,
                covariate_mode="history_only",
                seed=seed,
                name=f"val_{mode}_p{pack}",
            )
            eval_tape = build_store_tape(
                cohort_raw,
                recovered,
                assumptions,
                start_day=splits.eval_start,
                end_day=splits.total_days,
                covariate_mode="history_only",
                seed=seed,
                name=f"eval_{mode}_p{pack}",
            )
            init_stock = initial_stock_from_means(
                eval_tape.suppliers,
                eval_tape.item_supplier,
                baseline.mean_table_168,
            )
            key_str = f"{mode}_p{pack}"
            tape_digests[key_str] = {
                "val_digest": val_tape.demand_digest(),
                "eval_digest": eval_tape.demand_digest(),
            }
            init_digests[key_str] = _digest_array(init_stock)

            eval_cfg = V2Config(enforce_case_pack=(pack > 1), record_decisions=True)
            tier_by = val_tape.shelf_life_hours

            k_a0 = tune_factors_on_validation(
                val_tape,
                _make_static_factory(val_tape, baseline.mean_table_168, waste_aware=True),
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=None,
                weights=weights,
            )
            k_a = tune_factors_on_validation(
                val_tape,
                _make_static_factory(val_tape, baseline.mean_table_168, waste_aware=True),
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )
            k_b1 = tune_factors_on_validation(
                val_tape,
                _make_causal_forecast_factory(val_tape, b1_val_by_dec),
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )
            k_b2 = tune_factors_on_validation(
                val_tape,
                _make_causal_forecast_factory(val_tape, b2_val_by_dec),
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )
            k_oracle = tune_factors_on_validation(
                val_tape,
                _make_fixed_forecast_factory(val_tape, oracle_val_h, baseline.mean_table_168),
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                grid=DEFAULT_FACTOR_GRID,
                tier_by=tier_by,
                weights=weights,
            )
            tuned_factors_meta[key_str] = {
                "A0": _summarize_tuned_factors(k_a0, None, DEFAULT_FACTOR_GRID),
                "A": _summarize_tuned_factors(k_a, tier_by, DEFAULT_FACTOR_GRID),
                "B1": _summarize_tuned_factors(k_b1, tier_by, DEFAULT_FACTOR_GRID),
                "B2": _summarize_tuned_factors(k_b2, tier_by, DEFAULT_FACTOR_GRID),
                "O-Oracle": _summarize_tuned_factors(k_oracle, tier_by, DEFAULT_FACTOR_GRID),
            }

            def _make_q_policy(
                qk: str,
                *,
                _tape: ScenarioTape = val_tape,
                _bnd: ForecastBundle = b1q_val_bundle,
                _tail: F64 = baseline.mean_table_168,
            ) -> V2Policy:
                return WasteAwareQuantilePolicy.from_bundle(
                    _tape.suppliers,
                    _tape.item_supplier,
                    _bnd,
                    qk,
                    factors=1.0,
                    tail_mean_168=_tail,
                    day_of_week_start=_tape.day_of_week_start,
                )

            best_q, _q_costs = select_quantile_on_validation(
                val_tape,
                _make_q_policy,
                measured_start_hour=eff_warmup_val * HOURS_PER_DAY,
                initial_on_hand=init_stock,
                q_keys=QUANTILE_KEYS,
                weights=weights,
            )
            selected_quantiles[(mode, pack)] = best_q

            arm_specs: list[tuple[str, str, str, str, V2Policy]] = [
                (
                    "A0",
                    "A0 (flat static)",
                    "baseline",
                    "",
                    WasteAwareStaticPolicy(
                        suppliers=eval_tape.suppliers,
                        item_supplier=eval_tape.item_supplier,
                        mean_table_168=baseline.mean_table_168,
                        factors=k_a0,
                        waste_aware=True,
                    ),
                ),
                (
                    "A",
                    "A (I2-static tiered)",
                    "baseline",
                    "",
                    WasteAwareStaticPolicy(
                        suppliers=eval_tape.suppliers,
                        item_supplier=eval_tape.item_supplier,
                        mean_table_168=baseline.mean_table_168,
                        factors=k_a,
                        waste_aware=True,
                    ),
                ),
                (
                    "B1",
                    "B1 (history_only)",
                    "primary",
                    "",
                    WasteAwareForecastPolicy(
                        suppliers=eval_tape.suppliers,
                        item_supplier=eval_tape.item_supplier,
                        hourly_by_decision=b1_eval_by_dec,
                        factors=k_b1,
                    ),
                ),
                (
                    "B1-Q",
                    f"B1-Q ({best_q}, k=1)",
                    "primary",
                    best_q,
                    WasteAwareQuantilePolicy.from_bundle(
                        eval_tape.suppliers,
                        eval_tape.item_supplier,
                        b1q_eval_bundle,
                        best_q,
                        factors=1.0,
                        tail_mean_168=baseline.mean_table_168,
                        day_of_week_start=eval_tape.day_of_week_start,
                    ),
                ),
                (
                    "B2",
                    "B2 [hypothetical promo]",
                    "hypothetical_isolated",
                    "",
                    WasteAwareForecastPolicy(
                        suppliers=eval_tape.suppliers,
                        item_supplier=eval_tape.item_supplier,
                        hourly_by_decision=b2_eval_by_dec,
                        factors=k_b2,
                    ),
                ),
                (
                    "O-Oracle",
                    "O-Oracle [inadmissible]",
                    "oracle_inadmissible",
                    "",
                    WasteAwareForecastPolicy(
                        suppliers=eval_tape.suppliers,
                        item_supplier=eval_tape.item_supplier,
                        hourly_forecast=oracle_eval_h,
                        factors=k_oracle,
                        tail_mean_168=baseline.mean_table_168,
                        day_of_week_start=eval_tape.day_of_week_start,
                    ),
                ),
            ]

            metrics_by_arm: dict[str, StoreMetrics] = {}
            for arm_id, arm_label, track, q_tag, policy in arm_specs:
                outcome, metrics = _run_and_evaluate(
                    eval_tape,
                    policy,
                    arm=arm_id,
                    measured_start_hour=eff_warmup_eval * HOURS_PER_DAY,
                    measured_days=eval_measured_days,
                    initial_on_hand=init_stock,
                    config=eval_cfg,
                    weights=weights,
                    expected_daily_rate=baseline.daily_rate,
                )
                metrics_by_arm[arm_id] = metrics
                episode_rows.append(
                    _episode_row(metrics, arm_label=arm_label, track=track, q_key=q_tag)
                )
                used = _append_orders(
                    order_rows,
                    eval_tape,
                    arm_id,
                    outcome.decisions,
                    eff_warmup_eval * HOURS_PER_DAY,
                    remaining_order_budget,
                )
                remaining_order_budget -= used

            all_metrics[(mode, pack)] = metrics_by_arm
            cost_a = metrics_by_arm["A"].per_store_cost
            for arm_id in ("A0", "B1", "B1-Q", "B2", "O-Oracle"):
                bootstrap_vs_a[(mode, pack, arm_id)] = paired_store_bootstrap(
                    cost_a,
                    metrics_by_arm[arm_id].per_store_cost,
                    seed=seed,
                )
            gates[(mode, pack)] = session2_gate(metrics_by_arm, seed=seed)

    runtime_s = time.perf_counter() - t0
    peak_rss_mb = _get_peak_rss_mb()
    tracemalloc.stop()

    manifest: dict[str, Any] = {
        "exploratory_label": EXPLORATORY_LABEL,
        "run_id": run_id,
        "git_sha": _get_git_sha(),
        "dataset": source_meta,
        "versions": _package_versions(),
        "config": cfg,
        "splits": splits_meta,
        "censoring_modes": list(censoring_modes),
        "case_packs": list(case_packs),
        "covariate_modes": ["history_only", "promo_known_hypothetical"],
        "seed": seed,
        "factor_grid": list(DEFAULT_FACTOR_GRID),
        "quantile_keys": list(QUANTILE_KEYS),
        "cutoff_alignment": CUTOFF_ALIGNMENT_NOTE,
        "tape_digests": tape_digests,
        "initial_on_hand_digests": init_digests,
        "tuned_factors": tuned_factors_meta,
        "orders_rows_written": len(order_rows),
        "runtime_seconds": round(runtime_s, 4),
        "peak_rss_mb": round(peak_rss_mb, 2),
        "session2_gates": {f"{mode}_p{pack}": gate for (mode, pack), gate in sorted(gates.items())},
    }

    _write_json(run_dir / "manifest.json", manifest)
    _write_episodes_csv(run_dir / "episodes.csv", episode_rows)
    _write_orders_gz(run_dir / "orders.csv.gz", order_rows)
    _write_json(run_dir / "forecast_report.json", forecast_report)
    summary_text = _render_summary_md(
        run_id=run_id,
        manifest=manifest,
        all_metrics=all_metrics,
        bootstrap_vs_a=bootstrap_vs_a,
        selected_quantiles=selected_quantiles,
        gates=gates,
        forecast_report=forecast_report,
    )
    (run_dir / "summary.md").write_text(summary_text, encoding="utf-8", newline="\n")

    logger.info(
        "Completed run_id=%s in %.2fs (peak RSS %.1f MiB, %d episodes, %d order rows)",
        run_id,
        runtime_s,
        peak_rss_mb,
        len(episode_rows),
        len(order_rows),
    )
    return run_dir


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Synapse Replenishment v2 Session 1 benchmark."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("synapse_replenishment/configs/session1_dev.yaml"),
        help="Path to YAML experiment config.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data/freshretailnet"),
        help="Directory holding FreshRetailNet-50K parquet files.",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download pinned FreshRetailNet-50K if parquet file is missing.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/replenishment_v2"),
        help="Root output directory for run artifacts.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = _build_parser().parse_args(argv)
    run_experiment(
        args.config,
        data_dir=args.data_dir,
        download=bool(args.download),
        output_dir=args.output_dir,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
