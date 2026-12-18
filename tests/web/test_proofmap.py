"""The proof page's mirror of the map's build, held natively (truth session 8, G).

``synapse_web.proofmap`` rebuilds the confirmatory map through the frozen runner's own functions,
with two substitutions (S8-D-07). Natively, on freeze C's numpy 2.4.4, neither changes anything:

- the mirror's eight files equal the committed ones byte for byte, as ``python -m scripts.proof_map
  --check`` shows for the frozen build itself;
- the signature the page verifies in JavaScript is the one ``synapse_beacon`` verifies here;
- the page's group holds every file the build opens, measured with an audit hook, so nothing the
  page needs is missing from what it loads and checks;
- of ``scripts.challengers.measure``, whose three allowlisted sites the exactness guard names, the
  build calls ``code_digest`` alone.

The mirror runs once, in a fresh isolated interpreter (``-I``), so that no module another test
imported first can hide a file from the audit hook.
"""

from __future__ import annotations

import copy
import gzip
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from scripts.web import assemble
from synapse_web import proofmap

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = Path(__file__).resolve().parents[2]
MAP = ROOT / "docs" / "truth" / "proof" / "map"
PAGE = ROOT / "web" / "proof" / "proof.mjs"

#: Runs what the proof page's worker runs, in its order (the boot check, ``head``, the map), with an
#: audit hook on every file opened and a profile of every call into
#: ``scripts/challengers/measure.py``; prints what it saw as JSON.
_MEASURED = r"""
import json, os, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
measure = os.path.normcase(str(root / "scripts" / "challengers" / "measure.py"))
opened, calls, recording = set(), set(), [False]


def hook(event, args):
    if recording[0] and event == "open" and args and isinstance(args[0], (str, os.PathLike)):
        opened.add(os.fspath(args[0]))


def profile(frame, event, arg):
    if event == "call" and frame.f_code.co_filename.endswith("measure.py"):
        if os.path.normcase(frame.f_code.co_filename) == measure:
            calls.add(frame.f_code.co_name)


sys.addaudithook(hook)
recording[0] = True
sys.setprofile(profile)
# The browser's order: the boot check first (before any challenger code), then head, then the map.
from synapse_web import boot

boot.prepare()
from synapse_web import proofmap

proofmap.head()
result = proofmap.check()
sys.setprofile(None)
recording[0] = False
inside = set()
for name in opened:
    path = Path(name).resolve()
    try:
        rel = path.relative_to(root)
    except ValueError:
        continue
    if "__pycache__" not in rel.parts and not rel.parts[0].startswith("."):
        inside.add(rel.as_posix())
print(json.dumps({"result": result, "opened": sorted(inside), "measure_calls": sorted(calls)},
                 sort_keys=True, separators=(",", ":")))
"""


@pytest.fixture(scope="module")
def measured() -> Iterator[dict[str, Any]]:
    done = subprocess.run(
        [sys.executable, "-I", "-c", _MEASURED, str(ROOT)],
        capture_output=True,
        text=True,
        check=True,
        timeout=900,
    )
    yield json.loads(done.stdout)


def test_the_mirror_rebuilds_every_committed_file_byte_for_byte(measured: dict[str, Any]) -> None:
    result = measured["result"]
    assert result["refused"] is None
    assert result["extra"] == []
    committed = sorted(p.relative_to(MAP).as_posix() for p in MAP.rglob("*") if p.is_file())
    assert [row["file"] for row in result["files"]] == committed
    assert len(committed) == 8
    for row in result["files"]:
        assert row["equal"], row
        assert row["sha256"] == row["committed_sha256"], row
        assert row["first_byte"] is None, row
    assert result["equal"] is True
    assert result["frozen_files_rechecked"] > 0


def test_neither_substitution_changes_anything_natively(measured: dict[str, Any]) -> None:
    """Substitution 1: natively the numpy recorded is the numpy here. Substitution 2: the signature
    the recompute used, which the page verifies with noble, verifies here with py_ecc."""
    import numpy as np

    import synapse_beacon
    from scripts.confirm import run as runner

    substituted = measured["result"]["substituted"]
    assert substituted["round"] == runner.ROUND == 34714612
    for world in ("W", "W-d1"):
        assert substituted["numpy"][world] == {"recorded": runner.NUMPY, "here": np.__version__}
    assert substituted["signature"] == proofmap.head()["signature"]
    assert synapse_beacon.verify(runner.ROUND, substituted["signature"]) is True


