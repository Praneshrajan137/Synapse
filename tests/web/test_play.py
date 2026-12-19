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
            play.handle("submit", _canonical({"number": 1, "quantities": {item: bad}}))
    after = json.loads(play.handle("submit", _canonical({"number": 1, "quantities": {item: 3}})))
    assert after["number"] == 2


def test_a_start_that_fails_installs_no_game(monkeypatch: pytest.MonkeyPatch) -> None:
    """A new game is installed all or nothing (CodeRabbit on #166).

    ``new`` installed the game, then computed its first decision. Had that raised, a half-made game
    stayed installed, and the next request acted on it. Now the game in place stays as it was.
    """
    previous = play.Game(SEED, 1, advice=False)
    monkeypatch.setitem(play._CURRENT, "game", previous)
    start = _canonical({"seed": str(SEED + 1), "days": 1, "advice": True})
    real = play.Game.state

    def broken(self: play.Game) -> dict[str, Any]:
        raise RuntimeError("planted: the first decision could not be computed")

    monkeypatch.setattr(play.Game, "state", broken)
    with pytest.raises(RuntimeError, match="planted"):
        play.handle("new", start)
    assert play._CURRENT["game"] is previous
    monkeypatch.setattr(play.Game, "state", real)
    first = json.loads(play.handle("new", start))
    assert first["number"] == 1
    assert play._CURRENT["game"] is not previous


def test_a_resent_start_begins_the_same_game() -> None:
    """The page's retry after a failed start resends the same start, so it must give the same game:
    the same first decision, byte for byte, and a game that has recorded nothing."""
    start = _canonical({"seed": str(SEED), "days": 1, "advice": True})
    first = play.handle("new", start)
    again = play.handle("new", start)
    assert again == first
    assert play._CURRENT["game"].recorded == []


def test_a_submission_that_fails_after_recording_leaves_the_game_as_it_was(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A submission is all or nothing, so a retry never records an order twice.

    CodeRabbit on #166: ``submit`` recorded the order, then computed the next decision. Had that
    raised, the order stayed recorded and the page's retry recorded it again, at the next decision.
    """
    game = play.Game(SEED, 1, advice=False)
    first = game.state()
    orders = {p["item"]: 2 for p in first["products"]}
    real = play.Game.state

    def broken(self: play.Game) -> dict[str, Any]:
        raise RuntimeError("planted: the next decision could not be computed")

    monkeypatch.setattr(play.Game, "state", broken)
    with pytest.raises(RuntimeError, match="planted"):
        game.submit(orders)
    assert game.recorded == []
    monkeypatch.setattr(play.Game, "state", real)
    after = game.submit(orders)
    assert after["number"] == 2 and len(game.recorded) == 1


def _new_game() -> dict[str, Any]:
    """A one-day game without advice, started through the worker's entry point as the page does."""
    message = _canonical({"seed": str(SEED), "days": 1, "advice": False})
    state: dict[str, Any] = json.loads(play.handle("new", message))
    return state


def _orders(state: dict[str, Any], quantity: int = 2) -> dict[str, int]:
    return {str(product["item"]): quantity for product in state["products"]}


def test_an_order_resent_after_its_answer_was_lost_is_answered_again_and_recorded_once() -> None:
    """The page resends an order whose answer never arrived (CodeRabbit on #166). The worker knows
    it by the decision's number: the same orders get the same answer, and nothing more is recorded.
    Other orders under that number, or another decision's number, are refused."""
    first = _new_game()
    sent = _canonical({"number": 1, "quantities": _orders(first)})
    answer = play.handle("submit", sent)
    second = json.loads(answer)
    assert second["number"] == 2
    assert play.handle("submit", sent) == answer
    with pytest.raises(ValueError, match="already in, with other quantities"):
        play.handle("submit", _canonical({"number": 1, "quantities": _orders(first, 3)}))
    for number in (0, 3):
        with pytest.raises(ValueError, match="not the one being made"):
            play.handle("submit", _canonical({"number": number, "quantities": _orders(second)}))
    # Recorded once: order 2 is still the one being made.
    after = play.handle("submit", _canonical({"number": 2, "quantities": _orders(second)}))
    assert json.loads(after)["number"] == 3


def test_the_last_order_resent_brings_back_the_end_so_the_results_can_be_asked_again() -> None:
    """When the results' answer is lost after the last order, the page resends that order: the
    worker answers with the end again, records nothing, and the results can be asked for again."""
    state = _new_game()
    sent = ""
    while not state["done"]:
        sent = _canonical({"number": state["number"], "quantities": _orders(state)})
        state = json.loads(play.handle("submit", sent))
    assert json.loads(play.handle("submit", sent)) == state
    assert json.loads(play.handle("results", "{}"))["advice_shown"] is False


def test_an_order_names_the_decision_it_answers() -> None:
    """Without the decision's number, a resent order could not be told from a new one."""
    first = _new_game()
    for number in (None, True, "1", 1.0):
        message: dict[str, Any] = {"quantities": _orders(first)}
        if number is not None:
            message["number"] = number
        with pytest.raises(ValueError, match="names the decision it answers"):
            play.handle("submit", _canonical(message))
    # Nothing was recorded: order 1 is still the one being made.
    answer = play.handle("submit", _canonical({"number": 1, "quantities": _orders(first)}))
    assert json.loads(answer)["number"] == 2


def test_without_advice_no_suggestion_is_given() -> None:
    """P36: the arm the coin chose holds for the whole game; with advice off, none is computed."""
    game = play.Game(SEED, 1, advice=False)
    state = game.state()
    while not state["done"]:
        assert all(product["advice"] is None for product in state["products"])
        state = game.submit({product["item"]: 2 for product in state["products"]})
    assert game.results()["advice_shown"] is False
