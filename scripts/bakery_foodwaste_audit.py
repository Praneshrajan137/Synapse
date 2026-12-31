"""Standalone MIT bakery food-waste audit (Reduce-Foodwaste-Dataset)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from synapse_kernel.proof.analysis import (  # noqa: E402,E501
    Boot,
    assert_stream_pinned,
    bootstrap,
    bootstrap_seed,
    endpoint,
    holm,
    index_stream,
    interval95,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

BASE_URL: Final[str] = "https://raw.githubusercontent.com/Green-AI-Hub-Mittelstand/Reduce-Foodwaste-Dataset/main/"  # noqa: E501
REQUIRED_CSV: Final[tuple[str, ...]] = ("train.csv", "test.csv", "truth.csv")
DOWNLOAD_FILES: Final[tuple[str, ...]] = (*REQUIRED_CSV, "LICENSE")
CRS: Final[tuple[float, ...]] = (0.50, 0.65, 0.75, 0.85)
CAT_COLS: Final[tuple[str, ...]] = ("is_state_holiday", "is_school_holiday", "is_special_day")
WX_COLS: Final[tuple[str, ...]] = ("temperature_max", "temperature_min", "temperature_mean", "sunshine_sum", "precipitation_sum")  # noqa: E501
HIST_COLS: Final[tuple[str, ...]] = ("store_c", "dow", "lag_1", "lag_7", "lag_14", "lag_28", "roll_mean_7", "roll_std_7", "roll_mean_28")  # noqa: E501
CAL_COLS: Final[tuple[str, ...]] = (*HIST_COLS, *(f"{c}_c" for c in CAT_COLS))
WX_LAG_COLS: Final[tuple[str, ...]] = (*CAL_COLS, *(f"{c}_lag1" for c in WX_COLS))
WX_ORACLE_COLS: Final[tuple[str, ...]] = (*CAL_COLS, *WX_COLS)
LGBM_ARMS: Final[dict[str, tuple[str, ...]]] = {
    "lgbm_history_only": HIST_COLS,
    "lgbm_calendar_only": CAL_COLS,
    "lgbm_calendar_weather_lag1": WX_LAG_COLS,
    "lgbm_calendar_realized_weather_ORACLE": WX_ORACLE_COLS,
}
CAUSAL_ARMS: Final[tuple[str, ...]] = ("seasonal_dow_mean", "ewma_causal", "lgbm_history_only", "lgbm_calendar_only", "lgbm_calendar_weather_lag1", "lgbm_calendar_censored_aware")  # noqa: E501
ALL_MODEL_ARMS: Final[tuple[str, ...]] = (*CAUSAL_ARMS, "lgbm_calendar_realized_weather_ORACLE")
MILLS_ZERO: Final[float] = math.sqrt(2.0 / math.pi)
SEED_TAG: Final[bytes] = b"synapse/bakery-foodwaste-audit/v1"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_child(data_dir: Path, name: str) -> Path:
    root = data_dir.resolve()
    dest = (root / name).resolve()
    if dest.parent != root:
        raise ValueError(f"Unsafe path outside data_dir: {name!r}")
    return dest


def _download_dataset(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in DOWNLOAD_FILES:
        dest, tmp = _safe_child(data_dir, name), None
        try:
            with urllib.request.urlopen(BASE_URL + name, timeout=60) as resp:  # noqa: S310
                data = resp.read()
            with tempfile.NamedTemporaryFile(dir=data_dir, delete=False) as tf:
                tmp = Path(tf.name)
                tf.write(data)
                tf.flush()
            os.replace(tmp, dest)
            tmp = None
        finally:
            if tmp is not None and tmp.exists():
                tmp.unlink()


def _load_and_verify(data_dir: Path, expected_sha_path: Path | None) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:  # noqa: E501
    hashes = {n: _sha256_file(p) for n in DOWNLOAD_FILES if (p := _safe_child(data_dir, n)).exists()}  # noqa: E501
    if expected_sha_path is not None:
        for fname, want in json.loads(expected_sha_path.read_text(encoding="utf-8")).items():
            if hashes.get(str(fname)) != str(want):
                raise ValueError(f"SHA-256 mismatch for {fname}: got {hashes.get(str(fname))}, want {want}")  # noqa: E501
    train, test, truth = (pd.read_csv(_safe_child(data_dir, n)) for n in REQUIRED_CSV)
    if "row_id" not in test.columns or "row_id" not in truth.columns:
        raise ValueError("test.csv and truth.csv must both contain row_id")
    if len(test) != len(truth) or test["row_id"].duplicated().any() or truth["row_id"].duplicated().any() or set(test["row_id"]) != set(truth["row_id"]):  # noqa: E501
        raise ValueError("test.csv and truth.csv row_id alignment mismatch")
    merged = test.merge(truth[["row_id", "sales"]], on="row_id", how="inner", validate="1:1")
    for df in (train, merged):
        df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
        df["store"] = df["store"].astype(str)
    train = train.sort_values(["date", "store"], kind="mergesort").reset_index(drop=True)
    merged = merged.sort_values(["date", "store"], kind="mergesort").reset_index(drop=True)
    if train.duplicated(["date", "store"]).any() or merged.duplicated(["date", "store"]).any():
        raise ValueError("Duplicate (date, store) rows detected")
    return train, merged, hashes


def _quantiles(series: pd.Series[Any]) -> dict[str, float] | None:
    s = pd.to_numeric(series, errors="coerce").dropna()
    return None if s.empty else {"min": float(s.min()), "p50": float(s.median()), "p95": float(s.quantile(0.95)), "max": float(s.max())}  # noqa: E501


def _fit_affine(df: pd.DataFrame) -> dict[str, float]:
    nn = df.dropna(subset=["ordered", "unsold", "sales"])
    if len(nn) < 3:
        return {"a": 1.0, "b": 1.0, "c": 0.0, "u_min": 0.0}
    x = np.column_stack([nn["sales"].to_numpy(float), nn["unsold"].to_numpy(float), np.ones(len(nn))])  # noqa: E501
    a, b, c = np.linalg.lstsq(x, nn["ordered"].to_numpy(float), rcond=None)[0]
    return {"a": float(a), "b": float(b), "c": float(c), "u_min": float(nn["unsold"].min())}


def _fmt_dates(d: pd.Series[Any]) -> list[str]:
    return [d.min().strftime("%Y-%m-%d"), d.max().strftime("%Y-%m-%d")]


def _conservation_audit(train: pd.DataFrame, test: pd.DataFrame, aff: dict[str, float]) -> dict[str, Any]:  # noqa: E501
    nn = train.dropna(subset=["ordered", "unsold"]).copy()
    raw_r = nn["ordered"] - (nn["sales"] + nn["unsold"])
    a, b, c, u_min = aff["a"], aff["b"], aff["c"], aff["u_min"]
    aff_r = nn["ordered"] - (a * nn["sales"] + b * nn["unsold"] + c)
    var_o = float(np.var(nn["ordered"].to_numpy(float))) if len(nn) > 1 else 0.0
    u_in_s = (b / a) * (nn["unsold"] - u_min) if a != 0.0 else nn["unsold"] - u_min
    denom = (nn["sales"] - float(train["sales"].min())) + u_in_s
    all_sales = np.concatenate([train["sales"].to_numpy(float), test["sales"].to_numpy(float)])
    per_store = {
        str(st): {
            "n_train": len(grp), "n_nonnull_ord": len(gnn := grp.dropna(subset=["ordered", "unsold"])),  # noqa: E501
            "n_test": int((test["store"] == st).sum()), "sellout_at_min": int((gnn["unsold"] <= u_min + 1e-6).sum()),  # noqa: E501
            "raw_resid_mae": float((gnn["ordered"] - (gnn["sales"] + gnn["unsold"])).abs().mean()) if len(gnn) else None,  # noqa: E501
            "sales_q": _quantiles(grp["sales"]), "ordered_q": _quantiles(gnn["ordered"]), "unsold_q": _quantiles(gnn["unsold"]),  # noqa: E501
        }
        for st, grp in train.groupby("store", sort=True)
    }
    return {
        "rows": {"train": len(train), "test": len(test), "nonnull_ord_train": len(nn)},
        "stores": sorted(train["store"].unique().tolist()),
        "date_ranges": {"train": _fmt_dates(train["date"]), "nonnull_ord_train": _fmt_dates(nn["date"]) if len(nn) else None, "test": _fmt_dates(test["date"])},  # noqa: E501
        "missingness_train": {k: int(v) for k, v in train.isna().sum().items()},
        "missingness_test": {k: int(v) for k, v in test.isna().sum().items()},
        "negative_frac_train": {k: float((train[k].dropna() < 0).mean()) for k in ("sales", "unsold", "ordered") if train[k].notna().any()},  # noqa: E501
        "global_sales_zscore_check": {"mean": float(all_sales.mean()), "std_ddof0": float(all_sales.std(ddof=0))},  # noqa: E501
        "raw_residual": {"exact_zero_frac": float((raw_r == 0.0).mean()) if len(raw_r) else 0.0, "within_1e3_frac": float((raw_r.abs() <= 1e-3).mean()) if len(raw_r) else 0.0, "mean_abs_err": float(raw_r.abs().mean()) if len(raw_r) else 0.0, "max_abs_err": float(raw_r.abs().max()) if len(raw_r) else 0.0, "signed_bias": float(raw_r.mean()) if len(raw_r) else 0.0},  # noqa: E501
        "affine_identity": {"a_sales": a, "b_unsold": b, "c_intercept": c, "r2": float(1.0 - np.var(aff_r.to_numpy(float)) / var_o) if var_o > 0.0 else 1.0, "mean_abs_err": float(aff_r.abs().mean()) if len(aff_r) else 0.0, "max_abs_err": float(aff_r.abs().max()) if len(aff_r) else 0.0},  # noqa: E501
        "censoring_and_waste": {"unsold_min": u_min, "sellout_at_min_rate": float((nn["unsold"] <= u_min + 1e-6).mean()) if len(nn) else 0.0, "unsold_le_zero_raw_rate": float((nn["unsold"] <= 1e-6).mean()) if len(nn) else 0.0, "mean_unsold_in_sales_sigma": float(u_in_s.mean()) if len(u_in_s) else 0.0, "waste_ratio_minshifted_upper_bound": float(u_in_s.sum() / denom.sum()) if float(denom.sum()) > 0.0 else None, "note": "Exact U/O ratio needs unknown original means; min-shifted proxy is an upper bound."},  # noqa: E501
        "per_store": per_store,
    }


def _build_features(train: pd.DataFrame, eval_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:  # noqa: E501
    stores = sorted(train["store"].unique().tolist())
    cats = {col: sorted(train[col].astype(str).unique().tolist()) for col in CAT_COLS}
    both = pd.concat([train.assign(is_eval=0), eval_df.assign(is_eval=1)], ignore_index=True)
    both = both.sort_values(["store", "date"], kind="mergesort").reset_index(drop=True)
    both["dow"] = both["date"].dt.dayofweek.astype(int)
    both["store_c"] = pd.Categorical(both["store"], categories=stores).codes.astype(float)
    for col in CAT_COLS:
        both[f"{col}_c"] = pd.Categorical(both[col].astype(str), categories=cats[col]).codes.astype(float)  # noqa: E501
    grp = both.groupby("store", sort=False)
    s_prev = grp["sales"].shift(1)
    for lag in (1, 7, 14, 28):
        both[f"lag_{lag}"] = grp["sales"].shift(lag)
    sg = s_prev.groupby(both["store"], sort=False)
    both["roll_mean_7"] = sg.transform(lambda s: s.rolling(7, min_periods=1).mean())
    both["roll_std_7"] = sg.transform(lambda s: s.rolling(7, min_periods=2).std())
    both["roll_mean_28"] = sg.transform(lambda s: s.rolling(28, min_periods=1).mean())
    for wcol in WX_COLS:
        both[f"{wcol}_lag1"] = grp[wcol].shift(1)
    return (
        both[both["is_eval"] == 0].sort_values(["date", "store"], kind="mergesort").reset_index(drop=True),  # noqa: E501
        both[both["is_eval"] == 1].sort_values(["date", "store"], kind="mergesort").reset_index(drop=True),  # noqa: E501
    )


def _fit_lgbm(x_tr: pd.DataFrame, y_tr: np.ndarray[Any, Any]) -> Any:
    import lightgbm as lgb

    mdl = lgb.LGBMRegressor(n_estimators=180, learning_rate=0.05, num_leaves=15, min_child_samples=15, n_jobs=1, random_state=42, deterministic=True, force_col_wise=True, verbose=-1)  # noqa: E501
    return mdl.fit(x_tr, y_tr)


def _fit_predict_arms(train: pd.DataFrame, eval_df: pd.DataFrame, u_min: float) -> tuple[pd.DataFrame, dict[str, np.ndarray[Any, Any]]]:  # noqa: E501
    tr_f, ev_f = _build_features(train, eval_df)
    y_tr = tr_f["sales"].to_numpy(dtype=np.float64)
    g_mean = float(np.mean(y_tr))
    g_dow = tr_f.groupby("dow")["sales"].mean().to_dict()
    sd_map = tr_f.groupby(["store", "dow"])["sales"].mean().to_dict()
    preds: dict[str, np.ndarray[Any, Any]] = {
        "seasonal_dow_mean": np.array([float(sd_map.get((s, int(d)), g_dow.get(int(d), g_mean))) for s, d in zip(ev_f["store"], ev_f["dow"], strict=True)], dtype=np.float64)  # noqa: E501
    }
    ewma_state: dict[str, float] = {}
    ewma_pred: dict[tuple[pd.Timestamp, str], float] = {}
    comb = pd.concat([tr_f.assign(is_eval=0), ev_f.assign(is_eval=1)], ignore_index=True).sort_values(["store", "date"], kind="mergesort")  # noqa: E501
    for dt, st, dow, yv, is_ev in zip(comb["date"], comb["store"], comb["dow"], comb["sales"], comb["is_eval"], strict=True):  # noqa: E501
        eff = float(sd_map.get((str(st), int(dow)), g_dow.get(int(dow), g_mean))) - g_mean
        cur = ewma_state.get(str(st), g_mean)
        if int(is_ev) == 1:
            ewma_pred[(dt, str(st))] = cur + eff
        val = float(yv) - eff
        ewma_state[str(st)] = val if str(st) not in ewma_state else 0.25 * val + 0.75 * cur
    preds["ewma_causal"] = np.array([ewma_pred[(dt, str(st))] for dt, st in zip(ev_f["date"], ev_f["store"], strict=True)], dtype=np.float64)  # noqa: E501
    for name, cols in LGBM_ARMS.items():
        mdl = _fit_lgbm(tr_f[list(cols)], y_tr)
        preds[name] = np.asarray(mdl.predict(ev_f[list(cols)]), dtype=np.float64)
        if name == "lgbm_calendar_only":
            tr_hat = np.asarray(mdl.predict(tr_f[list(cols)]), dtype=np.float64)
            unc = (tr_f["unsold"].notna() & (tr_f["unsold"] > u_min + 1e-6)).to_numpy()
            cens = (tr_f["unsold"].notna() & (tr_f["unsold"] <= u_min + 1e-6)).to_numpy()
            pool = y_tr[unc] - tr_hat[unc] if bool(unc.any()) else y_tr - tr_hat
            sigma_u = float(np.std(pool, ddof=1)) if pool.size >= 2 else 0.0
            y_adj = y_tr.copy()
            if bool(cens.any()) and sigma_u > 0.0:
                y_adj[cens] += MILLS_ZERO * sigma_u
            preds["lgbm_calendar_censored_aware"] = np.asarray(_fit_lgbm(tr_f[list(cols)], y_adj).predict(ev_f[list(cols)]), dtype=np.float64)  # noqa: E501
    return ev_f, preds


def _make_clear(boot: Boot) -> Callable[[float], bool]:
    def _clear(gamma: float) -> bool:
        return endpoint(boot, gamma) > 0.0
    return _clear


def _eval_panel(
    ev_f: pd.DataFrame, preds: dict[str, np.ndarray[Any, Any]], buffers: dict[str, dict[float, float]],  # noqa: E501
    *, arms: Sequence[str], rival: str, fixed_orders: dict[str, np.ndarray[Any, Any]] | None = None,
) -> dict[str, Any]:
    y = ev_f["sales"].to_numpy(dtype=np.float64)
    sum_abs_y = max(float(np.sum(np.abs(y))), 1e-12)
    stores = ev_f["store"].to_numpy()
    week_id = ((ev_f["date"] - ev_f["date"].min()).dt.days // 7).to_numpy(dtype=np.int64)
    weeks = sorted(set(week_id.tolist()))
    idx_map = index_stream(bootstrap_seed(SEED_TAG), {"p": len(weeks)}, cells=("p",)) if len(weeks) >= 2 else None  # noqa: E501
    forecast: dict[str, Any] = {}
    for arm in arms:
        yhat = fixed_orders[arm] if fixed_orders and arm in fixed_orders else preds[arm]
        err = yhat - y
        forecast[arm] = {"mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err * err))), "bias": float(np.mean(err)), "wape_abs_z": float(np.sum(np.abs(err)) / sum_abs_y), "wpe_signed_vs_abs_z": float(np.sum(err) / sum_abs_y)}  # noqa: E501
    nv: dict[str, Any] = {}
    for cr in CRS:
        costs: dict[str, np.ndarray[Any, Any]] = {}
        rows_out: dict[str, dict[str, Any]] = {}
        for arm in arms:
            is_fixed = bool(fixed_orders and arm in fixed_orders)
            q = fixed_orders[arm] if (fixed_orders and arm in fixed_orders) else preds[arm] + buffers[arm][cr]  # noqa: E501
            lost, waste = np.maximum(0.0, y - q), np.maximum(0.0, q - y)
            costs[arm] = cr * lost + (1.0 - cr) * waste
            rows_out[arm] = {"buffer": 0.0 if is_fixed else buffers[arm][cr], "mean_cost": float(np.mean(costs[arm])), "total_ordered_scaled": float(np.sum(q)), "waste_units_scaled": float(np.sum(waste)), "lost_units_scaled": float(np.sum(lost)), "oracle_gap": float(np.mean(costs[arm]))}  # noqa: E501
        comp = [a for a in arms if a != rival]
        boots = {a: bootstrap(np.array([float(np.mean(costs[rival][week_id == w] - costs[a][week_id == w])) for w in weeks]), idx_map["p"]) for a in comp} if idx_map is not None else {}  # noqa: E501
        rejected, _ = holm({a: _make_clear(boots[a]) for a in comp}, alpha=0.025) if boots else (frozenset(), [])  # noqa: E501
        for a in comp:
            gain = costs[rival] - costs[a]
            lo, hi = interval95(boots[a]) if a in boots else (float(np.mean(gain)), float(np.mean(gain)))  # noqa: E501
            st_g = {str(s): float(np.mean(gain[stores == s])) for s in sorted(set(stores.tolist()))}
            wk_g = {int(w): float(np.mean(gain[week_id == w])) for w in weeks}
            ws, ww = min(st_g, key=lambda k: st_g[k]), min(wk_g, key=lambda k: wk_g[k])
            rows_out[a]["gain_vs_rival"] = {
                "rival": rival, "mean": float(np.mean(gain)), "ci95_low": lo, "ci95_high": hi,
                "holm_alpha025": a in rejected,
                "worst_store": {"store": ws, "gain": st_g[ws]}, "worst_week": {"week": ww, "gain": wk_g[ww]},  # noqa: E501
            }
        nv[f"{cr:.2f}"] = rows_out
    return {"n_rows": len(ev_f), "n_weeks": len(weeks), "rival": rival, "forecast": forecast, "newsvendor": nv}  # noqa: E501


def _shadow_csv_wedge(train: pd.DataFrame, data_dir: Path) -> dict[str, Any]:
    from synapse_replenishment.csv_ingest import ingest_csv
    from synapse_replenishment.phantom import rank_phantom_anomalies

    out_csv = _safe_child(data_dir, "bakery_shadow_export.csv")
    exp = pd.DataFrame({"date": train["date"].dt.strftime("%Y-%m-%d"), "sku": "PASTRY_TOTAL", "store": train["store"].astype(str), "sales": train["sales"], "on_hand": train["ordered"]})  # noqa: E501
    exp.to_csv(out_csv, index=False)
    res = ingest_csv(out_csv.read_bytes())
    phantoms = rank_phantom_anomalies(res.df, top_k=10)
    return {
        "export_csv": str(out_csv), "schema_detected": res.schema_detected, "rows_in": len(exp), "rows_out": len(res.df),  # noqa: E501
        "negative_sales_in": int((train["sales"] < 0.0).sum()), "zero_sales_after_ingest_clip": int((res.df["sales"] == 0.0).sum()),  # noqa: E501
        "negative_on_hand_in": int((train["ordered"].dropna() < 0.0).sum()), "warnings": res.warnings, "missing_fields": res.missing_fields,  # noqa: E501
        "phantom_candidates_count": len(phantoms), "top_phantom_reasons": [str(p["reason"]) for p in phantoms[:3]],  # noqa: E501
    }


def _split_tail(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    u_dates = sorted(df["date"].unique().tolist())
    cut = u_dates[max(1, int(len(u_dates) * 0.75))]
    return df[df["date"] < cut].copy(), df[df["date"] >= cut].copy()


def _buffers(y: np.ndarray[Any, Any], preds: dict[str, np.ndarray[Any, Any]]) -> dict[str, dict[float, float]]:  # noqa: E501
    return {a: {cr: float(np.quantile(y - p, cr)) for cr in CRS} for a, p in preds.items()}


def run_audit(
    data_dir: Path, *, output_json: Path, download: bool = False,
    export_shadow_csv: bool = False, expected_sha_path: Path | None = None,
) -> int:
    if not all(_safe_child(data_dir, n).exists() for n in REQUIRED_CSV):
        if not download:
            print("SKIPPED_NO_DATA: reduce_foodwaste")
            return 3
        _download_dataset(data_dir)
    assert_stream_pinned()
    train, test, hashes = _load_and_verify(data_dir, expected_sha_path)
    aff = _fit_affine(train)
    audit_a = _conservation_audit(train, test, aff)
    pre_tr, val_tr = _split_tail(train)
    aff_pre = _fit_affine(pre_tr)
    val_f, val_preds = _fit_predict_arms(pre_tr, val_tr, aff_pre["u_min"])
    test_buf = _buffers(val_f["sales"].to_numpy(float), val_preds)
    pre_a, pre_b = _split_tail(pre_tr)
    _, pb_preds = _fit_predict_arms(pre_a, pre_b, aff_pre["u_min"])
    val_buf = _buffers(pre_b["sales"].to_numpy(float), pb_preds)
    nn_mask = (val_f["ordered"].notna() & val_f["unsold"].notna()).to_numpy()
    if bool(nn_mask.any()):
        vf_nn = val_f.loc[nn_mask].reset_index(drop=True)
        o_in_s = vf_nn["sales"].to_numpy(float) + (aff_pre["b"] / aff_pre["a"]) * (vf_nn["unsold"].to_numpy(float) - aff_pre["u_min"])  # noqa: E501
        panel_val = _eval_panel(vf_nn, {k: v[nn_mask] for k, v in val_preds.items()}, val_buf, arms=("incumbent_ordered", *ALL_MODEL_ARMS), rival="incumbent_ordered", fixed_orders={"incumbent_ordered": o_in_s})  # noqa: E501
    else:
        panel_val = {"n_rows": 0, "note": "no non-null ordered rows in temporal validation split"}
    test_f, test_preds = _fit_predict_arms(train, test, aff["u_min"])
    panel_test = _eval_panel(test_f, test_preds, test_buf, arms=ALL_MODEL_ARMS, rival="seasonal_dow_mean")  # noqa: E501
    where_fails = [
        "test.csv and truth.csv omit ordered/unsold (incumbent_ordered unavailable on test).",
        "On train-val, incumbent_ordered=sales+unsold>=sales has lost=0.0 by identity (right-censored observed sales).",  # noqa: E501
        "sales/unsold/ordered are independently globally z-scored (train+test sales mean=0, std=1; unknown zero origin).",  # noqa: E501
        "lgbm_calendar_realized_weather_ORACLE uses hindsight day-d weather (non-causal ceiling only).",  # noqa: E501
        "Store-aggregate pastry data lacks SKU/price/promo/shelf-count columns.",
    ]
    if panel_test["newsvendor"]["0.75"]["lgbm_calendar_weather_lag1"]["gain_vs_rival"]["worst_store"]["gain"] < 0.0:  # noqa: E501
        where_fails.append("Worst store on test CR=0.75 lags seasonal_dow_mean.")
    payload: dict[str, Any] = {
        "where_it_fails": where_fails, "dataset": "Green-AI-Hub-Mittelstand/Reduce-Foodwaste-Dataset",  # noqa: E501
        "license": "MIT", "is_scaled_units": True, "currency_claimed": None,
        "causality_note": "1-step-ahead daily replenishment using observed sales/weather strictly < day d; ORACLE uses realized day-d weather.",  # noqa: E501
        "data_sha256": hashes, "section_a_conservation": audit_a,
        "section_b_locked_test": panel_test, "section_b_train_val_paired_incumbent": panel_val,
        "section_c_shadow_csv_wedge": _shadow_csv_wedge(train, data_dir) if export_shadow_csv else None,  # noqa: E501
    }
    payload["run_digest"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()  # noqa: E501
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, indent=2, sort_keys=False), encoding="utf-8")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Audit MIT Reduce-Foodwaste-Dataset.")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--data-dir", type=Path, default=Path("artifacts/datasets/reduce_foodwaste"))
    ap.add_argument("--output-json", type=Path, default=Path("artifacts/datasets/reduce_foodwaste/audit_results.json"))  # noqa: E501
    ap.add_argument("--export-shadow-csv", action="store_true")
    ap.add_argument("--expected-sha256", type=Path, default=None)
    args = ap.parse_args(argv)
    return run_audit(args.data_dir, output_json=args.output_json, download=bool(args.download), export_shadow_csv=bool(args.export_shadow_csv), expected_sha_path=args.expected_sha256)  # noqa: E501


if __name__ == "__main__":
    sys.exit(main())
