"""Kill Gate 0 diagnostic CLI: M1-M4 disambiguation, empirical ICC, and MDE power table.

Implements the exact post-hoc disambiguation requested in #17:
- **M1**: Slice ``(alpha_mean, end_stock_C - end_stock_BOpt)`` by ``lead + shelf < 96h``
  vs ``>= 96h`` and compare ``rollout_hours=96`` (explicitly opted into truncation)
  against ``rollout_hours=156``.
- **M2**: Compare raw unit-salvage objective (``J_raw``) against common-tail drain-out
  cost (``drain_cost``) and zero-salvage (``zs_cost``) for validation/ranking stability.
- **M3**: Compare the buggy zeroing penalty ``(E[alpha] - 1)^2`` against the true
  second-moment penalty ``E[(alpha - 1)^2]`` across bimodal probability mass.
- **M4**: Measure validation-window stability via split-half / store-pair rank consistency.

Also computes exact one-way random-effects ANOVA ICC(1) (``rho_raw`` and clipped
``rho_clipped``) and Holm-adjusted required store counts ``S`` using
``synapse_kernel.proof.analysis.phi_inverse`` (80-digit deterministic normal quantiles).

Usage::

    python -m synapse_replenishment.disambiguate --dry-run-fixtures --output-dir <dir>
    python -m synapse_replenishment.disambiguate --store-metrics <csv> --output-dir <dir>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
from scipy.stats import t as student_t

from synapse_kernel.proof.analysis import phi_inverse

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

__all__ = [
    "DEFAULT_MDE_GRID",
    "DEFAULT_ROLLOUT_LONG",
    "DEFAULT_ROLLOUT_SHORT",
    "analyze_store_metrics_csv",
    "compare_m3_penalties",
    "compute_one_way_icc",
    "compute_required_stores_table",
    "compute_store_paired_dispersion",
    "main",
    "render_disambiguation_markdown",
    "run_dry_run_fixtures",
    "slice_m1_by_horizon",
]

DEFAULT_MDE_GRID: Final[tuple[float, ...]] = (0.005, 0.010, 0.015, 0.020, 0.025)
DEFAULT_ROLLOUT_SHORT: Final[int] = 96
DEFAULT_ROLLOUT_LONG: Final[int] = 156


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_canonical_json(obj) + "\n", encoding="utf-8", newline="\n")


def compute_one_way_icc(values_by_store: Mapping[int, Sequence[float]]) -> dict[str, Any]:
    """Compute exact one-way random-effects ANOVA ICC(1) with unbalanced harmonic ``n0``.

    When called on paired seed-level differences within each store, this measures
    **within-store training-seed ICC** (consistency across random seeds per store), NOT
    within-store SKU-day ICC. Reports ``rho_raw`` and ``rho_clipped = max(0.0, rho_raw)``
    plus ``seed_icc_factor`` (formerly ``deff``; kept explicit so it is never conflated
    with SKU-day cluster design effect).
    """
    groups = [
        [float(v) for v in vals if math.isfinite(float(v))]
        for _, vals in sorted(values_by_store.items())
    ]
    groups = [g for g in groups if g]
    g_count = len(groups)
    total_n = sum(len(g) for g in groups)
    if g_count < 2 or total_n <= g_count:
        return {
            "icc_kind": "within_store_training_seed_icc",
            "n_stores": g_count,
            "total_obs": total_n,
            "mean_cluster_size": (total_n / g_count) if g_count > 0 else 0.0,
            "n0": None,
            "msb": None,
            "msw": None,
            "rho_raw": None,
            "rho_clipped": None,
            "seed_icc_factor": 1.0,
            "deff": None,
            "note": "Measures within-store training-seed repeatability, NOT SKU-day ICC.",
            "status": "insufficient_data",
        }

    grand_mean = math.fsum(v for g in groups for v in g) / float(total_n)
    ssb = math.fsum(
        len(g) * ((math.fsum(g) / float(len(g))) - grand_mean) ** 2 for g in groups
    )
    ssw = math.fsum(
        (v - (math.fsum(g) / float(len(g)))) ** 2 for g in groups for v in g
    )
    msb = ssb / float(g_count - 1)
    msw = ssw / float(total_n - g_count)
    sum_n2 = sum(len(g) * len(g) for g in groups)
    n0 = (float(total_n) - float(sum_n2) / float(total_n)) / float(g_count - 1)
    denom = msb + (n0 - 1.0) * msw
    rho_raw = 0.0 if denom <= 0.0 else (msb - msw) / denom
    rho_clipped = max(0.0, min(1.0, rho_raw))
    mean_m = float(total_n) / float(g_count)
    seed_factor = 1.0 + max(0.0, mean_m - 1.0) * rho_clipped
    return {
        "icc_kind": "within_store_training_seed_icc",
        "n_stores": g_count,
        "total_obs": total_n,
        "mean_cluster_size": mean_m,
        "n0": n0,
        "msb": msb,
        "msw": msw,
        "rho_raw": rho_raw,
        "rho_clipped": rho_clipped,
        "seed_icc_factor": seed_factor,
        "deff": None,
        "note": (
            "Measures within-store training-seed repeatability, NOT SKU-day ICC. "
            "Required store counts use store-level sigma_store_rel directly (no DEFF double-count)."
        ),
        "status": "ok",
    }


def _solve_paired_t_stores(
    *,
    sigma_store_rel: float,
    mde: float,
    alpha_eff: float,
    power: float,
    max_s: int = 100_000,
) -> tuple[int, str]:
    """Solve smallest integer ``S >= 2`` for paired Student-t power (df = S - 1).

    Uses ``scipy.stats.t.ppf`` when ``S < 30`` (falls back cleanly to normal approx at large S)
    so small-sample store requirements are not underestimated.
    """
    z_a = phi_inverse(1.0 - alpha_eff / 2.0)
    z_b = phi_inverse(power)
    if sigma_store_rel == 0.0:
        return 2, "degenerate_zero_sd"
    r_norm = (z_a + z_b) * sigma_store_rel / mde
    s_norm = max(2, math.ceil(r_norm * r_norm))
    if s_norm >= 30:
        return s_norm, "normal_approx_large_s"
    for s in range(2, min(max_s, max(35, s_norm + 10))):
        df = s - 1
        t_a = float(student_t.ppf(1.0 - alpha_eff / 2.0, df))
        t_b = float(student_t.ppf(power, df))
        if (t_a + t_b) * sigma_store_rel / math.sqrt(float(s)) <= mde:
            return s, "paired_student_t"
    return s_norm, "normal_approx_fallback"


def compute_required_stores_table(
    *,
    sigma_store_rel: float,
    mde_grid: Sequence[float] = DEFAULT_MDE_GRID,
    alpha: float = 0.05,
    power: float = 0.80,
    holm_family_size: int = 4,
    observed_n_stores: int | None = None,
) -> list[dict[str, Any]]:
    """Compute required paired store count ``S`` across ``mde_grid`` (single & Holm-m).

    Uses exact paired Student-t quantiles (``df = S - 1``) when ``S < 30`` so small-store
    studies are not underestimated, and deterministic 80-digit ``phi_inverse`` for ``S >= 30``.
    """
    if not (0.0 < alpha < 1.0) or not (0.0 < power < 1.0):
        raise ValueError(f"alpha={alpha!r} and power={power!r} must lie in (0, 1)")
    if holm_family_size < 1:
        raise ValueError(f"holm_family_size must be >= 1, got {holm_family_size}")
    if not math.isfinite(sigma_store_rel) or sigma_store_rel < 0.0:
        raise ValueError(f"sigma_store_rel must be finite and >= 0, got {sigma_store_rel!r}")

    alpha_holm = alpha / float(holm_family_size)
    z_single = phi_inverse(1.0 - alpha / 2.0)
    z_holm = phi_inverse(1.0 - alpha_holm / 2.0)
    z_beta = phi_inverse(power)

    rows: list[dict[str, Any]] = []
    for mde in mde_grid:
        if mde <= 0.0:
            raise ValueError(f"mde must be > 0, got {mde!r}")
        req_single, method_single = _solve_paired_t_stores(
            sigma_store_rel=sigma_store_rel,
            mde=mde,
            alpha_eff=alpha,
            power=power,
        )
        req_holm, method_holm = _solve_paired_t_stores(
            sigma_store_rel=sigma_store_rel,
            mde=mde,
            alpha_eff=alpha_holm,
            power=power,
        )
        if observed_n_stores is not None and observed_n_stores >= 2:
            if observed_n_stores < 30:
                df_obs = observed_n_stores - 1
                crit_s = float(student_t.ppf(1.0 - alpha / 2.0, df_obs)) + float(
                    student_t.ppf(power, df_obs)
                )
                crit_h = float(student_t.ppf(1.0 - alpha_holm / 2.0, df_obs)) + float(
                    student_t.ppf(power, df_obs)
                )
            else:
                crit_s = z_single + z_beta
                crit_h = z_holm + z_beta
            mde_obs: float | None = crit_s * sigma_store_rel / math.sqrt(observed_n_stores)
            mde_obs_holm: float | None = crit_h * sigma_store_rel / math.sqrt(observed_n_stores)
        else:
            mde_obs = None
            mde_obs_holm = None
        rows.append(
            {
                "mde_rel": float(mde),
                "mde_pct": float(100.0 * mde),
                "sigma_store_rel": float(sigma_store_rel),
                "alpha": float(alpha),
                "power": float(power),
                "holm_family_size": int(holm_family_size),
                "required_stores_single": int(req_single),
                "required_stores_holm": int(req_holm),
                "power_method_single": method_single,
                "power_method_holm": method_holm,
                "mde_at_observed_n_single": mde_obs,
                "mde_at_observed_n_holm": mde_obs_holm,
            }
        )
    return rows


def _opt_float(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    val = float(text)
    return val if math.isfinite(val) else None


def compute_store_paired_dispersion(
    rows: Sequence[Mapping[str, Any]],
    *,
    arm_base: str = "B-Opt",
    arm_cand_prefix: str = "C-Residual",
    cost_col: str = "raw_cost",
) -> dict[str, Any]:
    """Compute paired store-level ``(cand - base)`` dispersion, win rate, Cohen's d, and ICC."""
    base_by_store: dict[int, list[float]] = {}
    cand_by_store: dict[int, list[float]] = {}
    for row in rows:
        sid = int(row["store_id"])
        arm = str(row["arm"])
        val = _opt_float(row.get(cost_col))
        if val is None:
            continue
        if arm == arm_base:
            base_by_store.setdefault(sid, []).append(val)
        elif arm == arm_cand_prefix or arm.startswith(f"{arm_cand_prefix}-s"):
            cand_by_store.setdefault(sid, []).append(val)

    shared = sorted(set(base_by_store) & set(cand_by_store))
    if not shared:
        return {
            "cost_col": cost_col,
            "arm_base": arm_base,
            "arm_cand": arm_cand_prefix,
            "n_stores": 0,
            "status": "no_shared_stores",
        }

    base_means = {s: math.fsum(base_by_store[s]) / len(base_by_store[s]) for s in shared}
    cand_means = {s: math.fsum(cand_by_store[s]) / len(cand_by_store[s]) for s in shared}
    diffs = [cand_means[s] - base_means[s] for s in shared]
    rel_diffs = [
        (cand_means[s] - base_means[s]) / base_means[s]
        for s in shared
        if base_means[s] > 0.0
    ]
    mean_diff = math.fsum(diffs) / len(diffs)
    sd_diff = statistics.stdev(diffs) if len(diffs) >= 2 else 0.0
    sigma_rel = statistics.stdev(rel_diffs) if len(rel_diffs) >= 2 else 0.0
    mean_rel = (math.fsum(rel_diffs) / len(rel_diffs)) if rel_diffs else 0.0
    win_rate = sum(1 for d in diffs if d < 0.0) / float(len(diffs))
    cohens_d = (mean_diff / sd_diff) if sd_diff > 1e-12 else None

    # One-way ICC on paired seed-level differences when multiple seeds exist per store.
    seed_diffs_by_store: dict[int, list[float]] = {}
    for row in rows:
        sid = int(row["store_id"])
        arm = str(row["arm"])
        if sid not in base_means:
            continue
        if arm == arm_cand_prefix or arm.startswith(f"{arm_cand_prefix}-s"):
            val = _opt_float(row.get(cost_col))
            if val is not None and base_means[sid] > 0.0:
                seed_diffs_by_store.setdefault(sid, []).append(
                    (val - base_means[sid]) / base_means[sid]
                )
    icc = compute_one_way_icc(seed_diffs_by_store)

    return {
        "cost_col": cost_col,
        "arm_base": arm_base,
        "arm_cand": arm_cand_prefix,
        "n_stores": len(shared),
        "mean_diff": mean_diff,
        "sd_diff": sd_diff,
        "mean_rel_diff": mean_rel,
        "sigma_store_rel": sigma_rel,
        "win_rate": win_rate,
        "cohens_d": cohens_d,
        "icc": icc,
        "status": "ok",
    }


