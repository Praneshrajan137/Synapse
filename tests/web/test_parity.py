"""The parity entry point's native side (truth session 8, stage A).

The browser's results are compared with ``web/parity/native.json``; this holds that reference to
values fixed before this session, and holds every value ``synapse_web.parity`` copies from the
frozen runner (which the browser cannot import) equal to the runner's own.
"""

from __future__ import annotations

import json
from pathlib import Path

from synapse_web import parity

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = json.loads((ROOT / "web" / "parity" / "native.json").read_text(encoding="utf-8"))
#: The bench's seven digests, measured in truth sessions 5 to 8 (S5-M-38, S7-M-44, S8-M-05).
BENCH = {
    "scenario_digest": "92c52f4ef9a0dd09",
    "I1_batch1_cost_digest": "b222aeca8d9fddd5",
    "I1_batch32_cost_digest": "8408c832097e4fa1",
    "I1_batch128_cost_digest": "edc844739e5d5789",
    "I2_batch1_cost_digest": "7aa87417303e8111",
    "I2_batch32_cost_digest": "b496815faa973cf8",
    "I2_batch128_cost_digest": "da366049425c3802",
}


def test_the_copies_of_the_frozen_runners_values_are_its_own() -> None:
    from scripts.confirm import run

    assert parity.DRY_SIGNATURE == run.DRY_SIGNATURE
    assert parity.D3 == run.D3
    assert parity.ARM_FIELDS == run.ARM_FIELDS
    assert {k: ROOT / v for k, v in parity.REPORTS.items()} == run.REPORTS


def test_summarise_is_the_runners_summarise() -> None:
    from scripts.challengers.isolate import summarise
    from synapse_kernel.release import seeds
    from synapse_kernel.release.engine import run
    from synapse_kernel.release.incumbent import Incumbent, load_incumbent_tables
    from synapse_kernel.release.scenario import build_scenario
    from synapse_kernel.release.world import load_release_world

    world, tables = load_release_world(), load_incumbent_tables()
    outcome = run(
        world,
        [build_scenario(world, "S2", seeds.explore_seed(449))],
        Incumbent(world, tables["I2-P"]),
    )
    assert parity.summarise(world, outcome) == summarise(world, outcome)


def test_the_reference_holds_the_values_fixed_before_this_session() -> None:
    from synapse_kernel.proof.analysis import GOLDEN_DIGEST
    from tests.kernel.proof.test_phi import GOLDEN as PHI_GOLDEN

    assert REFERENCE["bench"] == BENCH
    assert REFERENCE["golden_decisions"] == {
        "decisions": 52,
        "sha256": "9af66520a0d1bddc1f670c10d10d5f427fbccf6e05a0605526ad03d15d03147d",
    }
    assert REFERENCE["bootstrap_stream"] == {"golden": True, "sha256": GOLDEN_DIGEST}
    assert REFERENCE["phi"] == {"sha256": PHI_GOLDEN}
    assert REFERENCE["constants"] == {
        "item_cap": "0x1.0000000000000p+256",
        "two_pow_minus_53": "0x1.0000000000000p-53",
        "z_critical": "0x1.387be2c5d219cp+0",
        "z_world": "-0x1.38cff4a42ac37p-2",
    }
    for world in ("W", "W-d1"):
        assert REFERENCE["dry_run_analysis"][world]["equals_committed_without_labels"] is True
    replicates = REFERENCE["dry_run_replicates"]
    assert sorted(replicates) == sorted(
        f"{w}/{c}/j0" for w in ("W", "W-d1") for c in ("N", "L", "S1", "S2", "S3")
    )
    assert all(r["equals_committed_part"] for r in replicates.values())


def test_the_quick_checks_recomputed_here_equal_the_reference() -> None:
    quick = ["constants", "bootstrap_stream", "phi"]
    result = parity.compute(quick)
    assert parity.canonical(result) == parity.canonical({k: REFERENCE[k] for k in quick})


def test_compare_reports_the_first_difference_exactly() -> None:
    reference = {
        "constants": {"z": "0x1p+0"},
        "dry_run_replicates": {"k": {"seed": 946884952616700801}},
    }
    same = parity.compare(json.loads(json.dumps(reference)), reference)
    assert all(c["equal"] for c in same.values())
    moved = {
        "constants": {"z": "0x1.0000000000001p+0"},
        "dry_run_replicates": {"k": {"seed": 946884952616700800}},
    }
    out = parity.compare(moved, reference)
    assert out["constants"] == {
        "equal": False,
        "sha256": out["constants"]["sha256"],
        "first_differences": ["/z: '0x1.0000000000001p+0' != '0x1p+0'"],
    }
    # A 64-bit seed one apart: JavaScript's doubles could not tell; Python does.
    assert out["dry_run_replicates"]["first_differences"] == [
        "/k/seed: 946884952616700800 != 946884952616700801"
    ]


def test_an_unknown_check_is_refused() -> None:
    try:
        parity.compute(["nothing"])
    except ValueError as exc:
        assert "unknown checks" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("an unknown check ran")
