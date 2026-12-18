"""The contest's one statistic: PREREG-1 section 8 with truth session 8's choices (S8-D-05).

Each choice of ``synapse_contest/statistic.py``'s docstring is checked against an independent
computation: the seed from its formula, the resample days from numpy's generator called directly,
the estimate and the interval from numpy's own cumulative sums and quantiles. The rehearsal's
statistic is pinned, and so is the stream, which a changed numpy would move.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from synapse_contest import statistic
from synapse_kernel.proof import analysis

ROOT = Path(__file__).resolve().parents[2]
#: The rehearsal's round, as ``conftest.py`` reveals it (never the confirmatory round).
SIGNATURE = bytes.fromhex(
    json.loads(
        (ROOT / "tests/beacon/fixtures/quicknet-round-34052212.json").read_text(encoding="utf-8")
    )["signature"]
)

#: The rehearsal's statistic as the laptop computed it (CPython 3.11, numpy 2.4.4), bit for bit.
REHEARSAL: dict[str, Any] = {
    "block_days": 7,
    "days": 120,
    "estimate": float.fromhex("-0x1.53e032c5dfa11p-2"),
    "high": float.fromhex("0x1.2dc264bd18abdp-3"),
    "interval": "percentile",
    "label": "synapse/prereg-1/contest-bootstrap/",
    "level": 0.95,
    "low": float.fromhex("-0x1.73714d590a815p-1"),
    "resamples": 10_000,
    "seed": 740351101825013946,
    "sign": "synapse minus rule",
}


def _values(n: int = 120) -> npt.NDArray[np.float64]:
    """A fixed, uneven vector of exact binary fractions."""
    i = np.arange(n, dtype=np.float64)
    return (i * 37 % 101 - 50) / 8.0


def _independent_days(seed: int) -> npt.NDArray[np.int64]:
    """Section 7's generator called directly: starts uniform on 0..113, runs of 7, cut to 120."""
    rng = np.random.Generator(np.random.PCG64(seed))
    starts = rng.integers(0, 114, size=(10_000, 114), dtype=np.int64)[:, :18]
    return (starts[:, :, np.newaxis] + np.arange(7)).reshape(10_000, 126)[:, :120]


def test_the_sealed_constants() -> None:
    assert statistic.BLOCK == 7
    assert statistic.RESAMPLES == 10_000
    assert statistic.LABEL == b"synapse/prereg-1/contest-bootstrap/"
    assert statistic.LEVELS == (0.025, 0.975)


def test_the_seed_is_section_7s_formula_with_the_contest_label() -> None:
    digest = hashlib.sha256(b"synapse/prereg-1/contest-bootstrap/" + SIGNATURE).digest()
    seed = int.from_bytes(digest[:8], "big") >> 1
    assert statistic.compute(_values(), SIGNATURE)["seed"] == seed
    assert seed != analysis.bootstrap_seed(SIGNATURE), "the contest has a label of its own"


def test_the_resample_days_are_seven_day_runs_from_section_7s_generator() -> None:
    seed = analysis.bootstrap_seed(SIGNATURE, statistic.LABEL)
    days = statistic.resample_days(seed, 120)
    assert days.shape == (10_000, 120) and days.dtype == np.int64
    assert np.array_equal(days, _independent_days(seed))
    assert int(days.min()) >= 0 and int(days.max()) <= 119
    runs = days[:, :119].reshape(10_000, 17, 7)
    assert np.all(np.diff(runs, axis=2) == 1), "each run is 7 consecutive days"
    assert np.all(days[:, 119] <= 113), "the 18th run starts on a day a whole run fits after"


def test_the_estimate_is_the_sequential_mean_and_the_ends_are_percentiles() -> None:
    values = _values()
    result = statistic.compute(values, SIGNATURE)
    days = _independent_days(result["seed"])
    means = np.cumsum(values[days], axis=1)[:, -1] / 120
    low, high = np.quantile(means, [0.025, 0.975], method="linear")
    assert result["estimate"] == float(np.cumsum(values)[-1] / 120)
    assert (result["low"], result["high"]) == (float(low), float(high))
    assert result["low"] < result["estimate"] < result["high"]


def test_equal_differences_give_that_value_at_both_ends() -> None:
    for value in (2.5, 0.1, 0.0, -3.0):
        result = statistic.compute([value] * 120, SIGNATURE)
        assert result["low"] == result["high"] == value
        assert result["estimate"] == analysis.seq_mean([value] * 120)


def test_the_stream_is_pinned_and_a_changed_stream_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statistic.assert_pinned()
    frozen = analysis.index_stream

    def shifted(*args: Any, **kwargs: Any) -> dict[str, npt.NDArray[np.int64]]:
        drawn = frozen(*args, **kwargs)
        return {name: (m + 1) % m.shape[1] for name, m in drawn.items()}

    monkeypatch.setattr(analysis, "index_stream", shifted)  # the module statistic calls through
    with pytest.raises(RuntimeError, match="other resample days"):
        statistic.assert_pinned()
    with pytest.raises(RuntimeError, match="other resample days"):
        statistic.compute(_values(), SIGNATURE)


def test_malformed_inputs_are_refused() -> None:
    with pytest.raises(ValueError, match="48 bytes"):
        statistic.compute(_values(), SIGNATURE[:-1])
    for bad in ([[1.0, 2.0]] * 60, [1.0] * 7, [*_values(119), float("nan")]):
        with pytest.raises(ValueError, match="finite vector"):
            statistic.compute(bad, SIGNATURE)
    with pytest.raises(ValueError, match="more than 7 days"):
        statistic.resample_days(1, 7)


def test_the_rehearsals_statistic_is_pinned(rehearsal: dict[str, Any]) -> None:
    assert rehearsal["statistic"] == REHEARSAL


def test_the_statistic_is_recomputed_from_the_published_days_alone(
    rehearsal: dict[str, Any],
) -> None:
    records = [json.loads(day["json"]) for day in rehearsal["days"]]
    again = statistic.compute(statistic.differences(records), SIGNATURE)
    assert again == rehearsal["statistic"]
