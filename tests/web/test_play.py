"""Play's engine side (truth session 8, stage D): what the visitor decides, and that it is exact.

The strongest check: a visitor who enters exactly the rule's orders at every decision gets exactly
the rule's store, so the replayed visitor store adds nothing of its own. And SYNAPSE's advice from
the snapshot of its state equals the advice of a fresh copy that watched the visitor's store from
its first hour.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pytest

from synapse_kernel.release import seeds
from synapse_web import play

SEED = seeds.explore_seed(70)


def _canonical(message: object) -> str:
    """A message to the worker in the repository's canonical JSON. NaN and infinity stay allowed:
    the tests send them on purpose, to be refused."""
    return json.dumps(message, sort_keys=True, separators=(",", ":"))


class _Log:
    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.orders: list[np.ndarray[Any, Any]] = []
        self.observations: list[Any] = []

    def start(self, replicates: int) -> None:
        self.inner.start(replicates)

    def decide(self, obs: Any) -> Any:
        out = np.asarray(self.inner.decide(obs)).copy()
        self.orders.append(out)
        self.observations.append(obs)
        return out


def test_six_featured_products_two_per_supplier() -> None:
    from synapse_kernel.release.world import load_release_world

    world = load_release_world()
    featured = play.featured_items(world)
    assert len(featured) == 6
    by_supplier = {
        s.name: [i for i in featured if world.items[i].supplier == s.name] for s in world.suppliers
    }
    assert all(len(items) == 2 for items in by_supplier.values())
    assert featured == play.featured_items(world)


def test_a_day_asks_the_four_decisions_whose_orders_land_that_day() -> None:
    game = play.Game(SEED, 1, advice=False)
    hours = [hour for _n, hour, _j in game.decisions]
    assert hours == [137, 142, 146, 155]  # the evening before: 17:00, 22:00; then 02:00, 11:00
    for _n, hour, j in game.decisions:
        lands = hour + game.world.suppliers[j].lead_time_hours
        assert game.start_hour <= lands < game.horizon
    assert len(play.Game(SEED, 7, advice=False).decisions) == 28


def test_entering_the_rules_orders_gives_the_rules_store_exactly() -> None:
    game = play.Game(SEED, 1, advice=False)
    log = _Log(game.make_rule())
    game._run(log)
    state = game.state()
    for number, _hour, _j in game.decisions:
        assert state["done"] is False
        deciding = {p["item"] for p in state["products"]}
        state = game.submit({i: int(log.orders[number][0, i]) for i in deciding})
    assert state["done"] is True
    results = game.results()
    assert results["stores"]["you"] == results["stores"]["rule"]


def test_the_advice_from_the_snapshot_is_a_fresh_watchers_advice() -> None:
    game = play.Game(SEED, 1, advice=True)
    state = game.state()
    advice_seen = []
    for _ in game.decisions:
        products = state["products"]
        advice_seen.append({p["item"]: p["advice"] for p in products})
        state = game.submit({p["item"]: 3 for p in products})
    # A fresh SYNAPSE that watches the visitor's whole store from hour 0, no snapshot.
    visitor = play._VisitorStore(
        game.make_rule(), game.player_index, game.recorded, None, game.decisions[0][0]
    )
    log = _Log(visitor)
    game._run(log)
    fresh = game.make_synapse()
    fresh.start(1)
    replayed = []
    for n, obs in enumerate(log.observations):
        out = np.asarray(fresh.decide(obs))
        if n in game.player_index:
            replayed.append({i: int(out[0, i]) for i in advice_seen[game.player_index[n]]})
    assert replayed == advice_seen


def test_the_visitors_orders_are_checked() -> None:
    game = play.Game(SEED, 1, advice=False)
    state = game.state()
    item = state["products"][0]["item"]
    elsewhere = next(i for i in game.featured if i not in {p["item"] for p in state["products"]})
    with pytest.raises(ValueError, match="does not take orders now"):
        game.submit({elsewhere: 1})
    for bad in (-1, 10_001, 2.5):
        with pytest.raises(ValueError, match="whole number"):
            game.submit({item: bad})
    with pytest.raises(ValueError, match="decisions remain"):
        game.results()


def test_the_worker_entry_point_speaks_canonical_json() -> None:
    first = json.loads(
        play.handle("new", _canonical({"seed": str(SEED), "days": 1, "advice": True}))
    )
    assert first["done"] is False and first["number"] == 1 and first["of"] == 4
    assert all(p["advice"] is not None for p in first["products"])
    with pytest.raises(ValueError, match="unknown action"):
        play.handle("peek", "{}")


def test_the_worker_entry_point_refuses_a_quantity_it_would_otherwise_truncate() -> None:
    """A quantity reaches the check as the page sent it: 2.5 is refused, never recorded as 2.

    CodeRabbit on #166: ``handle`` once converted each quantity with ``int()`` before ``submit``
    checked it, so 2.5 became 2 and true became 1 on the worker's path. A refused submission
    records nothing: the next whole quantity is still the first decision's.
    """
    first = json.loads(
        play.handle("new", _canonical({"seed": str(SEED), "days": 1, "advice": False}))
    )
    item = str(first["products"][0]["item"])
    for bad in (2.5, True, "3", None, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="whole number"):
            play.handle("submit", _canonical({"quantities": {item: bad}}))
    after = json.loads(play.handle("submit", _canonical({"quantities": {item: 3}})))
    assert after["number"] == 2


def test_without_advice_no_suggestion_is_given() -> None:
    """P36: the arm the coin chose holds for the whole game; with advice off, none is computed."""
    game = play.Game(SEED, 1, advice=False)
    state = game.state()
    while not state["done"]:
        assert all(product["advice"] is None for product in state["products"])
        state = game.submit({product["item"]: 2 for product in state["products"]})
    assert game.results()["advice_shown"] is False
