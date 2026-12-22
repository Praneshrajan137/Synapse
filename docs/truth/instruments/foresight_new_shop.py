"""Session-8 instrument: can a shop's own file give the foresight, or must a model come with the tool?

Run:  python docs/truth/instruments/foresight_new_shop.py <train.parquet> <share of stores> <seed>

Exploratory. Same real data, scoring and features as foresight.py's "own" run (nothing from any
other store), and the same split: learn on days 28 to 61, score days 62 to 89. Two thirds of the
sampled stores teach; the last third are shops the model has never seen. For those shops:

  a. a model learned on the teaching stores, applied to a shop it never saw;
  b. a model learned from that one shop's own records alone;
  c. a small regression learned from that one shop alone.
"""

from __future__ import annotations

import sys
import time
import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
from sklearn.linear_model import Ridge

sys.path.insert(0, str(Path(__file__).parent))
from foresight import DAYS, FIRST, SPLIT, cube, group_mean, lagged, trailing  # noqa: E402

warnings.filterwarnings("ignore")


def main() -> None:
    start = time.time()
    d = cube(sys.argv[1], float(sys.argv[2]), int(sys.argv[3]))
    x = np.round(d["sale_amount"] / 0.1)
    ok = d["stock_hour6_22_cnt"] == 0
    cat, dow, store = d["first_category_id"][:, 0], d["dow"], d["store_id"][:, 0]
    mean90 = np.where(ok, x, 0).sum(1) / np.maximum(ok.sum(1), 1)
    good = mean90 >= 1.0
    use = good & (ok.sum(1) >= 20)
    shops = np.random.default_rng(3).permutation(np.unique(store))
    new = np.isin(store, shops[: len(shops) // 3])
    # The weekday shape comes from the teaching stores only.
    prof = np.ones((len(x), 7))
    rel = np.where(ok[:, :SPLIT], x[:, :SPLIT] / np.maximum(mean90, 1e-9)[:, None], np.nan)
    for c in np.unique(cat):
        rows = (cat == c) & good & ~new
        rows = rows if rows.sum() >= 200 else good & ~new
        week = np.array([np.nanmean(rel[rows][:, dow[:SPLIT] == k]) for k in range(7)])
        prof[cat == c] = week / week.mean()
    w = prof[:, dow]
    day = np.arange(DAYS)[None, :]
    test = (day >= SPLIT) & ok & (use & new)[:, None]
    learn = (day >= FIRST) & (day < SPLIT) & ok & use[:, None]
    ref = mean90[:, None]
    static = ref * w
    names = np.unique(store[new & use])

    def score(f: np.ndarray) -> np.ndarray:
        e = ((x - f) / ref) ** 2 - x / ref**2
        return np.array([[e[store == s][test[store == s]].sum(), test[store == s].sum()] for s in names])

    base = score(static)
    print(f"{len(names)} shops never seen, {int((use & new).sum())} series; static {base[:, 0].sum() / base[:, 1].sum():.4f}  [{time.time() - start:.0f} s]")
    for gap in (1, 2):
        l28 = trailing(x / w, ok, 28, gap)
        l28 = np.where(np.isnan(l28) | (l28 <= 0), np.nan, l28)
        yday = np.where(ok, x / w, np.nan) / (lagged(l28, 1) if gap == 1 else l28)
        disc = d["discount"].astype(float)
        dm = trailing(disc, np.ones_like(ok), 28, gap)
        feats = {
            "log_level": np.log(l28),
            **{f"r{k}": lagged(yday, k) for k in (gap, gap + 1, gap + 2, 7, 14)},
            **{f"m{s}": trailing(x / w, ok, s, gap) / l28 for s in (3, 7, 14)},
            "store_day": lagged(group_mean(yday, store), gap),
            "sold_out": trailing((~ok).astype(float), np.ones_like(ok), 7, gap),
            "dow": np.broadcast_to(dow, x.shape).astype(float),
            "category": np.broadcast_to(cat[:, None], x.shape).astype(float),
            "discount": disc,
            "discount_change": disc / np.maximum(dm, 1e-6),
            "discount_step": disc - lagged(disc, 1),
            "holiday": d["holiday_flag"].astype(float),
            "activity": d["activity_flag"].astype(float),
        }
        stack = np.stack(list(feats.values()), axis=-1)
        few = np.stack([np.log(np.maximum(feats["discount_change"], 0.2)), feats["discount_step"], feats["holiday"], feats["activity"], np.nan_to_num(feats["m3"], nan=1) - 1, np.nan_to_num(feats["m7"], nan=1) - 1, np.nan_to_num(feats["store_day"], nan=1) - 1], axis=-1)
        few = np.nan_to_num(few)
        y, can = x / (l28 * w), ~np.isnan(l28)
        weight = np.broadcast_to(1.0 / (1.0 / np.maximum(ref * w, 0.3) + 0.09), x.shape)

        def grow(rows: np.ndarray, leaves: int, small: int) -> lgb.Booster:
            a, b = learn & can & rows[:, None] & (day < 55), learn & can & rows[:, None] & (day >= 55)
            train = lgb.Dataset(stack[a], y[a], weight=weight[a])
            valid = lgb.Dataset(stack[b], y[b], weight=weight[b], reference=train)
            params = {"objective": "poisson", "learning_rate": 0.06, "num_leaves": leaves, "min_data_in_leaf": small, "verbosity": -1, "num_threads": 6, "seed": 1, "deterministic": True}
            return lgb.train(params, train, 600, valid_sets=[valid], callbacks=[lgb.early_stopping(40, verbose=False)])

        mask = test & can
        elsewhere, alone, simple = static.copy(), static.copy(), static.copy()
        elsewhere[mask] = grow(~new, 63, 200).predict(stack[mask]) * (l28 * w)[mask]
        for s in names:
            here = store == s
            m = mask & here[:, None]
            alone[m] = grow(here, 8, 40).predict(stack[m]) * (l28 * w)[m]
            a = learn & can & here[:, None]
            fit = Ridge(alpha=5.0).fit(few[a], y[a] - 1, sample_weight=weight[a])
            simple[m] = np.clip(1 + fit.predict(few[m]), 0.05, 6) * (l28 * w)[m]
        rng = np.random.default_rng(7)
        for label, f in (("a. learned elsewhere", elsewhere), ("b. learned from this shop alone", alone), ("c. small regression, this shop alone", simple)):
            got = score(f)
            ratio = lambda i: 1 - (got[i, 0].sum() / got[i, 1].sum()) / (base[i, 0].sum() / base[i, 1].sum())  # noqa: E731, B023
            lo, hi = np.percentile([ratio(rng.integers(0, len(names), len(names))) for _ in range(400)], [2.5, 97.5])
            helped = np.mean([ratio(np.array([i])) > 0 for i in range(len(names))])
            wape = np.abs(x - f)[test].sum() / x[test].sum()
            print(f"  {gap} day(s) ahead, {label:38s} foresees {ratio(np.arange(len(names))):5.1%} ({lo:.1%} to {hi:.1%}); better than the static forecast in {helped:.0%} of shops; WAPE {wape:.3f}  [{time.time() - start:.0f} s]", flush=True)


if __name__ == "__main__":
    main()