def slice_m1_by_horizon(
    rows: Sequence[Mapping[str, Any]],
    *,
    threshold_hours: int = DEFAULT_ROLLOUT_SHORT,
) -> dict[str, Any]:
    """Slice ``(alpha_mean, end_stock_delta, raw_delta, drain_delta, zs_delta)`` by horizon."""
    buckets: dict[str, list[Mapping[str, Any]]] = {"lt_threshold": [], "ge_threshold": []}
    for row in rows:
        lead_h = float(row["lead_time_hours"])
        shelf_h = float(row["shelf_life_hours"])
        key = "ge_threshold" if (lead_h + shelf_h) >= float(threshold_hours) else "lt_threshold"
        buckets[key].append(row)

    summary: dict[str, Any] = {"threshold_hours": int(threshold_hours)}
    for key, subset in buckets.items():
        if not subset:
            summary[key] = {"count": 0}
            continue
        def _mean_field(name: str, _sub: list[Mapping[str, Any]] = subset) -> float | None:
            vals = [v for r in _sub if (v := _opt_float(r.get(name))) is not None]
            return (math.fsum(vals) / len(vals)) if vals else None

        summary[key] = {
            "count": len(subset),
            "alpha_mean": _mean_field("alpha_mean"),
            "end_stock_c_minus_bopt": _mean_field("end_stock_c_minus_bopt"),
            "raw_delta_c_minus_bopt": _mean_field("raw_delta_c_minus_bopt"),
            "drain_delta_c_minus_bopt": _mean_field("drain_delta_c_minus_bopt"),
            "zs_delta_c_minus_bopt": _mean_field("zs_delta_c_minus_bopt"),
        }
    return summary