def test_the_pages_group_holds_every_file_the_build_opens(measured: dict[str, Any]) -> None:
    group = set(assemble.page_groups("HEAD")["proof"])
    opened = set(measured["opened"])
    # S8-M-36: 23 data files, the 100 parts and 52 Python files; the browser adds this mirror and
    # the boot check's own files, all in the group.
    assert len([p for p in opened if p.endswith(".json.gz")]) == 100
    lacking = sorted(opened - group)
    assert not lacking, f"the proof group lacks {lacking}"


def test_the_build_calls_nothing_of_the_measuring_module_but_its_code_digest(
    measured: dict[str, Any],
) -> None:
    """The exactness guard allowlists three sites of ``scripts/challengers/measure.py`` because the
    map never runs them (tests/kernel/test_exactness_closure.py): here that is measured."""
    assert set(measured["measure_calls"]) <= {"<module>", "code_digest"}
    assert "code_digest" in measured["measure_calls"]


def test_head_names_the_round_the_signature_and_the_seeds_the_run_derived() -> None:
    from scripts.confirm import run as runner
    from synapse_kernel.proof.analysis import bootstrap_seed

    shown = proofmap.head()
    signature = bytes.fromhex(shown["signature"])
    assert shown["round"] == runner.ROUND
    assert shown["attempt"] == "8d6ae8ff07eee40ccbfe75eddd348ce4"
    # F-86: the inputs name the attempt whose record the blind words' sums sealed before the round.
    assert shown["attempt_record"] == {
        "path": "docs/truth/confirm/attempts/8d6ae8ff07eee40ccbfe75eddd348ce4.json",
        "created_utc": "2026-12-08T11:22:04Z",
        "commit": "3b44042fc948ef888a82a39e7f77197981ad9daf",
    }
    for world in ("W", "W-d1"):
        assert shown["worlds"][world]["round"] == runner.ROUND
        assert int(shown["worlds"][world]["replicate_0_seed"]) == runner.replicate_seed(
            False, signature, 0
        )
        assert int(shown["worlds"][world]["bootstrap_seed"]) == bootstrap_seed(signature)
        # Decimal strings: each seed exceeds the integers JavaScript holds exactly.
        assert int(shown["worlds"][world]["bootstrap_seed"]) > 2**53


def _first_float(value: Any, path: str = "") -> tuple[str, list[Any], int | str]:
    """The first float in a JSON value, keys in sorted order: its path, container and key."""
    items = sorted(value.items()) if isinstance(value, dict) else list(enumerate(value))
    for key, item in items:
        if type(item) is float:
            return f"{path}/{key}", value, key
        if isinstance(item, dict | list) and item:
            try:
                return _first_float(item, f"{path}/{key}")
            except LookupError:
                continue
    raise LookupError(path)


def test_results_that_are_not_their_parts_own_are_refused_with_the_first_difference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The analysis is replaced by the committed results with one number one unit in the last
    place off: the mirror refuses, by the frozen check's words, and names that number."""
    import numpy as np

    import scripts.proof_map.__main__ as frozen
    from scripts.confirm import run as runner
    from scripts.proof_map import recompute as rc

    inputs = rc.load_inputs(frozen.INPUTS)
    committed = {
        world: json.loads(
            (inputs.results / f"{inputs.results_label}-{world}.json").read_text(encoding="utf-8")
        )
        for world in rc.WORLDS
    }
    planted = copy.deepcopy(committed["W"])
    path, container, key = _first_float(planted["analysis"], "/analysis")
    before = container[key]  # type: ignore[index]
    container[key] = math.nextafter(before, math.inf)  # type: ignore[index]

    def analyse_world(world: str, *_: Any) -> dict[str, Any]:
        out: dict[str, Any] = copy.deepcopy(planted if world == "W" else committed[world])
        out["analysis"]["numpy"] = np.__version__
        return out

    monkeypatch.setattr(runner, "analyse_world", analyse_world)
    monkeypatch.setattr(rc, "load_parts", lambda folder: [])
    result = proofmap.check()
    assert result["equal"] is False
    assert result["files"] == []
    assert result["refused"] == {
        "results": f"{inputs.results_label}-W.json",
        "problems": ["analysis"],
        "first": f"{path}: {container[key]!r} here, {before!r} in the reference",  # type: ignore[index]
    }


