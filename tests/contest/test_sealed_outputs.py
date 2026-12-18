"""Every output the sealed texts name, each held to its own sentence (truth session 8, F-79).

F-79: the contest program revealed every day, but not the one statistic PREREG-1 section 8 seals,
and no test could notice, because each test checked an output the code made and none listed the
outputs the sealed texts name. This file lists them: PREREG-1 section 8, with section 7's sign and
generator, and CONTEST-PROTOCOL.md sections 2 to 5. Each test first finds its sentence in the
sealed file itself, so a change on either side fails: an edited sentence no longer matches its
quote, and a changed program no longer meets the check. Each check is computed independently of
the program, from the published days.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest

from synapse_contest import launch, run, world
from synapse_contest.engine import DAY_FIELDS
from synapse_contest.run import checked_round, reveal
from synapse_kernel.release.world import load_release_world

if TYPE_CHECKING:
    from collections.abc import Sequence

ROOT = Path(__file__).resolve().parents[2]
SEALED = ROOT / "docs" / "truth" / "sealed"
ROUND_FILE = ROOT / "tests" / "beacon" / "fixtures" / "quicknet-round-34052212.json"
ROUND = json.loads(ROUND_FILE.read_text(encoding="utf-8"))
SIGNATURE = bytes.fromhex(ROUND["signature"])
#: The stand-in for the contest's commit that ``conftest.py`` reveals with.
COMMIT = bytes.fromhex("2bae2aa5ca24802857f9b7dd204aa1400ade731a")
#: The runner's command line (CONTEST-PROTOCOL.md section 2, item 1).
COMMAND = "python -I synapse_contest/launch.py --round FILE --commit HEX --upto K --out FILE"


def _flat(text: str) -> str:
    return " ".join(text.split())


PREREG = _flat((SEALED / "PREREG-1.md").read_text(encoding="utf-8"))
PROTOCOL = _flat((SEALED / "CONTEST-PROTOCOL.md").read_text(encoding="utf-8"))


def said(text: str, quote: str) -> None:
    """The sealed text says ``quote``, line breaks aside."""
    assert _flat(quote) in text, f"the sealed text no longer says: {quote}"


def _records(rehearsal: dict[str, Any]) -> list[dict[str, Any]]:
    return [json.loads(day["json"]) for day in rehearsal["days"]]


def _differences(records: Sequence[dict[str, Any]]) -> np.ndarray[Any, np.dtype[np.float64]]:
    return np.array(
        [r["stores"]["synapse"]["cost"] - r["stores"]["rule"]["cost"] for r in records],
        dtype=np.float64,
    )


# -- PREREG-1 section 8 ------------------------------------------------------------------------


def test_the_contest_runs_120_simulated_days(rehearsal: dict[str, Any]) -> None:
    said(PREREG, "for 120 simulated days")
    assert world.DAYS == 120
    assert [day["day"] for day in rehearsal["days"]] == list(range(120))
    assert [record["day"] for record in _records(rehearsal)] == list(range(120))


def test_each_type_of_shock_arrives_at_one_per_14_days(monkeypatch: pytest.MonkeyPatch) -> None:
    said(
        PREREG,
        "shocks arriving as a Poisson process of rate one per 14 simulated days for each of the "
        "three types (parameters drawn as in S1 to S3)",
    )
    assert world.TYPES == ("surge", "delay", "outage")
    means: list[float] = []

    def count(uniform: float, mean: float) -> int:
        means.append(mean)
        return 0

    monkeypatch.setattr(world, "poisson_inverse", count)
    assert world.draw_shocks(load_release_world(), 1, 0) == ()
    assert means == [120 / 14] * 3


def test_the_one_statistic_is_computed_once_after_the_last_day(rehearsal: dict[str, Any]) -> None:
    said(PREREG, "Its one statistic, computed once after the last day")
    assert "statistic" in rehearsal
    assert "statistic" not in reveal(SIGNATURE, COMMIT, upto=1)


def test_it_is_the_mean_daily_paired_cost_difference(rehearsal: dict[str, Any]) -> None:
    said(PREREG, "the mean daily paired cost difference")
    said(PREREG, "`delta_k = J_SYNAPSE,k - J_incumbent,k`")
    d = _differences(_records(rehearsal))
    assert d.size == 120
    assert rehearsal["statistic"]["estimate"] == float(np.cumsum(d)[-1] / d.size)
    assert rehearsal["statistic"]["sign"] == "synapse minus rule"


def test_its_interval_is_a_95_percent_moving_block_bootstrap(rehearsal: dict[str, Any]) -> None:
    said(PREREG, "with a 95% moving-block bootstrap interval, block 7 days, 10,000 resamples")
    result = rehearsal["statistic"]
    assert (result["level"], result["block_days"], result["resamples"]) == (0.95, 7, 10_000)
    assert result["interval"] == "percentile"
    # Independently: numpy's generator, starts on days 0 to 113, runs of 7, cut to 120.
    rng = np.random.Generator(np.random.PCG64(result["seed"]))
    starts = rng.integers(0, 114, size=(10_000, 114), dtype=np.int64)[:, :18]
    days = (starts[:, :, np.newaxis] + np.arange(7)).reshape(10_000, 126)[:, :120]
    d = _differences(_records(rehearsal))
    means = np.cumsum(d[days], axis=1)[:, -1] / 120
    low, high = np.quantile(means, [0.025, 0.975], method="linear")
    assert (result["low"], result["high"]) == (float(low), float(high))


def test_its_generator_is_seeded_from_the_contest_label_and_the_launch_round(
    rehearsal: dict[str, Any],
) -> None:
    said(
        PREREG,
        'generator seeded as in section 7 from `"synapse/prereg-1/contest-bootstrap/" || sig` '
        "with the launch round's signature",
    )
    said(PREREG, "The bootstrap's generator is numpy's `Generator(PCG64(s))`, `s` the first 8")
    label = b"synapse/prereg-1/contest-bootstrap/"
    seed = int.from_bytes(hashlib.sha256(label + SIGNATURE).digest()[:8], "big") >> 1
    assert rehearsal["statistic"]["seed"] == seed
    assert rehearsal["statistic"]["label"] == label.decode("ascii")


# -- CONTEST-PROTOCOL.md sections 2 to 5 ---------------------------------------------------------


def test_the_seed_is_section_3s(rehearsal: dict[str, Any]) -> None:
    said(
        PROTOCOL,
        '`seed = int(SHA-256("synapse/contest-1/" || sig(R_L) || C)[:8], big) >> 1`, with `C` as '
        "its 20 raw bytes",
    )
    digest = hashlib.sha256(b"synapse/contest-1/" + SIGNATURE + COMMIT).digest()
    assert rehearsal["seed"] == int.from_bytes(digest[:8], "big") >> 1


def test_each_day_is_canonical_json_for_both_stores(rehearsal: dict[str, Any]) -> None:
    said(
        PROTOCOL,
        "simulated day `k`'s results for both stores (canonical JSON, `sort_keys` and compact "
        "separators)",
    )
    for day in rehearsal["days"]:
        text = day["json"]
        assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"))
        assert set(json.loads(text)["stores"]) == {"rule", "synapse"}


def test_the_digests_chain_from_the_commit(rehearsal: dict[str, Any]) -> None:
    said(PROTOCOL, "`d_k = SHA-256(d_{k-1} || day_k_json)`, with `d_{-1} = SHA-256(C)`")
    digest = hashlib.sha256(COMMIT).digest()
    assert rehearsal["genesis"] == digest.hex()
    for day in rehearsal["days"]:
        digest = hashlib.sha256(digest + day["json"].encode("utf-8")).digest()
        assert day["digest"] == digest.hex()


def test_the_output_format_is_fixed(rehearsal: dict[str, Any]) -> None:
    """The commit publishes the schema of one day's results (session 12); this pins the format
    it is to state, which ``synapse_contest/run.py``'s docstring describes."""
    said(PROTOCOL, "**The output format**: the canonical JSON schema of one day's results")
    for record in _records(rehearsal):
        assert set(record) == {"day", "shocks", "stores"}
        assert set(record["stores"]) == {"rule", "synapse"}
        for store in record["stores"].values():
            assert set(store) == {*DAY_FIELDS, "cost"}
            assert all(type(store[field]) is int for field in DAY_FIELDS)
            assert type(store["cost"]) is float
        for shock in record["shocks"]:
            common = {"kind", "onset_hour", "end_hour"}
            extra = {"surge": {"size", "items"}, "delay": {"supplier", "size"}}
            assert set(shock) == common | extra.get(shock["kind"], {"supplier"})