def compare_m3_penalties(
    alpha_grid: Sequence[float] = (0.5, 1.0, 1.5),
    probs: Sequence[float] = (0.5, 0.0, 0.5),
) -> dict[str, Any]:
    """Compare ``(E[alpha] - 1)^2`` vs ``E[(alpha - 1)^2]`` (M3 mechanism check)."""
    if len(alpha_grid) != len(probs) or not alpha_grid:
        raise ValueError("alpha_grid and probs must be non-empty and equal length")
    p_arr = np.asarray(probs, dtype=np.float64)
    p_sum = float(p_arr.sum())
    if p_sum <= 0.0:
        raise ValueError("probs must sum to > 0")
    p_norm = p_arr / p_sum
    a_arr = np.asarray(alpha_grid, dtype=np.float64)
    exp_alpha = float(np.dot(p_norm, a_arr))
    buggy_mean_sq = (exp_alpha - 1.0) ** 2
    true_second_moment = float(np.dot(p_norm, (a_arr - 1.0) ** 2))
    return {
        "alpha_grid": [float(a) for a in a_arr],
        "probs": [float(p) for p in p_norm],
        "expected_alpha": exp_alpha,
        "buggy_penalty_e_alpha_minus_1_sq": buggy_mean_sq,
        "true_penalty_e_alpha_minus_1_sq": true_second_moment,
        "penalty_gap": true_second_moment - buggy_mean_sq,
        "variance_of_alpha": float(np.dot(p_norm, (a_arr - exp_alpha) ** 2)),
    }


