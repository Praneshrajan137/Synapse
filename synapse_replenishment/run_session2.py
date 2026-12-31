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
    build_causal_hourly_by_decision,
    quantile_ratios_from_bundle,
)
from synapse_replenishment.censoring import (
    RecoveredDemand,
    build_synthetic_planted_cohort,
    recover_demand,
)
from synapse_replenishment.decision_card import build_decision_card, write_decision_card
from synapse_replenishment.eval_stats import (
    EXPLORATORY_LABEL,
    build_oracle_hourly,
    canonical_json,
    cohort_from_recovered,
    compute_warmup_days,
    evaluate_band_sensitivity,
    extract_dataset_settings,
    holm_adjust_paired_bca,
    parse_suppliers,
    parse_weights,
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
    assert_holdout_access_allowed,
    download_freshretailnet,
    load_cohort,
    load_config,
)
from synapse_replenishment.metrics import get_peak_rss_mb
from synapse_replenishment.session2_eval import (
    _build_base_arm_factories,
    _drain_tape,
    _eval_drain,
    _run_cell,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from synapse_replenishment.env import DecisionRecord

__all__ = [
    "_build_base_arm_factories",
    "_build_parser",
    "_drain_tape",
    "_eval_drain",
    "_holm_adjust_paired_bca",
    "_store_metric_verdict",
    "main",
    "run_session2",
]
F64, I64 = npt.NDArray[np.float64], npt.NDArray[np.int64]
SESSION2_MODES: Final = ("exposure_profile", "synthetic_planted")
SESSION2_CASE_PACKS: Final = (1, 6)
WEIGHTS_GRIDS: Final = ("primary", "band")
COVARIATE_MODE_CHOICES: Final = (
    "history_only", "calendar_only", "promo_known_hypothetical", "weather_lag1_ablation",
)
_store_metric_verdict = store_metric_verdict
_holm_adjust_paired_bca = holm_adjust_paired_bca


def _git_sha(root: Path) -> str:
    try:
        cmd = ["git", "rev-parse", "HEAD"]
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=10)
        return p.stdout.strip() if p.returncode == 0 else "unknown"
    except OSError:
        return "unknown"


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
    covariate_mode_override: str | None = None,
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
    cov_mode: Any = str(covariate_mode_override or s2.get("covariate_mode", "history_only"))
    if cov_mode not in COVARIATE_MODE_CHOICES:
        raise ValueError(f"invalid covariate_mode {cov_mode!r}")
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
            c_fit, base, cov_mode, horizon_days=1, seed=seed, lgb_params=lgb_p
        ).predict_daily_matrix(c_pred)
        b2 = LightGBMForecaster.fit(
            c_fit, base, cov_mode, horizon_days=2, seed=seed, lgb_params=lgb_p
        ).predict_daily_matrix(c_pred)
        q_rat = quantile_ratios_from_bundle(slice_bundle(b2, sp.val_start, sp.eval_start))
        bkw: dict[str, Any] = {
            "bundle_gap1": b1,
            "bundle_gap2": b2,
            "tail_mean_168": base.mean_table_168,
            "suppliers": sups,
            "max_horizon_hours": max_hor,
        }
        va_d = build_causal_hourly_by_decision(
            start_day=sp.val_start,
            end_day=sp.eval_start,
            day_of_week_start=int(c_raw.dow[sp.val_start]),
            **bkw,
        )
        ev_d = build_causal_hourly_by_decision(
            start_day=sp.eval_start,
            end_day=sp.total_days,
            day_of_week_start=int(c_raw.dow[sp.eval_start]),
            **bkw,
        )
        or_v = build_oracle_hourly(c_raw, rec, base, sp.val_start, sp.eval_start)
        or_e = build_oracle_hourly(c_raw, rec, base, sp.eval_start, sp.total_days)
        v_obs = np.rint(
            np.maximum(c_raw.hours_sale_units[:, sp.val_start : sp.eval_start, :], 0.0)
        ).sum(-1)
        v_pred = b1.mean[:, sp.val_start : sp.eval_start]
        v_msk = np.asarray(~c_raw.oos[:, sp.val_start : sp.eval_start, :].any(-1), bool)
        em = v_msk & (v_pred > 0.1)
        emp_r = (
            np.clip(v_obs[em] / v_pred[em], 0.0, 10.0) if bool(em.any()) else np.array([1.0], float)
        )
        b2_h = b2.hourly_table[sp.eval_start : sp.total_days].reshape(-1, c_raw.n_series)
        cc: dict[str, Any] = {
            "sups": sups, "shelf_grid": shelf_grid, "price": price, "w": w,
            "wu_v": wu_v, "wu_e": wu_e, "max_lt": max_lt, "max_sl": max_sl,
            "bopt_m": bopt_m, "bopt_corr": bopt_corr, "use_an": use_an,
            "do_drain": do_drain, "seed": seed, "ckpt": c_residual_checkpoint,
            "covariate_mode": cov_mode,
        }
        for pack in packs:
            key = f"{mode}_p{pack}"
            ma, da, co, cd, sr, er, info, odm, asmp, ev_t = _run_cell(
                key, mode, pack, c_raw, rec, base, b2_h, va_d, ev_d,
                or_v, or_e, q_rat, v_obs, v_pred, v_msk, emp_r, cc,
            )
            sa = info["s_arms"]
            all_m[(mode, pack)], out_cell[key], dr_cell[(mode, pack)] = ma, co, cd
            s_cell[(mode, pack)], od_meta[key] = sa, odm
            st_rows.extend(sr)
            ep_rows.extend(er)
            bopt_st.update(info["bopt_st"])
            diags.update({(mode, pack, a): d for a, d in info["diags"].items()})
            agg_raw = {a: m.total_cost_per_day for a, m in ma.items()}
            fills = {a: m.fill_rate for a, m in ma.items()}
            no_h = {s: False for s in sa}
            raw_v[(mode, pack)] = store_metric_verdict(
                {a: m.per_store_cost for a, m in ma.items()},
                agg_raw,
                fills,
                sa,
                seed=seed,
                metric_name="raw_cost",
                holm_rejected_bopt=no_h,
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
            agg_zs = {a: m.terminal_adj_cost_zero_salvage for a, m in ma.items()}
            zs_v[(mode, pack)] = store_metric_verdict(
                zs_s, agg_zs, fills, sa, seed=seed, metric_name="zs_cost", holm_rejected_bopt=no_h
            )
            use_dr = do_drain and all(a in cd for a in ("A", "B1", "B-Opt", *sa))
            pmap = cd if use_dr else {a: m.per_store_cost for a, m in ma.items()}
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
    verdicts: dict[tuple[str, int], dict[str, Any]] = {}
    for ct, ma in sorted(all_m.items()):
        cd, sa = dr_cell[ct], s_cell[ct]
        use_dr = do_drain and all(a in cd for a in ("A", "B1", "B-Opt", *sa))
        sm = cd if use_dr else {a: m.per_store_cost for a, m in ma.items()}
        agg = {a: math.fsum(float(v) for v in sm[a].values()) for a in ("A", "B1", "B-Opt", *sa)}
        h_rej = {
            s: bool(
                v_holm["hypotheses"]
                .get(f"{ct[0]}_p{ct[1]}:{s}", {})
                .get("holm_rejected_025", False)
            )
            for s in sa
        }
        verdicts[ct] = store_metric_verdict(
            sm,
            agg,
            {a: m.fill_rate for a, m in ma.items()},
            sa,
            seed=seed,
            metric_name=("drain_cost" if use_dr else "raw_cost"),
            holm_rejected_bopt=h_rej,
        )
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
        "covariate_mode": cov_mode,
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
        (("--covariate-mode",), {"type": str, "choices": COVARIATE_MODE_CHOICES, "default": None}),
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
        covariate_mode_override=a.covariate_mode,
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
