"""Session-8 instrument: how much of the real day-to-day variation in demand can be foreseen?

Run:  python docs/truth/instruments/foresight.py <train.parquet> <share of stores> <seed> [own]

`<train.parquet>` is FreshRetailNet-50K's training file (Dingdong-Inc, CC BY 4.0). `own` leaves out
every other store's sales. Exploratory: it tests no claim and changes nothing sealed.

The sealed release world (session 5) draws every day's demand level independently, so nothing can
foresee it. Its fit removed only each series' weekday mean from FreshRetailNet-50K, and never read
the promotion, holiday, activity or weather columns. This exploratory look measures what share of
that "unforeseeable" variance a causal forecast removes, out of sample.

Excess variance = E[((x - f) / L)^2 - x / L^2]: the squared error beyond Poisson counting noise,
relative to the series' level L. The static forecast is given the series' own 90-day mean (an
unfair advantage: it includes the test days) and a pooled weekday profile. Only fully in-stock
days (06:00 to 22:00) are scored or learned from, so a stock-out never reads as low demand.
"""

from __future__ import annotations

import sys
import time

import lightgbm as lgb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

DAYS, FIRST, SPLIT = 90, 28, 62
COLS = [
    "store_id",
    "product_id",
    "first_category_id",
    "dt",
    "sale_amount",
    "stock_hour6_22_cnt",
    "discount",
    "holiday_flag",
    "activity_flag",
    "precpt",
    "avg_temperature",
]


def cube(path: str, frac: float, seed: int) -> dict[str, np.ndarray]:
    """Every column as a (series, day) matrix, for a random share of the stores."""
    df = pq.read_table(path, columns=COLS).to_pandas(self_destruct=True)
    stores = np.sort(df.store_id.unique())
    keep = np.random.default_rng(seed).choice(stores, int(len(stores) * frac), replace=False)
    df = df[df.store_id.isin(keep)].sort_values(["store_id", "product_id", "dt"], kind="stable")
    n = len(df) // DAYS
    assert len(df) == n * DAYS
    keys = df[["store_id", "product_id"]].to_numpy().reshape(n, DAYS, 2)
    assert (keys == keys[:, :1]).all(), "a series does not have its 90 days"
    out = {c: df[c].to_numpy().reshape(n, DAYS) for c in COLS if c != "dt"}
    out["dow"] = pd.to_datetime(df["dt"].iloc[:DAYS]).dt.dayofweek.to_numpy()
    return out


def trailing(values: np.ndarray, ok: np.ndarray, span: int, gap: int) -> np.ndarray:
    """For each day t, the mean over in-stock days t-gap-span+1 .. t-gap (NaN if none)."""
    v = np.where(ok, values, 0.0).cumsum(axis=1)
    c = ok.cumsum(axis=1).astype(float)
    pad = np.zeros((len(values), 1))
    v, c = np.hstack([pad, v]), np.hstack([pad, c])
    hi = np.clip(np.arange(DAYS) - gap + 1, 0, DAYS)
    lo = np.clip(hi - span, 0, DAYS)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (v[:, hi] - v[:, lo]) / (c[:, hi] - c[:, lo])


def lagged(a: np.ndarray, k: int) -> np.ndarray:
    return np.hstack([np.full((len(a), k), np.nan), a[:, :-k]])


def group_mean(a: np.ndarray, group: np.ndarray) -> np.ndarray:
    """Each day's mean of ``a`` over the series sharing ``group``, NaN ignored, given back."""
    g = pd.factorize(group)[0]
    ok = ~np.isnan(a)
    top = np.zeros((g.max() + 1, DAYS))
    num = top.copy()
    np.add.at(top, g, np.where(ok, a, 0.0))
    np.add.at(num, g, ok)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (top / num)[g]


