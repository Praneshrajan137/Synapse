"""Play: run the store yourself (truth session 8, stage D; PLAN 4.2).

The visitor orders a handful of featured products at each delivery cut-off, for one simulated day or
a week, on the same demand the strong rule and SYNAPSE face, and sees fill, waste and money side by
side. Everything runs in the visitor's browser; nothing is sent anywhere (the floor's B6).

How a game is built, every choice fixed here and in ``web/play/REPORTS.md`` before release:

* **The store** is cell N's frozen world at a seed the visitor's browser draws. The days played are
  the first measured days, after the world's own warm-up, which the rule runs.
* **The featured products** (:func:`featured_items`): for each supplier, its fastest seller and its
  middle seller by declared daily rate: six products, two per supplier. The other 294 follow the
  rule in the visitor's store, and only the six are scored.
* **The visitor's decisions** are exactly the cut-offs whose orders land inside the days played
  (an order placed at a cut-off lands one lead time later): for one day, the previous evening's two
  orders and that day's two hub orders. Every other decision in the visitor's store is the rule's.
* **SYNAPSE's advice**, shown or not by a coin flip the page makes before play, is what freeze C's
  composition orders for the featured products given the visitor's own store: a copy of it watches
  every observation of that store from its first hour (:func:`snapshot`).
* **The comparison**: the rule's own store and SYNAPSE's own store run the same scenario; for the
  six products, each store's units demanded, sold, lost and wasted over the days played, and its
  money: the sealed objective's per-item cost (PREREG-1 section 2) over those days.

The visitor's store is replayed from hour 0 at each decision, with the visitor's orders so far: the
engine is deterministic, so a replay is the same store, and nothing frozen is changed or paused. A
visitor who enters the rule's orders gets exactly the rule's store (``tests/web/test_play.py``).
"""

from __future__ import annotations

import contextlib
import copy
import dataclasses
import hashlib
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_contest.engine import Ledger, run_days
from synapse_kernel.release.scenario import arrival_hour

if TYPE_CHECKING:
    from collections.abc import Mapping

    from synapse_kernel.release.cells import Shock
    from synapse_kernel.release.engine import ReleasePolicy
    from synapse_kernel.release.observation import StoreObservation
    from synapse_kernel.release.world import ReleaseWorld

__all__ = ["DAYS_ALLOWED", "Game", "featured_items", "handle", "snapshot"]

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
DAYS_ALLOWED: Final[tuple[int, ...]] = (1, 7)
SUPPLIER_LABELS: Final[dict[str, str]] = {
    "fresh_morning": "the fresh supplier (one morning delivery)",
    "chilled_morning": "the chilled supplier (one morning delivery)",
    "hub_twice": "the hub (two deliveries a day)",
}
I64 = npt.NDArray[np.int64]
_HASH_TYPE: Final = type(hashlib.sha256())