def test_an_unknown_action_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown action"):
        proofmap.handle("write", "{}")


def test_the_part_plant_moves_one_cost_by_one_unit_in_the_last_place_and_nothing_else() -> None:
    from scripts.web.assemble import ATTEMPT_PART, _plant_proof_part
    from synapse_web.jsondiff import first_difference

    data = (ROOT / ATTEMPT_PART).read_bytes()
    original = json.loads(gzip.decompress(data))
    planted = json.loads(gzip.decompress(_plant_proof_part(data)))
    before = original["rows"]["L"][0]["synapse"]["cost"]
    after = planted["rows"]["L"][0]["synapse"]["cost"]
    assert after > before and float.hex(after) != float.hex(before)
    # One unit in the last place: no double lies strictly between them.
    assert (before + after) / 2 in (before, after)
    assert first_difference(planted, original) == (
        f"/rows/L/0/synapse/cost: {after!r} here, {before!r} in the reference"
    )
    planted["rows"]["L"][0]["synapse"]["cost"] = before
    assert planted == original


def test_the_map_plant_changes_one_word_of_one_file() -> None:
    from scripts.web.assemble import CONSISTENT_PLANTS, MAP_FILE

    path, change = CONSISTENT_PLANTS["proof-map"]
    assert path == MAP_FILE
    original = (ROOT / MAP_FILE).read_bytes()
    planted = change(original)
    assert len(planted) == len(original)
    differing = [i for i, (a, b) in enumerate(zip(planted, original, strict=True)) if a != b]
    assert planted[differing[0] - 3 : differing[-1] + 8] == b"C1 fails on W:"
    assert original.replace(b"C1 holds on W:", b"C1 fails on W:") == planted


def test_the_files_the_page_lets_change_are_the_two_the_blind_list_names() -> None:
    """F-86: provenance.mjs shows, rather than refuses, a loaded file that differs from its line in
    SHA256SUMS-BLIND only for the two files that list's own description names as changing by
    design after the round. Both are listed there; no freeze has such an exception."""
    import re

    source = (ROOT / "web" / "engine" / "provenance.mjs").read_text(encoding="utf-8")
    block = re.search(r"const CHANGED_BY_DESIGN = \{(.*?)\};", source, re.S)
    assert block is not None
    entries = re.findall(r"'([^']+)'", block.group(1))
    assert entries == [
        "docs/truth/proof/SHA256SUMS-BLIND",
        "docs/truth/proof/map-inputs.json",
        "docs/truth/log/session-07.md",
    ]
    described = (ROOT / "scripts" / "attempt_ops" / "blind_sums.py").read_text(encoding="utf-8")
    assert "Two listed files\nchange by design after the round: ``map-inputs.json``" in described
    assert "``session-07.md``, the session's running record" in described
    blind = (ROOT / "docs" / "truth" / "proof" / "SHA256SUMS-BLIND").read_text(encoding="utf-8")
    for path in entries[1:]:
        assert f"*{path}\n" in blind, path


def test_the_blind_plant_lengthens_one_sealed_file_that_does_not_change_by_design() -> None:
    from scripts.web.assemble import CONSISTENT_PLANTS

    path, change = CONSISTENT_PLANTS["proof-blind"]
    assert path == "docs/truth/proof/sentences.json"
    blind = (ROOT / "docs" / "truth" / "proof" / "SHA256SUMS-BLIND").read_text(encoding="utf-8")
    assert f"*{path}\n" in blind
    original = (ROOT / path).read_bytes()
    assert change(original) == original + b"\n"
