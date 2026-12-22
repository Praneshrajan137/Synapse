"""Session-8 instrument: what foresight, and SYNAPSE's own tuned rule, are worth on the sealed world.

Run from the repository's root:
    python docs/truth/instruments/foresight_value.py . <seeds> <first k, 1000 or more>

Exploratory: it tests no claim.

Development seeds only (k 1000 on, a range no fit uses); the frozen kernel is read, never changed.
Two questions, in money per store-day on a store selling about 3,823 a day:

1. Partial foresight. The tuned rule plans against a calibrated forecast of each day's level that
   explains a share f of its variance (f = 0.40 and 0.47 are what a simple model foresees in the
   real data, two days and one day ahead). Its safety factors stay as tuned without a forecast, so
   the gain is a lower bound for a rule tuned with it.
2. Ordinary practice. The same order-up-to rule with one safety factor for the whole store: with
   the full weekday and hourly profile, and with nothing but each item's average daily sales. The
   best factor is picked on the scored seeds themselves, which favours practice.
"""

from __future__ import annotations

import dataclasses
import math
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
from scripts.challengers.instruments import Clairvoyant  # noqa: E402
from synapse_kernel.release import seeds  # noqa: E402
from synapse_kernel.release.engine import run  # noqa: E402
from synapse_kernel.release.harness import scenarios  # noqa: E402
from synapse_kernel.release.incumbent import Incumbent, load_incumbent_tables  # noqa: E402
from synapse_kernel.release.objective import fill_rate, replicate_costs  # noqa: E402
from synapse_kernel.release.world import HOURS_PER_DAY, load_release_world  # noqa: E402

VARIANCE = 0.08954726436392868  # the fit's day-level variance
REVENUE = 3822.968


class Forecast(Clairvoyant):
    """The rule planning against a calibrated forecast that explains ``share`` of the variance."""

    def __init__(self, world, tables, batch, share: float, seed: int) -> None:
        super().__init__(world, tables, batch, False)
        rng = np.random.default_rng(seed)
        a, days = 1.0 / VARIANCE, world.horizon_hours // HOURS_PER_DAY
        k = a * share / (1.0 - share)
        truth, told = [], []
        for r, full in enumerate(self.true_abs):
            shaped = self.tables_abs[: days * HOURS_PER_DAY].reshape(days, HOURS_PER_DAY, -1).sum(1)
            z = full[: days * HOURS_PER_DAY].reshape(days, HOURS_PER_DAY, -1).sum(1) / shaped
            hat = (a + rng.poisson(k * z)) / (a + k)
            plan = self.tables_abs.copy()
            plan[: days * HOURS_PER_DAY] *= np.repeat(hat, HOURS_PER_DAY, axis=0)
            self.true_abs[r] = plan
            truth.append(z.ravel()), told.append(hat.ravel())
        z, h = np.concatenate(truth), np.concatenate(told)
        self.explained = 1.0 - ((z - h) ** 2).mean() / z.var()
        self.slope = float(np.polyfit(h, z, 1)[0])


def main() -> None:
    n, first = int(sys.argv[2]), int(sys.argv[3])
    start = time.time()
    world, tables = load_release_world(), load_incumbent_tables()
    ks = seeds.explore_seeds(range(first, first + n))
    for cell, name in (("N", "I2-N"), ("L", "I2-L")):
        batch = scenarios(world, cell, ks)
        base = run(world, batch, Incumbent(world, tables[name]))
        cost0 = np.array(replicate_costs(world, base))

        def line(label: str, policy: object, note: str = "") -> float:
            out = run(world, batch, policy)
            diff = np.array(replicate_costs(world, out)) - cost0
            mean, se = diff.mean(), diff.std(ddof=1) / math.sqrt(n)
            print(f"  {label:46s} {cost0.mean() + mean:7.1f}  {mean:+7.1f} ({se:.1f})  {mean / cost0.mean():+6.1%} of cost, {mean / REVENUE:+.2%} of sales; fill {np.mean(fill_rate(out)):.3f} {note}", flush=True)
            return float(mean)

        print(f"cell {cell}: {name}, {n} seeds; its cost {cost0.mean():.1f} a store-day = {cost0.mean() / REVENUE:.2%} of sales, fill {np.mean(fill_rate(base)):.3f}")
        for share in (0.40, 0.47):
            policy = Forecast(world, tables[name], batch, share, 5)
            line(f"tuned rule + forecast, f = {share:.2f}", policy, f"[check: explains {policy.explained:.2f}, slope {policy.slope:.2f}]")
        line("tuned rule told every day's level", Clairvoyant(world, tables[name], batch, False))
        t1 = tables[name.replace("I2", "I1")]
        flat = np.broadcast_to(t1.mean_table.mean(axis=0), t1.mean_table.shape).copy()
        for label, mean_table in (("one factor, weekday and hourly profile", t1.mean_table), ("one factor, average daily sales only", flat)):
            best = None
            for c in (0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
                t = dataclasses.replace(t1, factors=np.full_like(t1.factors, c), mean_table=mean_table)
                cost = float(np.mean(replicate_costs(world, run(world, batch, Incumbent(world, t)))))
                best = min(best or (cost, c), (cost, c))
            t = dataclasses.replace(t1, factors=np.full_like(t1.factors, best[1]), mean_table=mean_table)
            line(f"practice: {label}", Incumbent(world, t), f"[best factor {best[1]}]")
        print(f"  [{time.time() - start:.0f} s]", flush=True)


if __name__ == "__main__":
    main()