def main() -> None:
    start = time.time()
    d = cube(sys.argv[1], float(sys.argv[2]), int(sys.argv[3]))
    x = np.round(d["sale_amount"] / 0.1)
    ok = d["stock_hour6_22_cnt"] == 0
    cat, dow = d["first_category_id"][:, 0], d["dow"]
    n = len(x)
    mean90 = np.where(ok, x, 0).sum(1) / np.maximum(ok.sum(1), 1)
    # A pooled weekday profile per category, from the days before the split only.
    prof = np.ones((n, 7))
    rel = np.where(ok[:, :SPLIT], x[:, :SPLIT] / np.maximum(mean90, 1e-9)[:, None], np.nan)
    good = mean90 >= 1.0
    for c in np.unique(cat):
        rows = (cat == c) & good
        if rows.sum() < 200:
            rows = good
        week = np.array([np.nanmean(rel[rows][:, dow[:SPLIT] == w]) for w in range(7)])
        prof[cat == c] = week / week.mean()
    w = prof[:, dow]
    use = good & (ok.sum(1) >= 20)
    print(f"{n} series in {len(np.unique(d['store_id']))} stores, {use.sum()} scored; {time.time() - start:.0f} s")

    test = (np.arange(DAYS) >= SPLIT)[None, :] & ok & use[:, None]
    fit = ((np.arange(DAYS) >= FIRST) & (np.arange(DAYS) < SPLIT))[None, :] & ok & use[:, None]
    ref = mean90[:, None]
    store = d["store_id"][:, 0]

    def excess(f: np.ndarray, mask: np.ndarray) -> tuple[float, np.ndarray]:
        e = ((x - f) / ref) ** 2 - x / ref**2
        per = np.array([[e[store == s][mask[store == s]].sum(), mask[store == s].sum()] for s in np.unique(store)])
        return per[:, 0].sum() / per[:, 1].sum(), per

    static = ref * w
    base, base_per = excess(static, test)
    print(f"static forecast, given the series' own 90-day mean: excess variance {base:.4f} (the fit's 0.0895)")
    for gap in (1, 2):
        l28 = trailing(x / w, ok, 28, gap)
        l28 = np.where(np.isnan(l28) | (l28 <= 0), np.nan, l28)
        yday = np.where(ok, x / w, np.nan) / lagged(l28, 1) if gap == 1 else np.where(ok, x / w, np.nan) / l28
        disc = d["discount"].astype(float)
        dm = trailing(disc, np.ones_like(ok), 28, gap)
        hist = {
            "log_level": np.log(l28),
            **{f"r{k}": lagged(yday, k) for k in (gap, gap + 1, gap + 2, 7, 14)},
            **{f"m{s}": trailing(x / w, ok, s, gap) / l28 for s in (3, 7, 14)},
            "store_day": lagged(group_mean(yday, store), gap),
            "product_day": lagged(group_mean(yday, d["product_id"][:, 0]), gap),
            "category_day": lagged(group_mean(yday, cat), gap),
            "sold_out_recently": trailing((~ok).astype(float), np.ones_like(ok), 7, gap),
            "dow": np.broadcast_to(dow, x.shape).astype(float),
            "category": np.broadcast_to(cat[:, None], x.shape).astype(float),
        }
        if "own" in sys.argv:  # what one independent shop knows: no other store's sales
            hist.pop("product_day"), hist.pop("category_day")
        plan = {
            "discount": disc,
            "discount_change": disc / np.maximum(dm, 1e-6),
            "discount_step": disc - lagged(disc, 1),
            "holiday": d["holiday_flag"].astype(float),
            "activity": d["activity_flag"].astype(float),
        }
        sky = {
            "rain": d["precpt"].astype(float),
            "temperature": d["avg_temperature"].astype(float),
            "warmer": d["avg_temperature"] - lagged(d["avg_temperature"].astype(float), 7),
        }
        naive, _ = excess(np.where(np.isnan(l28), static, l28 * w), test)
        print(f"-- {gap} day(s) ahead. 28-day average x weekday: excess {naive:.4f}")
        for name, feats in (("history", hist), ("+ promotions, holidays", {**hist, **plan}), ("+ weather (as it turned out)", {**hist, **plan, **sky}))[: 2 if "own" in sys.argv else 3]:
            stack = np.stack(list(feats.values()), axis=-1)
            y = x / (l28 * w)
            can = ~np.isnan(l28)
            a, b = fit & can & (np.arange(DAYS) < 55)[None, :], fit & can & (np.arange(DAYS) >= 55)[None, :]
            weight = 1.0 / (1.0 / np.maximum(ref * w, 0.3) + 0.09)
            weight = np.broadcast_to(weight, x.shape)
            train = lgb.Dataset(stack[a], y[a], weight=weight[a], free_raw_data=True)
            valid = lgb.Dataset(stack[b], y[b], weight=weight[b], reference=train)
            model = lgb.train(
                {"objective": "poisson", "learning_rate": 0.06, "num_leaves": 63, "min_data_in_leaf": 200, "verbosity": -1, "num_threads": 6, "seed": 1, "deterministic": True},
                train, 600, valid_sets=[valid], callbacks=[lgb.early_stopping(40, verbose=False)],
            )
            f = static.copy()
            f[test & can] = model.predict(stack[test & can]) * (l28 * w)[test & can]
            got, per = excess(f, test)
            rng = np.random.default_rng(7)
            draws = []
            for _ in range(400):
                i = rng.integers(0, len(per), len(per))
                draws.append(1 - (per[i, 0].sum() / per[i, 1].sum()) / (base_per[i, 0].sum() / base_per[i, 1].sum()))
            lo, hi = np.percentile(draws, [2.5, 97.5])
            wape = np.abs(x - f)[test].sum() / x[test].sum()
            wape0 = np.abs(x - static)[test].sum() / x[test].sum()
            top = sorted(zip(model.feature_importance("gain"), feats, strict=True), reverse=True)[:5]
            print(f"   {name:31s} excess {got:.4f}: foresees {1 - got / base:5.1%} ({lo:.1%} to {hi:.1%}) of the day-to-day variance; WAPE {wape:.3f} against {wape0:.3f}; leads: {', '.join(k for _, k in top)}  [{time.time() - start:.0f} s]", flush=True)


if __name__ == "__main__":
    main()
