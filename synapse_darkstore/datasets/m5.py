"""M5 Forecasting - Accuracy loader, synthetic generator, and leak-free GBDT probe."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import pandas as pd

from synapse_darkstore.datasets.favorita import (
    F64,
    FAVORITA_PERISHABLE_WEIGHT,
    BoolArr,
    DatasetSkippedError,
    MultiStorePanel,
    parse_bool_series,
    resolve_data_dir,
    verify_and_digest_files,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

M5_ENV_VAR: Final[str] = "M5_DATA_DIR"
M5_FILES: Final[tuple[str, ...]] = (
    "sales_train_validation.csv", "calendar.csv", "sell_prices.csv"
)
_DAY_COL: Final[re.Pattern[str]] = re.compile(r"^d_(\d+)$")


def _sort_day_cols(columns: Sequence[str]) -> list[str]:
    matched = [
        (int(m.group(1)), str(c).strip())
        for c in columns if (m := _DAY_COL.match(str(c).strip())) is not None
    ]
    if not matched:
        raise ValueError("sales_train_validation.csv has no d_<n> day columns")
    return [col for _, col in sorted(matched, key=lambda pair: pair[0])]


def _causal_promo_proxy(price: F64, *, window: int = 28, drop_ratio: float = 0.95) -> BoolArr:
    """Flag price drops strictly relative to past-only rolling median (no future peek)."""
    n_s, n_i, n_t = price.shape
    promo = np.zeros((n_s, n_i, n_t), dtype=np.bool_)
    for t in range(1, n_t):
        hist = price[:, :, max(0, t - window):t]
        has_hist = np.any(np.isfinite(hist), axis=2)
        if not bool(has_hist.any()):
            continue
        ref = np.full((n_s, n_i), np.nan, dtype=np.float64)
        ref[has_hist] = np.nanmedian(hist[has_hist], axis=1)
        cur = price[:, :, t]
        promo[:, :, t] = (
            np.isfinite(cur) & np.isfinite(ref) & (ref > 0.0) & (cur < drop_ratio * ref)
        )
    return promo


def _build_m5_holidays(cal_aligned: pd.DataFrame, store_states: Sequence[str]) -> BoolArr:
    n_s, n_t = len(store_states), len(cal_aligned)
    hol = np.zeros((n_s, n_t), dtype=np.bool_)
    event_hit = np.zeros(n_t, dtype=np.bool_)
    for col in ("event_name_1", "event_name_2"):
        if col in cal_aligned.columns:
            event_hit |= (cal_aligned[col].fillna("").astype(str).str.strip() != "").to_numpy(bool)
    hol[:, :] = event_hit[None, :]
    for s_idx, state in enumerate(store_states):
        snap_col = f"snap_{state.strip().upper()}"
        if snap_col in cal_aligned.columns:
            hol[s_idx] |= parse_bool_series(cal_aligned[snap_col])
    return hol


def load_m5(
    data_dir: Path | str | None = None, *,
    expected_sha256: Mapping[str, str] | str | None = None,
    max_stores: int | None = None, max_items: int | None = None, max_days: int | None = None,
) -> MultiStorePanel:
    """Load M5 Forecasting CSVs strictly causally (license_tier='benchmark_only')."""
    root = resolve_data_dir("m5", data_dir, M5_ENV_VAR)
    paths, digest = verify_and_digest_files(
        root, M5_FILES, "sales_train_validation.csv", expected_sha256
    )
    sales_df = pd.read_csv(paths["sales_train_validation.csv"])
    req_meta = {"item_id", "cat_id", "store_id", "state_id"}
    if not req_meta.issubset(sales_df.columns):
        raise ValueError(f"sales_train_validation.csv missing columns: {req_meta}")
    day_cols = _sort_day_cols(list(sales_df.columns))[:max_days]
    for col in ("store_id", "item_id", "cat_id", "state_id"):
        sales_df[col] = sales_df[col].astype(str)
    store_ids = sorted(sales_df["store_id"].unique().tolist())[:max_stores]
    item_ids = sorted(sales_df["item_id"].unique().tolist())[:max_items]
    sales_df = sales_df[
        sales_df["store_id"].isin(store_ids) & sales_df["item_id"].isin(item_ids)
    ].reset_index(drop=True)
    if sales_df.empty:
        raise ValueError("sales_train_validation.csv has no rows after filtering")
    cal_df = pd.read_csv(paths["calendar.csv"])
    if not {"d", "date", "wm_yr_wk"}.issubset(cal_df.columns):
        raise ValueError("calendar.csv must include d, date, wm_yr_wk")
    cal_idx = cal_df.set_index(cal_df["d"].astype(str).str.strip())
    if not set(day_cols).issubset(cal_idx.index):
        raise ValueError("calendar.csv missing one or more d_<n> rows")
    cal_aligned = cal_idx.loc[day_cols].reset_index(drop=True)
    dates = cal_aligned["date"].astype(str).str[:10].tolist()
    if dates != sorted(dates):
        raise ValueError("calendar.csv dates are not monotonically non-decreasing for d_<n>")
    s_map = {s: idx for idx, s in enumerate(store_ids)}
    i_map = {i: idx for idx, i in enumerate(item_ids)}
    n_s, n_i, n_t = len(store_ids), len(item_ids), len(day_cols)
    sales = np.zeros((n_s, n_i, n_t), dtype=np.float64)
    vals = sales_df[day_cols].to_numpy(dtype=np.float64)
    if not np.all(np.isfinite(vals)) or bool((vals < 0.0).any()):
        raise ValueError("sales_train_validation.csv sales must be finite and non-negative")
    cat_by_item: dict[str, str] = {}
    state_by_store: dict[str, str] = {}
    for row_idx in range(len(sales_df)):
        sid, iid = str(sales_df.at[row_idx, "store_id"]), str(sales_df.at[row_idx, "item_id"])
        sales[s_map[sid], i_map[iid], :] = vals[row_idx]
        cat_by_item[iid] = str(sales_df.at[row_idx, "cat_id"])
        state_by_store[sid] = str(sales_df.at[row_idx, "state_id"])
    price_df = pd.read_csv(paths["sell_prices.csv"])
    if not {"store_id", "item_id", "wm_yr_wk", "sell_price"}.issubset(price_df.columns):
        raise ValueError("sell_prices.csv must include store_id, item_id, wm_yr_wk, sell_price")
    price_df["store_id"] = price_df["store_id"].astype(str)
    price_df["item_id"] = price_df["item_id"].astype(str)
    price_df["wm_yr_wk"] = price_df["wm_yr_wk"].astype(int)
    wk_days: dict[int, list[int]] = {}
    for t_idx, wk in enumerate(cal_aligned["wm_yr_wk"].astype(int).tolist()):
        wk_days.setdefault(wk, []).append(t_idx)
    price_sub = price_df[
        price_df["store_id"].isin(s_map)
        & price_df["item_id"].isin(i_map)
        & price_df["wm_yr_wk"].isin(wk_days)
    ]
    price = np.full((n_s, n_i, n_t), np.nan, dtype=np.float64)
    for rec in price_sub.itertuples(index=False):
        sp = float(rec.sell_price)
        if np.isfinite(sp) and sp >= 0.0:
            price[s_map[str(rec.store_id)], i_map[str(rec.item_id)],
                  wk_days[int(rec.wm_yr_wk)]] = sp
    for t_idx in range(1, n_t):  # Causal forward-fill only (never backfill from future weeks).
        miss = ~np.isfinite(price[:, :, t_idx])
        price[:, :, t_idx][miss] = price[:, :, t_idx - 1][miss]
    categories = tuple(cat_by_item[iid] for iid in item_ids)
    # Proxy only: M5 publishes cat_id (FOODS/HOBBIES/HOUSEHOLD), not SKU shelf life.
    perishable = np.array([c.upper() == "FOODS" for c in categories], dtype=np.bool_)
    holiday = _build_m5_holidays(cal_aligned, [state_by_store[sid] for sid in store_ids])
    return MultiStorePanel(
        sales=sales, promo=_causal_promo_proxy(price), holiday=holiday, price=price,
        perishable=perishable, stockout_flag=None, store_ids=tuple(store_ids),
        item_ids=tuple(item_ids), categories=categories, dates=tuple(dates),
        is_synthetic=False, license_tier="benchmark_only", source_sha256=digest,
    )


def make_synthetic_m5(
    n_stores: int = 3, n_items: int = 6, n_days: int = 45, *, seed: int = 20261231
) -> MultiStorePanel:
    """Deterministic tiny M5-shaped panel (with weekly prices & SNAP flags) for tests only."""
    rng = np.random.default_rng(seed)
    dates = tuple(pd.date_range("2024-01-01", periods=n_days, freq="D").strftime("%Y-%m-%d"))
    cats = tuple(("FOODS", "HOUSEHOLD", "HOBBIES")[i % 3] for i in range(n_items))
    perishable = np.array([c == "FOODS" for c in cats], dtype=np.bool_)
    price = np.empty((n_stores, n_items, n_days), dtype=np.float64)
    base_p = 2.5 + 1.5 * np.arange(n_items, dtype=np.float64)
    for t in range(n_days):
        price[:, :, t] = base_p[None, :] * (0.85 if (t // 7) % 3 == 2 else 1.0)
    promo = _causal_promo_proxy(price)
    holiday = np.zeros((n_stores, n_days), dtype=np.bool_)
    holiday[:, 0::15] = True
    for s in range(n_stores):
        holiday[s, (s + 1) % 7::7] = True
    base_d = (
        3.0 + 1.5 * np.arange(n_items)[None, :, None] + 0.8 * np.arange(n_stores)[:, None, None]
    )
    lam: Any = np.maximum(
        0.5, base_d * np.where(promo, 1.35, 1.0) * np.where(holiday[:, None, :], 1.25, 1.0)
    )
    return MultiStorePanel(
        sales=rng.poisson(lam).astype(np.float64), promo=promo, holiday=holiday, price=price,
        perishable=perishable, stockout_flag=None,
        store_ids=tuple(f"CA_{s + 1}" for s in range(n_stores)),
        item_ids=tuple(f"{cats[i]}_1_{i + 1:03d}" for i in range(n_items)),
        categories=cats, dates=dates, is_synthetic=True,
        license_tier="synthetic", source_sha256="synthetic",
    )


def eval_global_signal_gbdt(
    panel: MultiStorePanel, *, train_days: int, use_exogenous: bool = True, seed: int = 20261231
) -> dict[str, Any]:
    """Optional LightGBM 1-step global probe with strict causal slicing & exo ablation."""
    import lightgbm as lgb

    n_s, n_i, n_t = panel.sales.shape
    if not (1 <= train_days < n_t):
        raise ValueError(f"train_days must satisfy 1 <= train_days < {n_t}, got {train_days}")
    hol = np.broadcast_to(panel.holiday, (n_s, n_t)) if panel.holiday.ndim == 1 else panel.holiday
    dow = np.array([pd.Timestamp(d).dayofweek for d in panel.dates], dtype=np.float64)
    sg, ig = np.meshgrid(np.arange(n_s, dtype=float), np.arange(n_i, dtype=float), indexing="ij")
    pf = np.broadcast_to(panel.perishable[None, :], (n_s, n_i)).astype(float).ravel()
    wi = np.where(panel.perishable, FAVORITA_PERISHABLE_WEIGHT, 1.0)[None, :]
    w_flat = np.broadcast_to(wi, (n_s, n_i)).ravel()
    xs, ys, ts, ws = [], [], [], []
    for t in range(1, n_t):
        l7 = panel.sales[:, :, t - 7] if t >= 7 else np.full((n_s, n_i), np.nan)
        cols = [
            panel.sales[:, :, t - 1].ravel(), l7.ravel(),
            panel.sales[:, :, max(0, t - 7):t].mean(axis=2).ravel(),
            np.full(n_s * n_i, dow[t]), sg.ravel(), ig.ravel(), pf,
        ]
        if use_exogenous:
            cols.extend([
                panel.promo[:, :, t].astype(float).ravel(),
                np.broadcast_to(hol[:, None, t], (n_s, n_i)).astype(float).ravel(),
                panel.price[:, :, t - 1].ravel(),
            ])
        xs.append(np.column_stack(cols))
        ys.append(panel.sales[:, :, t].ravel())
        ts.append(np.full(n_s * n_i, t, dtype=np.int64))
        ws.append(w_flat)
    x_all, y_all = np.vstack(xs), np.concatenate(ys)
    t_all, w_all = np.concatenate(ts), np.concatenate(ws)
    tr, te = t_all < train_days, t_all >= train_days
    params = {"objective": "regression", "learning_rate": 0.08, "num_leaves": 15,
              "seed": seed, "n_jobs": 1, "verbose": -1}
    booster = lgb.train(params, lgb.Dataset(x_all[tr], label=y_all[tr]), num_boost_round=40)
    preds = np.maximum(0.0, np.asarray(booster.predict(x_all[te]), dtype=np.float64))
    y_te, w_te = y_all[te], w_all[te]
    log_err = np.log1p(preds) - np.log1p(y_te)
    return {
        "backend": "lightgbm", "use_exogenous": use_exogenous,
        "train_days": train_days, "test_days": n_t - train_days,
        "mae": float(np.mean(np.abs(preds - y_te))),
        "rmse": float(np.sqrt(np.mean((preds - y_te) ** 2))),
        "nwrmsle": float(np.sqrt(np.sum(w_te * log_err * log_err) / np.sum(w_te))),
    }


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Validate local M5 Forecasting directory.")
    p.add_argument("--data-dir", type=Path, default=None)
    p.add_argument("--expected-sha256", type=str, default=None)
    args = p.parse_args(argv)
    try:
        panel = load_m5(args.data_dir, expected_sha256=args.expected_sha256)
    except DatasetSkippedError as exc:
        print(str(exc))
        return 3
    print(f"LOADED m5: shape={panel.sales.shape} sha256={panel.source_sha256[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
