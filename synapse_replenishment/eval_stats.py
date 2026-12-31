"""Evaluation helpers, paired BCa Holm verdicts, and compact MDE power helper."""

from __future__ import annotations

import csv
import dataclasses
import json
import math
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import t as student_t

from synapse_kernel.proof.analysis import BAND as PREREG_BAND
from synapse_kernel.proof.analysis import bootstrap as proof_bootstrap
from synapse_kernel.proof.analysis import bootstrap_seed as proof_bootstrap_seed
from synapse_kernel.proof.analysis import endpoint as proof_endpoint
from synapse_kernel.proof.analysis import holm as proof_holm
from synapse_kernel.proof.analysis import index_stream as proof_index_stream
from synapse_kernel.proof.analysis import phi_inverse
from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_replenishment.manifest import CohortData, SupplierSpec

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from synapse_replenishment.censoring import RecoveredDemand
    from synapse_replenishment.env import DecisionRecord, V2Outcome
    from synapse_replenishment.forecast import ForecastBundle, SeasonalMeanBaseline
    from synapse_replenishment.metrics import StoreMetrics
    from synapse_replenishment.tape import ScenarioTape

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]

HOURS_PER_DAY: Final[int] = 24
DEFAULT_MDE_GRID: Final[tuple[float, ...]] = (0.005, 0.010, 0.015, 0.020, 0.025)
EXPLORATORY_LABEL: Final[str] = (
    "EXPLORATORY: real-data-informed simulated replay "
    "(not pristine holdout, not realized retailer savings)"
)


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_json(obj) + "\n", encoding="utf-8", newline="\n")


