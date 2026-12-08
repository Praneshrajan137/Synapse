"""btc_check.py's bound on when a block existed (CodeRabbit's review of #142).

A block's header time does not bound when the block existed: its miner sets it, and consensus
bounds it only from below and against the accepting node's clock. Before that review, `--before`
passed a block whose header time was two hours before the bound, whenever the block was made. It
now passes only a block that every explorer served before the bound, by the server's HTTP Date.

The module imports opentimestamps (LGPL-3: a tool, never a dependency of the repository, E-TP-09).
These tests give it stand-in modules, and drive its block check with Bitcoin's genesis header, whose
hash, merkle root and work are public facts, through a stand-in for the explorers."""

from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import pytest

OPS = Path(__file__).resolve().parents[2] / "scripts" / "attempt_ops"
GENESIS_HEADER = bytes.fromhex(
    "0100000000000000000000000000000000000000000000000000000000000000000000003ba3edfd7a7b12b27a"
    "c72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a29ab5f49ffff001d1dac2b7c"
)
GENESIS_HASH = "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"
GENESIS_ROOT = GENESIS_HEADER[36:68]
BOUND = dt.datetime(2026, 12, 11, tzinfo=dt.UTC)


@pytest.fixture
def btc(monkeypatch: pytest.MonkeyPatch) -> Any:
    names = (
        "opentimestamps",
        "opentimestamps.core",
        "opentimestamps.core.notary",
        "opentimestamps.core.serialize",
        "opentimestamps.core.timestamp",
    )
    for name in names:
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    sys.modules["opentimestamps.core.notary"].BitcoinBlockHeaderAttestation = type("A", (), {})  # type: ignore[attr-defined]
    sys.modules["opentimestamps.core.serialize"].StreamDeserializationContext = object  # type: ignore[attr-defined]
    sys.modules["opentimestamps.core.timestamp"].DetachedTimestampFile = object  # type: ignore[attr-defined]
    spec = importlib.util.spec_from_file_location("btc_check_under_test", OPS / "btc_check.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _explorers(btc: Any, monkeypatch: pytest.MonkeyPatch, served: list[dt.datetime | None]) -> None:
    """Both explorers serve the genesis block; the i-th serves its header at ``served[i]``."""
    dates = iter(served)

    def fetch(url: str) -> tuple[str, dt.datetime | None]:
        if url.endswith("/block-height/0"):
            return GENESIS_HASH, None
        if url.endswith(f"/block/{GENESIS_HASH}/header"):
            return GENESIS_HEADER.hex(), next(dates)
        if url.endswith("/blocks/tip/height"):
            return "900000", None
        raise AssertionError(url)

    monkeypatch.setattr(btc, "fetch", fetch)


def test_the_genesis_header_verifies_and_carries_its_own_time(
    btc: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _explorers(btc, monkeypatch, [BOUND, BOUND])
    ok, when, served = btc.check(GENESIS_ROOT, 0)
    assert ok
    assert when == dt.datetime(2009, 1, 3, 18, 15, 5, tzinfo=dt.UTC)
    assert served == [BOUND, BOUND]


def test_a_wrong_attested_message_does_not_verify(
    btc: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _explorers(btc, monkeypatch, [BOUND, BOUND])
    ok, _, _ = btc.check(bytes(32), 0)
    assert not ok


def test_an_early_header_time_is_no_bound_when_the_block_was_served_after(
    btc: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    after = BOUND + dt.timedelta(minutes=30)
    _explorers(btc, monkeypatch, [after, after])
    ok, when, served = btc.check(GENESIS_ROOT, 0)
    assert ok and when + dt.timedelta(hours=2) <= BOUND  # what the old rule passed on
    early, line = btc.seen_before([(0, served)], BOUND)
    assert not early
    assert line.endswith(": False")


def test_a_block_every_explorer_served_before_the_bound_is_early(
    btc: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = BOUND - dt.timedelta(hours=20)
    _explorers(btc, monkeypatch, [before, before + dt.timedelta(seconds=3)])
    _, _, served = btc.check(GENESIS_ROOT, 0)
    early, line = btc.seen_before([(0, served)], BOUND)
    assert early
    assert (before + dt.timedelta(seconds=3)).isoformat() in line


def test_one_explorer_serving_after_the_bound_is_enough_to_refuse(btc: Any) -> None:
    served = [BOUND - dt.timedelta(hours=1), BOUND + dt.timedelta(seconds=1)]
    early, _ = btc.seen_before([(0, served)], BOUND)
    assert not early


def test_a_block_served_with_no_date_bounds_nothing(btc: Any) -> None:
    early, line = btc.seen_before([(0, [BOUND - dt.timedelta(days=1), None])], BOUND)
    assert not early
    assert "no verified block was served with a Date" in line


def test_a_date_with_no_zone_is_not_placed_against_the_bound(
    btc: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Response:
        headers = {"Date": "Thu, 10 Dec 2026 12:00:00 -0000"}

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self, _: int) -> bytes:
            return b"42"

    monkeypatch.setattr(btc.urllib.request, "urlopen", lambda *_a, **_k: Response())
    assert btc.fetch("https://example.invalid/x") == ("42", None)