def featured_items(world: ReleaseWorld) -> list[int]:
    """Two products per supplier: its fastest seller and its middle seller by declared rate."""
    out: list[int] = []
    for supplier in world.suppliers:
        mine = [i for i, item in enumerate(world.items) if item.supplier == supplier.name]
        ranked = sorted(mine, key=lambda i: (-world.items[i].rate_per_day, world.items[i].name))
        out.extend([ranked[0], ranked[len(ranked) // 2]])
    return sorted(set(out))


def snapshot(policy: Any) -> Any:
    """A deep copy of a policy's whole state, its running SHA-256 digests copied by their own
    ``copy()`` (``hashlib`` objects cannot be pickled, so ``copy.deepcopy`` alone refuses them)."""
    memo: dict[int, Any] = {}
    seen: set[int] = set()
    stack: list[Any] = [policy]
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, _HASH_TYPE):
            memo[id(item)] = item.copy()
        elif isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, list | tuple | set | frozenset):
            stack.extend(item)
        elif hasattr(item, "__dict__"):
            stack.extend(vars(item).values())
    return copy.deepcopy(policy, memo)


@dataclasses.dataclass(frozen=True)
class _Window:
    """A scenario cut to the days a game runs (the engine needs only these fields)."""

    demand: I64
    shelf_life: I64
    cell: str
    shock: Shock


class _Stop(Exception):  # noqa: N818 (control flow, not an error)
    def __init__(self, observation: StoreObservation, advice: I64 | None) -> None:
        super().__init__("a decision is the visitor's")
        self.observation = observation
        self.advice = advice


class _VisitorStore:
    """The visitor's store as a policy: the rule's orders, the visitor's for the featured products
    at the visitor's decisions, and a watching copy of SYNAPSE for the advice."""

    def __init__(
        self,
        rule: ReleasePolicy,
        player_index: dict[int, int],
        recorded: list[dict[int, int]],
        advisor: ReleasePolicy | None,
        first_player: int,
    ) -> None:
        self.rule = rule
        self.player_index = player_index
        self.recorded = recorded
        self.advisor = advisor
        self.first_player = first_player
        self.n = 0

    def start(self, replicates: int) -> None:
        self.rule.start(replicates)
        self.n = 0

    def decide(self, obs: StoreObservation) -> I64:
        n = self.n
        self.n += 1
        orders = np.asarray(self.rule.decide(obs), dtype=np.int64).copy()
        advice = None
        if self.advisor is not None and n >= self.first_player:
            advice = np.asarray(self.advisor.decide(obs), dtype=np.int64).copy()
        k = self.player_index.get(n)
        if k is None:
            return orders
        if k >= len(self.recorded):
            raise _Stop(obs, advice)
        for item, quantity in self.recorded[k].items():
            orders[0, item] = quantity
        return orders


class _Feed:
    """The rule's store, feeding each observation to a watching SYNAPSE, stopped before ``stop``."""

    def __init__(self, rule: ReleasePolicy, advisor: ReleasePolicy, stop: int) -> None:
        self.rule, self.advisor, self.stop, self.n = rule, advisor, stop, 0

    def start(self, replicates: int) -> None:
        self.rule.start(replicates)
        self.advisor.start(replicates)
        self.n = 0

    def decide(self, obs: StoreObservation) -> I64:
        if self.n == self.stop:
            raise _Stop(obs, None)
        self.n += 1
        self.advisor.decide(obs)
        return np.asarray(self.rule.decide(obs), dtype=np.int64)


class Game:
    """One game: the visitor's store, the rule's and SYNAPSE's, on one seed of cell N."""

    def __init__(self, seed: int, days: int, advice: bool, root: Path = ROOT) -> None:
        if days not in DAYS_ALLOWED:
            raise ValueError(f"a game lasts {DAYS_ALLOWED} days, not {days}")
        if not 0 <= seed < 1 << 63:
            raise ValueError("a game's seed is a 63-bit number")
        from synapse_kernel.release.incumbent import load_incumbent_tables
        from synapse_kernel.release.scenario import build_scenario
        from synapse_kernel.release.world import HOURS_PER_DAY, load_release_world

        self.seed, self.days, self.advice = seed, days, advice
        world, tables = load_release_world(), load_incumbent_tables()
        self._tables = tables
        self._params = json.loads(
            (root / "docs/truth/composition/params-W.json").read_text("utf-8")
        )
        report = json.loads((root / "docs/truth/world/incumbent-report.json").read_text("utf-8"))
        self._version = str(report["selection"]["N"]["selected"])
        self.world = world
        self.featured = featured_items(world)
        self.start_hour = world.measured_start_hour
        self.horizon = self.start_hour + days * HOURS_PER_DAY
        replicate = build_scenario(world, "N", seed)
        self.window = _Window(
            demand=replicate.demand[: self.horizon].copy(),
            shelf_life=replicate.shelf_life,
            cell="N",
            shock=replicate.shock,
        )
        self.decisions = self._schedule()
        self.player_index = {n: k for k, n in enumerate(n for n, _h, _j in self.decisions)}
        self.recorded: list[dict[int, int]] = []
        self.rule_ledger = self._run(self.make_rule())
        self.synapse_ledger = self._run(self.make_synapse())
        self._advisor: ReleasePolicy | None = None
        if advice:
            watcher = self.make_synapse()
            with contextlib.suppress(_Stop):
                self._run(_Feed(self.make_rule(), watcher, self.decisions[0][0]))
            self._advisor = watcher

    def make_rule(self) -> ReleasePolicy:
        """The strong rule: cell N's selected incumbent (freeze W)."""
        from synapse_kernel.release.incumbent import Incumbent

        return Incumbent(self.world, self._tables[self._version])

    def make_synapse(self) -> ReleasePolicy:
        """SYNAPSE: freeze C's composition with W's parameters."""
        from synapse_kernel.challengers.registry import build

        return build("synapse", self.world, self._tables, self._params)

    # -- the schedule ----------------------------------------------------------------------------

    def _schedule(self) -> list[tuple[int, int, int]]:
        """The visitor's decisions: (the engine's decision number, hour, supplier) for every
        cut-off whose order lands inside the days played."""
        from synapse_kernel.release.world import HOURS_PER_DAY

        cutoffs = {j: set(s.cutoff_hours) for j, s in enumerate(self.world.suppliers)}
        featured_suppliers = {
            j
            for j, s in enumerate(self.world.suppliers)
            if any(self.world.items[i].supplier == s.name for i in self.featured)
        }
        out: list[tuple[int, int, int]] = []
        n = 0
        for hour in range(self.horizon):
            deciding = [j for j, hours in cutoffs.items() if hour % HOURS_PER_DAY in hours]
            if not deciding:
                continue
            mine = [
                j
                for j in deciding
                if j in featured_suppliers
                and self.start_hour <= hour + self.world.suppliers[j].lead_time_hours < self.horizon
            ]
            if len(mine) > 1:
                raise ValueError("two featured suppliers share a cut-off hour: not supported")
            out.extend((n, hour, j) for j in mine)
            n += 1
        return out

    def _run(self, policy: Any) -> Ledger:
        def arrival(world: ReleaseWorld, window: _Window, supplier: int, placed: int) -> int:
            return arrival_hour(world, window.shock, supplier, placed)

        return run_days(self.world, [self.window], policy, self.horizon, self.start_hour, arrival)

    def _visitor(self) -> _VisitorStore:
        advisor = snapshot(self._advisor) if self._advisor is not None else None
        return _VisitorStore(
            self.make_rule(), self.player_index, self.recorded, advisor, self.decisions[0][0]
        )

    # -- the game --------------------------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        """The next decision the visitor makes, or ``{"done": True}`` once every one is made."""
        if len(self.recorded) == len(self.decisions):
            return {"done": True, "decisions": len(self.decisions)}
        try:
            self._run(self._visitor())
        except _Stop as stop:
            return self._describe(stop)
        raise RuntimeError("the visitor's store ran past a decision with no order")

    def _describe(self, stop: _Stop) -> dict[str, Any]:
        from synapse_kernel.release.world import HOURS_PER_DAY

        k = len(self.recorded)
        _n, hour, supplier = self.decisions[k]
        spec = self.world.suppliers[supplier]
        obs = stop.observation
        lands = hour + spec.lead_time_hours
        products = []
        for i in self.featured:
            if self.world.items[i].supplier != spec.name:
                continue
            on_hand = obs.on_hand[0, i]
            expiry = obs.hours_to_expiry[0, i]
            expiring = int(on_hand[(expiry >= 0) & (expiry <= spec.lead_time_hours)].sum())
            products.append(
                {
                    "item": i,
                    "label": self.label(i),
                    "on_hand": int(on_hand.sum()),
                    "expiring_before_delivery": expiring,
                    "on_order": int(obs.open_qty[0, i].sum()),
                    "sold_since_last_order": int(obs.sales[0, :, i].sum()),
                    "advice": None if stop.advice is None else int(stop.advice[0, i]),
                }
            )
        return {
            "done": False,
            "number": k + 1,
            "of": len(self.decisions),
            "day": (hour - self.start_hour) // HOURS_PER_DAY + 1,
            "hour": hour % HOURS_PER_DAY,
            "eve": hour < self.start_hour,
            "supplier": SUPPLIER_LABELS.get(spec.name, spec.name),
            "lands_day": (lands - self.start_hour) // HOURS_PER_DAY + 1,
            "lands_hour": lands % HOURS_PER_DAY,
            "products": products,
        }

    def label(self, item: int) -> str:
        spec = self.world.items[item]
        return (
            f"Product {self.featured.index(item) + 1} (sells about {spec.rate_per_day:.1f} a day, "
            f"keeps {spec.shelf_life_hours} hours)"
        )

    def submit(self, quantities: Mapping[int, object], number: int | None = None) -> dict[str, Any]:
        """Record the visitor's orders for decision ``number`` (counted from 1; the decision being
        made when omitted); return the next state.

        An order is recorded all or nothing, and it can be resent (CodeRabbit on #166). It stays
        recorded only once the next state is computed. And when the page resends the last order
        recorded, because its answer never arrived, the same orders get the current state again
        and record nothing. So a retry never records an order twice, and after the last decision a
        resend brings back the end, from which the page asks for the results again.

        Raises:
            ValueError: A decision that is neither the one being made nor the last one recorded;
                the last one resent with other orders; a product that is not deciding then; or a
                quantity that is not a whole number from 0 to 10,000.
        """
        made = len(self.recorded)
        if number is None:
            number = made + 1
        if made and number == made:
            if self._orders(made - 1, quantities) != self.recorded[-1]:
                raise ValueError(
                    f"order {number} is already in, with other quantities: it stands as first sent"
                )
            return self.state()
        if made == len(self.decisions):
            raise ValueError("every decision is made")
        if number != made + 1:
            raise ValueError(f"order {number} is not the one being made: order {made + 1} is")
        self.recorded.append(self._orders(made, quantities))
        computed = False
        try:
            state = self.state()
            computed = True
        finally:
            if not computed:
                self.recorded.pop()
        return state

    def _orders(self, k: int, quantities: Mapping[int, object]) -> dict[int, int]:
        """Decision ``k``'s orders (counted from 0), checked, with 0 for every product not named.

        Raises:
            ValueError: A product that is not deciding then, or a quantity that is not a whole
                number from 0 to 10,000.
        """
        supplier = self.world.suppliers[self.decisions[k][2]].name
        deciding = {i for i in self.featured if self.world.items[i].supplier == supplier}
        clean: dict[int, int] = {}
        for item, quantity in quantities.items():
            if int(item) not in deciding:
                raise ValueError(f"product {item} does not take orders now")
            # A quantity arrives as the page sent it (``handle`` passes it through unchanged), so a
            # bool, a string, None, NaN, infinity or a fraction is refused here, never truncated
            # (CodeRabbit on #166). The range is checked before ``float()``, which a huge int
            # would overflow.
            if (
                isinstance(quantity, bool)
                or not isinstance(quantity, (int, float))
                or not 0 <= quantity <= 10_000
                or not float(quantity).is_integer()
            ):
                raise ValueError("an order is a whole number of units from 0 to 10,000")
            clean[int(item)] = int(quantity)
        for item in deciding:
            clean.setdefault(item, 0)
        return clean

    def results(self) -> dict[str, Any]:
        """The six products' results in the visitor's store, the rule's and SYNAPSE's.

        Raises:
            ValueError: A decision still to make.
        """
        if len(self.recorded) != len(self.decisions):
            raise ValueError("decisions remain")
        stores = {
            "you": self._run(self._visitor()),
            "rule": self.rule_ledger,
            "synapse": self.synapse_ledger,
        }
        return {
            "featured": [{"item": i, "label": self.label(i)} for i in self.featured],
            "stores": {name: self._score(ledger) for name, ledger in stores.items()},
            "decisions": len(self.decisions),
            "days": self.days,
            "seed": str(self.seed),
            "advice_shown": self.advice,
            "orders": [{str(k): v for k, v in sorted(r.items())} for r in self.recorded],
        }

    def _score(self, ledger: Ledger) -> dict[str, Any]:
        from synapse_kernel.release.objective import PRIMARY

        weights = PRIMARY
        per_item: dict[str, Any] = {}
        for i in self.featured:
            totals = {
                f: int(ledger.days[f][0, :, i].sum())
                for f in ("demanded", "sold", "lost", "wasted")
            }
            held2 = float(ledger.days["holding2"][0, :, i].sum())
            price = self.world.items[i].price
            money = price * (
                weights.lost_sale * totals["lost"]
                + weights.waste * totals["wasted"]
                + weights.holding_per_h2 * held2
            )
            per_item[str(i)] = {**totals, "money": money}
        demanded = int(np.sum([v["demanded"] for v in per_item.values()], dtype=np.int64))
        sold = int(np.sum([v["sold"] for v in per_item.values()], dtype=np.int64))
        return {
            "items": per_item,
            "demanded": demanded,
            "sold": sold,
            "lost": int(np.sum([v["lost"] for v in per_item.values()], dtype=np.int64)),
            "wasted": int(np.sum([v["wasted"] for v in per_item.values()], dtype=np.int64)),
            "fill": sold / demanded if demanded else 0.0,
            "money": math.fsum(v["money"] for v in per_item.values()),
        }


#: The worker's one game (a page holds one game at a time).
_CURRENT: dict[str, Game] = {}


def handle(action: str, payload_json: str) -> str:
    """The worker's entry point: ``new`` (seed, days, advice), ``submit`` (number, quantities) or
    ``results``; the answer is canonical JSON.

    Raises:
        ValueError: An unknown action, an order that does not name its decision by number, or
            one the game refuses.
    """
    payload = json.loads(payload_json)
    if action == "new":
        # All or nothing: the game is installed only once its first decision is computed, so a
        # failed start leaves the game in place as it was, and the page's retry, which resends the
        # same start, begins the same game (CodeRabbit on #166).
        game = Game(int(payload["seed"]), int(payload["days"]), bool(payload["advice"]))
        out = game.state()
        _CURRENT["game"] = game
    elif action == "submit":
        # The number lets a resent order be told from a new one (Game.submit).
        number = payload.get("number")
        if isinstance(number, bool) or not isinstance(number, int):
            raise ValueError("an order names the decision it answers, by its number")
        quantities = {int(k): v for k, v in payload["quantities"].items()}
        out = _CURRENT["game"].submit(quantities, number)
    elif action == "results":
        out = _CURRENT["game"].results()
    else:
        raise ValueError(f"unknown action {action!r}")
    return json.dumps(out, sort_keys=True, separators=(",", ":"))