def write_csv(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8", newline="\n")
        return
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def parse_suppliers(raw_suppliers: Sequence[dict[str, Any]]) -> tuple[SupplierSpec, ...]:
    return tuple(
        SupplierSpec(
            name=str(e["name"]),
            delivery_hours=tuple(int(h) for h in e["delivery_hours"]),
            lead_time_hours=int(e["lead_time_hours"]),
        )
        for e in raw_suppliers
    )


def parse_weights(raw_weights: dict[str, Any] | None) -> Weights:
    if not raw_weights:
        return PRIMARY
    return Weights(
        margin=float(raw_weights.get("margin", PRIMARY.margin)),
        beyond=float(raw_weights.get("beyond", PRIMARY.beyond)),
        carrying=float(raw_weights.get("carrying", PRIMARY.carrying)),
    )


def compute_warmup_days(suppliers: Sequence[SupplierSpec], shelf_life_grid: Sequence[int]) -> int:
    return math.ceil(
        (max(int(s) for s in shelf_life_grid) + max(s.lead_time_hours for s in suppliers))
        / HOURS_PER_DAY
    )


def extract_dataset_settings(cfg: Mapping[str, Any]) -> dict[str, Any]:
    ds = dict(cfg.get("dataset", {}))
    return {
        "seed": int(ds.get("seed", 20261223)),
        "max_stores": int(ds.get("max_stores", 16)),
        "max_series": int(ds.get("max_series", 240)),
        "train_days": int(ds.get("train_days", 54)),
        "fit_start_day": int(ds.get("fit_start_day", 14)),
        "val_days": int(ds.get("val_days", 14)),
        "min_train_mean_units": float(ds.get("min_train_mean_units", 1.0)),
        "min_train_instock_days": int(ds.get("min_train_instock_days", 10)),
    }


def slice_bundle(bundle: ForecastBundle, start_day: int, end_day: int) -> ForecastBundle:
    return dataclasses.replace(
        bundle,
        mean=np.ascontiguousarray(bundle.mean[:, start_day:end_day]),
        quantiles={
            k: np.ascontiguousarray(v[:, start_day:end_day]) for k, v in bundle.quantiles.items()
        },
        hourly_table=np.ascontiguousarray(bundle.hourly_table[start_day:end_day]),
    )


def cohort_from_recovered(
    cohort: CohortData, rec: RecoveredDemand, *, clear_oos: bool
) -> CohortData:
    new_oos = np.zeros_like(cohort.oos) if clear_oos else cohort.oos
    return dataclasses.replace(
        cohort, hours_sale_units=rec.hourly_units.astype(np.float64), oos=new_oos
    )


def build_oracle_hourly(
    cohort: CohortData,
    rec: RecoveredDemand,
    baseline: SeasonalMeanBaseline,
    start_day: int,
    end_day: int,
) -> F64:
    daily_true = rec.daily_units[:, start_day:end_day]
    days, n_s = end_day - start_day, cohort.hours_sale_units.shape[0]
    pi = np.asarray(baseline.category_dow_hourly_pi, dtype=np.float64)
    groups = np.asarray(baseline.series_group_idx, dtype=np.int64)
    dows = np.asarray(cohort.dow[start_day:end_day], dtype=np.int64)
    out = np.zeros((days, HOURS_PER_DAY, n_s), dtype=np.float64)
    for d in range(days):
        prof = pi[groups, int(dows[d]) % 7, :]
        psum = prof.sum(axis=1, keepdims=True)
        pnorm = np.where(psum > 1e-12, prof / np.maximum(psum, 1e-12), 1.0 / HOURS_PER_DAY)
        out[d] = (daily_true[:, d : d + 1] * pnorm).T
    return np.ascontiguousarray(out.reshape(-1, n_s), dtype=np.float64)


def paired_store_stats(
    base_costs: Mapping[int, float], cand_costs: Mapping[int, float]
) -> tuple[float, float | None]:
    shared = sorted(set(base_costs) & set(cand_costs))
    if not shared:
        return 0.0, None
    diffs = np.array([cand_costs[s] - base_costs[s] for s in shared], dtype=np.float64)
    win_rate = float(np.mean(diffs < 0.0))
    if diffs.size < 2:
        return win_rate, None
    sd = float(np.std(diffs, ddof=1))
    return (win_rate, None) if sd <= 1e-12 else (win_rate, float(np.mean(diffs) / sd))


def paired_store_mde(
    sigma_store_rel: float,
    *,
    mde_grid: Sequence[float] = DEFAULT_MDE_GRID,
    alpha: float = 0.025,
    power: float = 0.80,
    holm_family_size: int = 4,
) -> list[dict[str, Any]]:
    """Minimal paired store-level sample-size table using Student-t / normal quantiles."""
    z_beta = float(phi_inverse(power))
    rows: list[dict[str, Any]] = []
    for mde in mde_grid:
        res: dict[str, Any] = {"mde_rel": float(mde)}
        for label, a_eff in (("single", alpha), ("holm", alpha / max(1, holm_family_size))):
            z_a = float(phi_inverse(1.0 - a_eff))
            n_est = max(2, math.ceil(((z_a + z_beta) * sigma_store_rel / max(mde, 1e-12)) ** 2))
            while n_est < 50_000:
                df = n_est - 1
                ncp = math.sqrt(n_est) * (mde / max(sigma_store_rel, 1e-12))
                t_crit = float(student_t.ppf(1.0 - a_eff, df))
                if 1.0 - float(student_t.cdf(t_crit - ncp, df)) >= power:
                    break
                n_est += 1
            res[f"required_stores_{label}"] = n_est
        rows.append(res)
    return rows


def assert_same_orders(
    dec_a: Sequence[DecisionRecord], dec_b: Sequence[DecisionRecord], label: str
) -> None:
    if len(dec_a) != len(dec_b):
        raise AssertionError(f"{label}: decision count mismatch {len(dec_a)} != {len(dec_b)}")
    for ra, rb in zip(dec_a, dec_b, strict=True):
        if ra.hour != rb.hour or ra.item_index != rb.item_index:
            raise AssertionError(f"{label}: decision key mismatch {ra} vs {rb}")
        if ra.projected_order != rb.projected_order:
            raise AssertionError(
                f"{label}: order mismatch h={ra.hour} i={ra.item_index}: "
                f"{ra.projected_order} != {rb.projected_order}"
            )


def holm_adjust_paired_bca(
    paired_series_by_key: Mapping[str, tuple[Mapping[int, float], Mapping[int, float]]],
    *,
    seed: int,
    family_alpha: float = 0.025,
) -> dict[str, Any]:
    """Exact paired BCa Holm step-down via ``synapse_kernel.proof.analysis.holm``."""
    keys = sorted(paired_series_by_key)
    if not keys:
        return {
            "family_size": 0,
            "family_alpha_one_sided": family_alpha,
            "method": "paired_bca_proof_holm",
            "hypotheses": {},
        }
    boot_map: dict[str, Any] = {}
    point_map: dict[str, float] = {}
    diffs_map: dict[str, F64] = {}
    sizes: dict[str, int] = {}
    for k in keys:
        bm, cm = paired_series_by_key[k]
        shared = sorted(set(bm) & set(cm))
        diffs = np.array([float(cm[s]) - float(bm[s]) for s in shared], dtype=np.float64)
        point_map[k], diffs_map[k] = float(diffs.mean()) if diffs.size else 0.0, diffs
        if diffs.size >= 2:
            sizes[k] = int(diffs.size)
    idx_map = (
        proof_index_stream(
            proof_bootstrap_seed(f"{seed}:holm".encode()), sizes, cells=sorted(sizes)
        )
        if sizes
        else {}
    )
    for k in keys:
        boot_map[k] = proof_bootstrap(diffs_map[k], idx_map[k]) if k in idx_map else None

    def _clear(k: str) -> Callable[[float], bool]:
        return lambda gamma: (
            boot_map[k] is not None
            and math.isfinite(float(proof_endpoint(boot_map[k], 1.0 - gamma)))
            and float(proof_endpoint(boot_map[k], 1.0 - gamma)) < 0.0
        )

    rejected, steps = proof_holm({k: _clear(k) for k in keys}, alpha=family_alpha)
    hyps = {
        k: {
            "point_delta_vs_BOpt": point_map[k],
            "bca_ci95": [
                float(proof_endpoint(boot_map[k], 0.025)),
                float(proof_endpoint(boot_map[k], 0.975)),
            ]
            if boot_map[k] is not None
            else [point_map[k], point_map[k]],
            "holm_rejected_025": k in rejected,
        }
        for k in keys
    }
    return {
        "family_size": len(keys),
        "family_alpha_one_sided": family_alpha,
        "method": "paired_bca_proof_holm",
        "steps": steps,
        "hypotheses": hyps,
    }


def store_metric_verdict(
    store_costs_by_arm: Mapping[str, Mapping[int, float]],
    agg_costs_by_arm: Mapping[str, float],
    fill_by_arm: Mapping[str, float],
    seed_arms: Sequence[str],
    *,
    seed: int,
    metric_name: str,
    max_fill_drop: float = 0.01,
    holm_rejected_bopt: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    """Paired BCa verdict failing CLOSED when ``holm_rejected_bopt`` is ``None`` or missing."""
    from synapse_replenishment.metrics import paired_store_bootstrap

    base_a, base_b1, base_bopt = (
        store_costs_by_arm["A"],
        store_costs_by_arm["B1"],
        store_costs_by_arm["B-Opt"],
    )
    bopt_vs_b1 = paired_store_bootstrap(base_b1, base_bopt, seed=seed, method="bca")
    bopt_beats_b1 = (
        bopt_vs_b1[2] < 0.0 and (fill_by_arm["B-Opt"] - fill_by_arm["B1"]) >= -max_fill_drop
    )
    seed_checks: list[dict[str, Any]] = []
    all_b1 = all_bopt = True
    for s_arm in seed_arms:
        sc = store_costs_by_arm[s_arm]
        ci_a = paired_store_bootstrap(base_a, sc, seed=seed, method="bca")
        ci_b1 = paired_store_bootstrap(base_b1, sc, seed=seed, method="bca")
        ci_bopt = paired_store_bootstrap(base_bopt, sc, seed=seed, method="bca")
        win_b1, d_b1 = paired_store_stats(base_b1, sc)
        win_bopt, d_bopt = paired_store_stats(base_bopt, sc)
        beats_b1 = ci_b1[2] < 0.0 and (fill_by_arm[s_arm] - fill_by_arm["B1"]) >= -max_fill_drop
        # Fail CLOSED: missing or None holm_rejected_bopt never grants Holm clearance.
        holm_ok = (
            False if holm_rejected_bopt is None else bool(holm_rejected_bopt.get(s_arm, False))
        )
        beats_bopt = (
            ci_bopt[2] < 0.0
            and (fill_by_arm[s_arm] - fill_by_arm["B-Opt"]) >= -max_fill_drop
            and holm_ok
        )
        all_b1, all_bopt = all_b1 and beats_b1, all_bopt and beats_bopt
        seed_checks.append(
            {
                "arm": s_arm,
                "cost_per_day": agg_costs_by_arm[s_arm],
                "fill_rate": fill_by_arm[s_arm],
                "delta_vs_A_ci95": list(ci_a),
                "delta_vs_B1_ci95": list(ci_b1),
                "delta_vs_BOpt_ci95": list(ci_bopt),
                "win_rate_vs_B1": win_b1,
                "cohens_d_vs_B1": d_b1,
                "win_rate_vs_BOpt": win_bopt,
                "cohens_d_vs_BOpt": d_bopt,
                "holm_rejected_bopt": holm_ok,
                "beats_B1": beats_b1,
                "beats_BOpt": beats_bopt,
            }
        )
    n_s = len(seed_arms)
    if n_s == 0:
        verdict, rationale = (
            ("b_opt_captures_gain", f"No C-Residual seeds ran; B-Opt beats B1 ({metric_name}).")
            if bopt_beats_b1
            else ("b1_sufficient_or_inconclusive", f"No C-Residual seeds ran ({metric_name}).")
        )
    elif all_b1 and all_bopt:
        verdict, rationale = (
            "learned_policy_wins",
            f"All {n_s} C-Residual seeds beat B1 and B-Opt ({metric_name}, BCa+Holm).",
        )
    elif bopt_beats_b1 and not all_bopt:
        verdict, rationale = (
            "b_opt_captures_gain",
            f"B-Opt beats B1 ({metric_name}); C-Residual does not clear B-Opt across {n_s} seeds.",
        )
    elif all_b1 and not all_bopt:
        verdict, rationale = (
            "beats_b1_not_bopt",
            f"C-Residual beats B1 across {n_s} seeds ({metric_name}) but not B-Opt.",
        )
    else:
        verdict, rationale = (
            "b1_sufficient_or_inconclusive",
            f"C-Residual does not consistently beat B1 and B-Opt ({metric_name}).",
        )
    costs = [agg_costs_by_arm[s] for s in seed_arms]
    return {
        "metric": metric_name,
        "verdict": verdict,
        "rationale": rationale,
        "c_residual_mean_cost": float(np.mean(costs)) if costs else 0.0,
        "c_residual_std_cost": float(np.std(costs)) if costs else 0.0,
        "bopt_vs_b1_ci95": list(bopt_vs_b1),
        "bopt_beats_b1": bopt_beats_b1,
        "seed_checks": seed_checks,
    }


def per_store_rows_for_arm(
    tape: ScenarioTape,
    outcome: V2Outcome,
    *,
    cell: str,
    seed: int,
    arm: str,
    measured_days: float,
    weights: Weights,
    drain_by_store: Mapping[int, float] | None,
    arm_latency_ms: float,
) -> list[dict[str, Any]]:
    prices = np.asarray(tape.prices, dtype=np.float64)
    p_raw = (
        prices
        * (
            weights.lost_sale * outcome.lost
            + weights.waste * outcome.wasted
            + weights.holding_per_h2 * outcome.holding2
        )
        / measured_days
    )
    p_zs = p_raw + prices * (weights.waste * outcome.end_on_hand) / measured_days
    n_tot = max(1, int(tape.demand.shape[1]))
    fb_by_i: dict[int, int] = {}
    for rec in outcome.decisions:
        if rec.used_fallback:
            fb_by_i[rec.item_index] = fb_by_i.get(rec.item_index, 0) + 1
    end_oo, ord_tot = (
        getattr(outcome, "end_on_order", None),
        getattr(outcome, "ordered_total", None),
    )
    rows: list[dict[str, Any]] = []
    for sid in sorted({int(s) for s in tape.store_ids}):
        ix = np.nonzero(tape.store_ids == sid)[0]
        sold, dem = int(outcome.sold[ix].sum()), int(outcome.demanded[ix].sum())
        dr = drain_by_store.get(sid) if drain_by_store is not None else None
        rows.append(
            {
                "store_id": sid,
                "cell": cell,
                "seed": seed,
                "arm": arm,
                "raw_cost": f"{math.fsum(float(p_raw[int(i)]) for i in ix):.6f}",
                "drain_cost": f"{dr:.6f}" if dr is not None else "",
                "zs_cost": f"{math.fsum(float(p_zs[int(i)]) for i in ix):.6f}",
                "fill_rate": f"{(sold / dem) if dem > 0 else 0.0:.6f}",
                "waste_units": int(outcome.wasted[ix].sum()),
                "lost_units": int(outcome.lost[ix].sum()),
                "holding2": int(outcome.holding2[ix].sum()),
                "end_on_hand": int(outcome.end_on_hand[ix].sum()),
                "end_on_order": int(end_oo[ix].sum())
                if isinstance(end_oo, np.ndarray) and end_oo.shape == tape.store_ids.shape
                else "",
                "ordered_total": int(ord_tot[ix].sum())
                if isinstance(ord_tot, np.ndarray) and ord_tot.shape == tape.store_ids.shape
                else "",
                "fallback_count": sum(fb_by_i.get(int(i), 0) for i in ix),
                "latency_ms": f"{arm_latency_ms * (len(ix) / n_tot):.3f}",
            }
        )
    return rows


def evaluate_band_sensitivity(
    outcomes_by_cell: Mapping[str, Mapping[str, tuple[ScenarioTape, V2Outcome, float]]],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for m_val, g_val, r_val in PREREG_BAND:
        w, tau = (
            Weights(margin=m_val, beyond=g_val, carrying=r_val),
            (m_val + g_val) / (1.0 + g_val),
        )
        for ck, arms in sorted(outcomes_by_cell.items()):
            raw_b, zs_b = {}, {}
            for a_id, (tape, out, md) in sorted(arms.items()):
                if a_id == "O-Oracle":
                    continue
                pr = np.asarray(tape.prices, float)
                pr_raw = (
                    pr
                    * (
                        w.lost_sale * out.lost
                        + w.waste * out.wasted
                        + w.holding_per_h2 * out.holding2
                    )
                    / md
                )
                pr_zs = pr_raw + pr * (w.waste * out.end_on_hand) / md
                raw_b[a_id], zs_b[a_id] = (
                    math.fsum(float(x) for x in pr_raw),
                    math.fsum(float(x) for x in pr_zs),
                )
            rows.append(
                {
                    "cell": ck,
                    "margin": m_val,
                    "beyond": g_val,
                    "carrying": r_val,
                    "critical_fractile_tau": round(tau, 6),
                    "high_fractile_gt_050": tau > 0.5,
                    "winner_raw": min(raw_b, key=lambda a: raw_b[a]) if raw_b else "",
                    "winner_zs": min(zs_b, key=lambda a: zs_b[a]) if zs_b else "",
                    "raw_costs": {k: round(v, 4) for k, v in raw_b.items()},
                    "zs_costs": {k: round(v, 4) for k, v in zs_b.items()},
                }
            )
    return {
        "band_mode": "exact_outcome_rescore_27pt",
        "n_weight_points": len(PREREG_BAND),
        "rows": rows,
    }


def render_summary_md(
    *,
    run_id: str,
    manifest: dict[str, Any],
    all_metrics: dict[tuple[str, int], dict[str, StoreMetrics]],
    diag_by_arm: dict[tuple[str, int, str], dict[str, Any]],
    verdicts: dict[tuple[str, int], dict[str, Any]],
    card_md: str,
) -> str:
    lines = [
        f"# Synapse Replenishment v2 — Session 2 Summary (`{run_id}`)",
        "",
        f"> **Label**: {EXPLORATORY_LABEL}",
        "",
        f"- **Git SHA**: `{manifest['git_sha']}` | **Seed**: `{manifest['seed']}` | "
        f"**Runtime**: `{manifest['runtime_seconds']:.2f}s` | "
        f"**Peak RSS**: `{manifest['peak_rss_mb']:.1f} MiB`",
        f"- **B-Opt**: `M={manifest['bopt_samples']}`, "
        f"`mode={manifest['bopt_correlation_mode']}`, "
        f"`analytic={manifest['bopt_use_analytic']}`",
        "",
    ]
    ordered_base = ["A", "B1", "BSP-low-EW", "CBS", "Emp-NV", "DualBal", "C-Null", "B-Opt"]
    for (mode, pack), m_by_arm in sorted(all_metrics.items()):
        lines.extend(
            [
                f"## Mode: `{mode}` | Case Pack: `{pack}`",
                "",
                (
                    "| Arm | Cost/day (raw) | Zero-Salv | Fill | OSA | Waste% | "
                    "Override | PackRnd | AlphaBnd | Alpha | Violations |"
                ),
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for arm in [
            *ordered_base,
            *(f"C-Residual-s{s}" for s in manifest["train_seeds"]),
            "O-Oracle",
        ]:
            if arm not in m_by_arm:
                continue
            m, d = m_by_arm[arm], diag_by_arm.get((mode, pack, arm), {})
            ovr = f"{100.0 * float(d['override_rate']):.1f}%" if "override_rate" in d else "-"
            prn = (
                f"{100.0 * float(d['pack_rounded_rate']):.1f}%" if "pack_rounded_rate" in d else "-"
            )
            abn = f"{100.0 * float(d['alpha_bound_rate']):.1f}%" if "alpha_bound_rate" in d else "-"
            alp = f"{float(d['alpha_mean']):.3f}" if "alpha_mean" in d else "-"
            lines.append(
                f"| {arm} | {m.total_cost_per_day:.3f} | {m.terminal_adj_cost_zero_salvage:.3f} | "
                f"{m.fill_rate:.3f} | {m.osa_rate:.3f} | {100.0 * m.waste_share:.2f}% | "
                f"{ovr} | {prn} | {abn} | {alp} | {m.constraint_violations} |"
            )
        vd = verdicts[(mode, pack)]
        lines.extend(["", f"**Verdict**: `{vd['verdict']}` — {vd['rationale']}", ""])
    if card_md:
        lines.extend(["## Decision Card Preview", "", card_md.rstrip(), ""])
    return "\n".join(lines)