def test_the_command_verifies_the_round_before_deriving_the_seed(tmp_path: Path) -> None:
    said(PROTOCOL, "verify its signature, derive the seed")
    assert checked_round(ROUND) == (34052212, SIGNATURE)
    flipped = bytearray(SIGNATURE)
    flipped[-1] ^= 1
    planted = {**ROUND, "signature": flipped.hex()}
    with pytest.raises(ValueError, match="does not verify"):
        checked_round(planted)
    with pytest.raises(ValueError, match="does not verify"):
        checked_round({**ROUND, "round": ROUND["round"] + 1})
    with pytest.raises(ValueError, match="not a drand round"):
        checked_round({"round": ROUND["round"]})
    # A round number the 8-byte message cannot hold is refused as malformed, not as an overflow.
    for number in (-1, 0, 2**64):
        with pytest.raises(ValueError, match=f"round {number} is not between 1 and 2\\*\\*64 - 1"):
            checked_round({**ROUND, "round": number})
    # A round is a JSON integer: not infinity (1e309), not a fraction int() would truncate to the
    # real round, not a string, not a boolean.
    for value in (float("inf"), ROUND["round"] + 0.5, str(ROUND["round"]), True):
        with pytest.raises(ValueError, match="is not an integer"):
            checked_round({**ROUND, "round": value})
    round_file = tmp_path / "round.json"
    round_file.write_text(json.dumps(planted), encoding="utf-8")
    out = tmp_path / "out.json"
    argv = ["--round", str(round_file), "--commit", COMMIT.hex(), "--upto", "0", "--out", str(out)]
    with pytest.raises(SystemExit, match="refused: round 34052212's signature does not verify"):
        run.main(argv)
    assert not out.exists()