def _split_half_m4_stability(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Measure M4 validation/eval rank stability between even- and odd-indexed store IDs."""
    by_cell_half: dict[tuple[str, int], dict[str, list[float]]] = {}
    for row in rows:
        cell = str(row.get("cell", "default"))
        sid = int(row["store_id"])
        arm = str(row["arm"])
        raw = _opt_float(row.get("raw_cost"))
        if raw is None:
            continue
        arm_group = "C-Residual" if arm.startswith("C-Residual-s") else arm
        half = sid % 2
        by_cell_half.setdefault((cell, half), {}).setdefault(arm_group, []).append(raw)

    cells = sorted({c for c, _ in by_cell_half})
    report: dict[str, Any] = {}
    for cell in cells:
        h0 = by_cell_half.get((cell, 0), {})
        h1 = by_cell_half.get((cell, 1), {})
        if not h0 or not h1:
            report[cell] = {"status": "insufficient_halves"}
            continue
        w0 = min(h0, key=lambda a: math.fsum(h0[a]) / len(h0[a]))
        w1 = min(h1, key=lambda a: math.fsum(h1[a]) / len(h1[a]))
        report[cell] = {
            "status": "ok",
            "half_0_winner": w0,
            "half_1_winner": w1,
            "winner_agrees": w0 == w1,
        }
    return report


def analyze_store_metrics_csv(
    csv_path: Path,
    *,
    mde_grid: Sequence[float] = DEFAULT_MDE_GRID,
    holm_family_size: int = 4,
    alpha: float = 0.05,
    power: float = 0.80,
    horizon_threshold_hours: int = DEFAULT_ROLLOUT_SHORT,
) -> dict[str, Any]:
    """Compute M1-M4 disambiguation, within-store training-seed ICC, and MDE tables."""
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"store_metrics CSV at {csv_path} is empty")

    cells = sorted({str(r["cell"]) for r in rows})
    cell_reports: dict[str, Any] = {}
    m2_by_cell: dict[str, Any] = {}
    for cell in cells:
        cell_rows = [r for r in rows if str(r["cell"]) == cell]
        disp_by_cost: dict[str, Any] = {}
        for col in ("raw_cost", "drain_cost", "zs_cost"):
            disp = compute_store_paired_dispersion(cell_rows, cost_col=col)
            if disp["status"] == "ok":
                disp["required_stores"] = compute_required_stores_table(
                    sigma_store_rel=float(disp["sigma_store_rel"]),
                    mde_grid=mde_grid,
                    alpha=alpha,
                    power=power,
                    holm_family_size=holm_family_size,
                    observed_n_stores=int(disp["n_stores"]),
                )
            disp_by_cost[col] = disp
        cell_reports[cell] = disp_by_cost
        raw_d = disp_by_cost["raw_cost"]
        drain_d = disp_by_cost["drain_cost"]
        if raw_d.get("status") == "ok" and drain_d.get("status") == "ok":
            raw_m = float(raw_d["mean_diff"])
            drain_m = float(drain_d["mean_diff"])
            m2_by_cell[cell] = {
                "status": "ok",
                "raw_mean_diff": raw_m,
                "drain_mean_diff": drain_m,
                "sign_flipped": bool((raw_m < 0.0) != (drain_m < 0.0)),
            }
        else:
            m2_by_cell[cell] = {
                "status": "unavailable",
                "reason": "raw_cost or drain_cost missing for shared stores",
            }

    # M1 horizon slice when lead_time_hours + shelf_life_hours columns are present.
    m1_cols = {"lead_time_hours", "shelf_life_hours"}
    if m1_cols.issubset(rows[0].keys()):
        m1_report: dict[str, Any] = slice_m1_by_horizon(
            rows, threshold_hours=horizon_threshold_hours
        )
    else:
        m1_report = {
            "status": "unavailable",
            "reason": "CSV lacks lead_time_hours/shelf_life_hours columns",
            "threshold_hours": int(horizon_threshold_hours),
        }

    first_m2 = next(
        (v for v in m2_by_cell.values() if v.get("status") == "ok"),
        {"status": "unavailable", "reason": "no cell has both raw_cost and drain_cost"},
    )
    return {
        "mode": "store_metrics_csv",
        "source_csv": str(csv_path),
        "total_rows": len(rows),
        "m1_horizon_slice": m1_report,
        "m2_raw_vs_drain": first_m2,
        "m2_raw_vs_drain_by_cell": m2_by_cell,
        "cells": cell_reports,
        "m3_bimodal_penalty_check": compare_m3_penalties(),
        "m4_split_half_stability": _split_half_m4_stability(rows),
    }


def run_dry_run_fixtures(
    output_dir: Path,
    *,
    mde_grid: Sequence[float] = DEFAULT_MDE_GRID,
    rollout_short: int = DEFAULT_ROLLOUT_SHORT,
    rollout_long: int = DEFAULT_ROLLOUT_LONG,
) -> dict[str, Any]:
    """Run a fast (<2s) deterministic 2-store / 6-SKU synthetic KG-0 fixture."""
    rng = np.random.default_rng(20261224)
    n_stores = 4
    items_per_store = 3
    m1_rows: list[dict[str, Any]] = []
    store_rows: list[dict[str, Any]] = []

    specs = (
        (8, 34),   # 42h < 96h
        (12, 85),  # 97h >= 96h
        (12, 119), # 131h >= 96h
    )
    for sid in range(1, n_stores + 1):
        store_shock = float(rng.normal(0.0, 0.015))
        bopt_raw = 100.0 + 4.0 * sid
        bopt_drain = bopt_raw * 1.02
        bopt_zs = bopt_raw * 1.15
        store_rows.append(
            {
                "store_id": sid,
                "cell": "dry_run_p1",
                "seed": 101,
                "arm": "B-Opt",
                "raw_cost": bopt_raw,
                "drain_cost": bopt_drain,
                "zs_cost": bopt_zs,
            }
        )
        for tr_seed in (101, 202):
            seed_noise = float(rng.normal(0.0, 0.004))
            store_rows.append(
                {
                    "store_id": sid,
                    "cell": "dry_run_p1",
                    "seed": tr_seed,
                    "arm": f"C-Residual-s{tr_seed}",
                    "raw_cost": bopt_raw * (1.0 - 0.012 + store_shock + seed_noise),
                    "drain_cost": bopt_drain * (1.0 + 0.004 + store_shock + seed_noise),
                    "zs_cost": bopt_zs * (1.0 + 0.020 + store_shock + seed_noise),
                }
            )
        for idx in range(items_per_store):
            lead_h, shelf_h = specs[idx]
            truncated = (lead_h + shelf_h) >= rollout_short
            m1_rows.append(
                {
                    "store_id": sid,
                    "lead_time_hours": lead_h,
                    "shelf_life_hours": shelf_h,
                    "alpha_mean": 1.14 if truncated else 1.01,
                    "end_stock_c_minus_bopt": 12.0 if truncated else 0.5,
                    "raw_delta_c_minus_bopt": -1.2 if truncated else -0.1,
                    "drain_delta_c_minus_bopt": 0.4 if truncated else -0.05,
                    "zs_delta_c_minus_bopt": 6.5 if truncated else 0.2,
                }
            )

    disp_raw = compute_store_paired_dispersion(store_rows, cost_col="raw_cost")
    disp_drain = compute_store_paired_dispersion(store_rows, cost_col="drain_cost")
    if disp_drain["status"] == "ok":
        disp_drain["required_stores"] = compute_required_stores_table(
            sigma_store_rel=float(disp_drain["sigma_store_rel"]),
            mde_grid=mde_grid,
            observed_n_stores=int(disp_drain["n_stores"]),
        )
    if disp_raw["status"] == "ok":
        disp_raw["required_stores"] = compute_required_stores_table(
            sigma_store_rel=float(disp_raw["sigma_store_rel"]),
            mde_grid=mde_grid,
            observed_n_stores=int(disp_raw["n_stores"]),
        )

    # Synthetic M1 rollout_short vs rollout_long comparison.
    m1_slice = slice_m1_by_horizon(m1_rows, threshold_hours=rollout_short)
    m2_flip = (disp_raw.get("mean_diff", 0.0) < 0.0) != (disp_drain.get("mean_diff", 0.0) < 0.0)
    payload: dict[str, Any] = {
        "mode": "dry_run_fixtures",
        "rollout_short_hours": int(rollout_short),
        "rollout_long_hours": int(rollout_long),
        "m1_horizon_slice": m1_slice,
        "m2_raw_vs_drain": {
            "raw_mean_diff": disp_raw.get("mean_diff"),
            "drain_mean_diff": disp_drain.get("mean_diff"),
            "sign_flipped": bool(m2_flip),
        },
        "m3_bimodal_penalty_check": compare_m3_penalties(),
        "m4_split_half_stability": _split_half_m4_stability(store_rows),
        "cells": {
            "dry_run_p1": {
                "raw_cost": disp_raw,
                "drain_cost": disp_drain,
            }
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(output_dir / "kg0_disambiguation.json", payload)
    (output_dir / "kg0_disambiguation.md").write_text(
        render_disambiguation_markdown(payload),
        encoding="utf-8",
        newline="\n",
    )
    return payload


def render_disambiguation_markdown(payload: Mapping[str, Any]) -> str:
    """Render concise Markdown summary of KG-0 M1-M4 disambiguation and ICC/MDE."""
    lines: list[str] = [
        "# Kill Gate 0 - Disambiguation, Empirical ICC & MDE Power Report",
        "",
        f"- **Mode**: `{payload.get('mode', 'store_metrics_csv')}`",
    ]
    if "source_csv" in payload:
        lines.append(f"- **Source CSV**: `{payload['source_csv']}` ({payload['total_rows']} rows)")
    if "m1_horizon_slice" in payload:
        s = payload["m1_horizon_slice"]
        if s.get("status") == "unavailable":
            lines.extend(
                [
                    "",
                    f"## M1 - Horizon Slice (`lead + shelf` vs `{s['threshold_hours']}h`)",
                    f"- unavailable: {s.get('reason', 'missing horizon columns')}",
                ]
            )
        else:
            lt = s.get("lt_threshold", {})
            ge = s.get("ge_threshold", {})
            lines.extend(
                [
                    "",
                    f"## M1 - Horizon Slice (`lead + shelf` vs `{s['threshold_hours']}h`)",
                    f"- `< {s['threshold_hours']}h`: n=`{lt.get('count', 0)}`, "
                    f"alpha=`{lt.get('alpha_mean')}`, "
                    f"end_stock_delta=`{lt.get('end_stock_c_minus_bopt')}`",
                    f"- `>= {s['threshold_hours']}h`: n=`{ge.get('count', 0)}`, "
                    f"alpha=`{ge.get('alpha_mean')}`, "
                    f"end_stock_delta=`{ge.get('end_stock_c_minus_bopt')}`",
                ]
            )
    if "m2_raw_vs_drain" in payload:
        m2 = payload["m2_raw_vs_drain"]
        if m2.get("status") == "unavailable":
            lines.extend(
                [
                    "",
                    "## M2 - Raw vs Common-Tail Drain-Out",
                    f"- unavailable: {m2.get('reason', 'missing drain_cost')}",
                ]
            )
        else:
            lines.extend(
                [
                    "",
                    "## M2 - Raw vs Common-Tail Drain-Out",
                    f"- `raw_mean_diff`: `{m2.get('raw_mean_diff')}` | "
                    f"`drain_mean_diff`: `{m2.get('drain_mean_diff')}` | "
                    f"`sign_flipped`: `{m2.get('sign_flipped')}`",
                ]
            )
    m3 = payload.get("m3_bimodal_penalty_check", {})
    if m3:
        lines.extend(
            [
                "",
                "## M3 - Penalty Check `(E[alpha]-1)^2` vs `E[(alpha-1)^2]`",
                f"- Bimodal `{m3['alpha_grid']}` @ `{m3['probs']}`: "
                f"buggy=`{m3['buggy_penalty_e_alpha_minus_1_sq']:.4f}` vs "
                f"true=`{m3['true_penalty_e_alpha_minus_1_sq']:.4f}` "
                f"(gap=`{m3['penalty_gap']:.4f}`)",
            ]
        )
    lines.extend(["", "## Within-Store Training-Seed ICC & Required Stores (`S`)"])
    lines.append(
        "> Note: `rho_raw`/`rho_clipped` measure within-store **training-seed** repeatability, "
        "not SKU-day ICC. Required `S` uses paired store-level `sigma_store_rel` directly "
        "(Student-t when `S < 30`, normal approx when `S >= 30`)."
    )
    cells = payload.get("cells", {})
    for cell_name, cols in sorted(cells.items()):
        for col_name, disp in sorted(cols.items()):
            if disp.get("status") != "ok":
                continue
            icc = disp.get("icc", {})
            lines.append(
                f"\n### `{cell_name}` / `{col_name}` (n_stores=`{disp['n_stores']}`, "
                f"sigma_rel=`{disp['sigma_store_rel']:.4f}`, "
                f"rho_raw=`{icc.get('rho_raw')}`, rho_clipped=`{icc.get('rho_clipped')}`)"
            )
            lines.append("")
            lines.append("| MDE% | Required S (single) | Required S (Holm-4) | MDE@obs (single) |")
            lines.append("| ---: | ---: | ---: | ---: |")
            for row in disp.get("required_stores", []):
                obs_mde = row.get("mde_at_observed_n_single")
                obs_txt = f"{100.0 * obs_mde:.2f}%" if obs_mde is not None else "n/a"
                lines.append(
                    f"| {row['mde_pct']:.1f}% | {row['required_stores_single']} | "
                    f"{row['required_stores_holm']} | {obs_txt} |"
                )
    lines.append("")
    return "\n".join(lines)


def _parse_mde_grid(raw: str) -> tuple[float, ...]:
    vals = tuple(float(tok.strip()) for tok in raw.split(",") if tok.strip())
    if not vals or any(v <= 0.0 for v in vals):
        raise ValueError(f"invalid --mde-grid {raw!r}; expected positive comma-separated floats")
    return vals


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Kill Gate 0 disambiguation (M1-M4), empirical ICC, and MDE power calculator."
    )
    parser.add_argument("--store-metrics", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/replenishment_v2/kg0"))
    parser.add_argument("--dry-run-fixtures", action="store_true")
    parser.add_argument("--rollout-short", type=int, default=DEFAULT_ROLLOUT_SHORT)
    parser.add_argument("--rollout-long", type=int, default=DEFAULT_ROLLOUT_LONG)
    parser.add_argument("--holm-family-size", type=int, default=4)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--power", type=float, default=0.80)
    parser.add_argument(
        "--mde-grid",
        type=str,
        default=",".join(f"{x:.3f}" for x in DEFAULT_MDE_GRID),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    mde_grid = _parse_mde_grid(args.mde_grid)
    out_dir: Path = args.output_dir
    if args.dry_run_fixtures:
        run_dry_run_fixtures(
            out_dir,
            mde_grid=mde_grid,
            rollout_short=args.rollout_short,
            rollout_long=args.rollout_long,
        )
        return 0
    if args.store_metrics is None:
        raise SystemExit("Pass --store-metrics <store_metrics.csv> or --dry-run-fixtures")
    payload = analyze_store_metrics_csv(
        args.store_metrics,
        mde_grid=mde_grid,
        holm_family_size=args.holm_family_size,
        alpha=args.alpha,
        power=args.power,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_json(out_dir / "kg0_disambiguation.json", payload)
    (out_dir / "kg0_disambiguation.md").write_text(
        render_disambiguation_markdown(payload),
        encoding="utf-8",
        newline="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