def test_the_runners_command_line_is_the_isolated_launcher(tmp_path: Path) -> None:
    said(PROTOCOL, "the runner's command line")
    assert COMMAND in _flat(launch.__doc__ or "")
    assert COMMAND in _flat(run.__doc__ or "")
    script = str(ROOT / "synapse_contest" / "launch.py")
    out = tmp_path / "out.json"
    args = ["--round", str(ROUND_FILE), "--commit", COMMIT.hex(), "--upto", "0", "--out", str(out)]
    not_isolated = subprocess.run(
        [sys.executable, script, *args], capture_output=True, text=True, check=False, cwd=ROOT
    )
    assert not_isolated.returncode != 0
    assert "refused: start the contest isolated" in not_isolated.stderr
    assert not out.exists()
    as_module = subprocess.run(
        [sys.executable, "-m", "synapse_contest.run", *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
    )
    assert as_module.returncode != 0 and "through its launcher" in as_module.stderr
    assert not out.exists()
    done = subprocess.run(
        [sys.executable, "-I", script, *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(out.read_text(encoding="utf-8"))
    assert (result["round"], result["commit"], len(result["days"])) == (34052212, COMMIT.hex(), 1)
    assert result["days"] == reveal(SIGNATURE, COMMIT, upto=0)["days"]
