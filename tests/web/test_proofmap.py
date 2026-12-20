"""The proof page's mirror of the map's build, held natively (truth session 8, G).

``synapse_web.proofmap`` rebuilds the confirmatory map through the frozen runner's own functions,
with two substitutions (S8-D-07). Natively, on freeze C's numpy 2.4.4, neither changes anything:

- the mirror's eight files equal the committed ones byte for byte, as ``python -m scripts.proof_map
  --check`` shows for the frozen build itself;
- the signature the page verifies in JavaScript is the one ``synapse_beacon`` verifies here;
- the page's group holds every file the build opens, measured with an audit hook, so nothing the
  page needs is missing from what it loads and checks;
- of ``scripts.challengers.measure``, whose three allowlisted sites the exactness guard names, the
  build calls ``code_digest`` alone;
- each refusal of :func:`~synapse_web.proofmap.head` and :func:`~synapse_web.proofmap.recompute`
  is planted, one change to one file of a copy of what they read, after the copy unplanted passes
  (F-119, CodeRabbit on #168). Each test was shown failing with its guard removed (S8-M-77).

The mirror runs once, in a fresh isolated interpreter (``-I``), so that no module another test
imported first can hide a file from the audit hook.
"""

from __future__ import annotations

import copy
import gzip
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from scripts.web import assemble
from synapse_web import proofmap

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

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


def _copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Copy what :func:`proofmap.head` reads under ``tmp_path``, and read it from there: the map
    inputs, the blind words' sums, the attempt's record and both worlds' results. Returns each
    file's path relative to the root."""
    from scripts.proof_map import recompute as rc

    inputs = "docs/truth/proof/map-inputs.json"
    document = json.loads((ROOT / inputs).read_text(encoding="utf-8"))
    nonce, results = document["nonce"], document["results"]
    files = {
        "inputs": inputs,
        "blind": proofmap.BLIND,
        "record": f"docs/truth/confirm/attempts/{nonce}.json",
        "W": f"{results}/{nonce}-W.json",
        "W-d1": f"{results}/{nonce}-W-d1.json",
    }
    for rel in files.values():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / rel).read_bytes())
    monkeypatch.setattr(rc, "ROOT", tmp_path)
    return files


def _rewrite(path: Path, change: Callable[[dict[str, Any]], object]) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document), encoding="utf-8")


def _flip(digits: str) -> str:
    """The same hexadecimal text with its last digit changed."""
    return digits[:-1] + ("1" if digits[-1] == "0" else "0")


@pytest.mark.parametrize(
    ("file", "change", "refusal"),
    [
        pytest.param(
            "inputs",
            lambda d: d.update(kind="dry-run", nonce=""),
            "map inputs: kind 'dry-run'; the page checks an attempt's map",
            id="inputs-of-a-dry-run",
        ),
        pytest.param(
            "record",
            lambda d: d.update(nonce=_flip(d["nonce"])),
            "its nonce and round are not the inputs' and the run's",
            id="a-record-of-another-nonce",
        ),
        pytest.param(
            "record",
            lambda d: d.update(round=d["round"] + 1),
            "its nonce and round are not the inputs' and the run's",
            id="a-record-of-another-round",
        ),
        pytest.param(
            "record",
            lambda d: d.update(freeze_c_sums_sha256=_flip(d["freeze_c_sums_sha256"])),
            "its freeze C sums digest is not this checkout's",
            id="a-record-of-another-freeze-c",
        ),
        pytest.param(
            "W",
            lambda d: d["rows"]["N"][0].update(j=1),
            "cell N's first row is replicate 1, not 0",
            id="results-whose-first-row-is-not-replicate-0",
        ),
        pytest.param(
            "W-d1",
            lambda d: d.update(signature=_flip(d["signature"])),
            "the two worlds' results name different signatures",
            id="results-of-two-signatures",
        ),
    ],
)
def test_head_refuses_what_the_sealed_record_does_not_bind(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    file: str,
    change: Callable[[dict[str, Any]], object],
    refusal: str,
) -> None:
    files = _copied(tmp_path, monkeypatch)
    assert proofmap.head() == _head_of_the_checkout()
    _rewrite(tmp_path / files[file], change)
    with pytest.raises(SystemExit, match=re.escape(refusal)):
        proofmap.head()


def _head_of_the_checkout() -> dict[str, Any]:
    from scripts.proof_map import recompute as rc

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(rc, "ROOT", ROOT)
        return proofmap.head()


def test_head_refuses_an_attempt_whose_record_the_blind_sums_do_not_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = _copied(tmp_path, monkeypatch)
    assert proofmap.head() == _head_of_the_checkout()
    blind = tmp_path / files["blind"]
    lines = blind.read_bytes().split(b"\n")
    kept = [line for line in lines if not line.endswith(b"*" + files["record"].encode())]
    assert len(kept) == len(lines) - 1
    blind.write_bytes(b"\n".join(kept))
    with pytest.raises(
        SystemExit, match="has no record sealed in docs/truth/proof/SHA256SUMS-BLIND"
    ):
        proofmap.head()


@pytest.mark.parametrize(
    ("file", "change", "here", "refusal"),
    [
        pytest.param(
            "W-d1",
            lambda d: d.update(signature=_flip(d["signature"])),
            None,
            "-W-d1.json: its signature is not the other world's",
            id="results-of-two-signatures",
        ),
        pytest.param(
            None,
            None,
            "0.0.1",
            "-W.json: the analysis records numpy '0.0.1' here",
            id="an-analysis-that-records-another-numpy",
        ),
        pytest.param(
            "W",
            lambda d: d["analysis"].update(numpy="0.0.1"),
            None,
            "and '0.0.1' committed; expected",
            id="results-that-record-another-numpy",
        ),
    ],
)
def test_recompute_refuses_signatures_that_differ_and_a_numpy_it_does_not_expect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    file: str | None,
    change: Callable[[dict[str, Any]], object] | None,
    here: str | None,
    refusal: str,
) -> None:
    """The analysis stands in for the checkout's own results, so that recompute's checks run in
    seconds: the copy's results, unplanted, are then their parts' own."""
    import numpy as np

    from scripts.confirm import run as runner
    from scripts.proof_map import recompute as rc

    files = _copied(tmp_path, monkeypatch)
    own = {w: json.loads((ROOT / files[w]).read_text(encoding="utf-8")) for w in rc.WORLDS}
    recorded = [np.__version__]

    def analyse_world(world: str, *_: Any) -> dict[str, Any]:
        out: dict[str, Any] = copy.deepcopy(own[world])
        out["analysis"]["numpy"] = recorded[0]
        return out

    monkeypatch.setattr(runner, "analyse_world", analyse_world)
    monkeypatch.setattr(rc, "load_parts", lambda folder: [])
    inputs = rc.load_inputs(tmp_path / files["inputs"])
    results, _ = proofmap.recompute(inputs)
    assert results == own
    if file is not None and change is not None:
        _rewrite(tmp_path / files[file], change)
    if here is not None:
        recorded[0] = here
    with pytest.raises(SystemExit, match=re.escape(refusal)):
        proofmap.recompute(inputs)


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


def _planted_mirror(name: str, tmp_path: Path) -> Any:
    """``synapse_web.proofmap`` with the plant ``name`` applied, imported as a module of its own."""
    import importlib.util

    from scripts.web.assemble import CONSISTENT_PLANTS, PROOFMAP

    path, change = CONSISTENT_PLANTS[name]
    assert path == PROOFMAP
    target = tmp_path / f"planted_{name.replace('-', '_')}.py"
    # Read as text, so a checkout that writes CRLF (Git for Windows' default; nothing in
    # .gitattributes pins this file) gives the LF bytes git holds, which the plant matches (F-121).
    source = (ROOT / PROOFMAP).read_text(encoding="utf-8").encode("utf-8")
    target.write_bytes(change(source))
    spec = importlib.util.spec_from_file_location(target.stem, target)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_signature_plant_changes_the_last_digit_of_the_signature_head_names(
    tmp_path: Path,
) -> None:
    import synapse_beacon
    from scripts.confirm import run as runner

    real = proofmap.head()
    planted = _planted_mirror("proof-signature", tmp_path).head()
    assert planted["signature"] != real["signature"]
    assert planted["signature"][:-1] == real["signature"][:-1]
    assert {**planted, "signature": real["signature"]} == real
    assert synapse_beacon.verify(runner.ROUND, real["signature"]) is True
    assert synapse_beacon.verify(runner.ROUND, planted["signature"]) is False


def test_the_hex_plant_names_the_signature_one_digit_short(tmp_path: Path) -> None:
    """F-122: a published signature that is not hexadecimal bytes at all, which the page's
    decoding refuses, unlike ``proof-signature``'s, which decodes and does not verify."""
    real = proofmap.head()
    planted = _planted_mirror("proof-signature-hex", tmp_path).head()
    assert planted["signature"] == real["signature"][:-1]
    assert len(planted["signature"]) % 2 == 1
    assert {**planted, "signature": real["signature"]} == real


def test_the_seed_plant_moves_world_ws_bootstrap_seed_up_by_one_and_nothing_else() -> None:
    from scripts.web.assemble import ATTEMPT_RESULTS_W, CONSISTENT_PLANTS
    from synapse_web.jsondiff import first_difference

    path, change = CONSISTENT_PLANTS["proof-seed"]
    assert path == ATTEMPT_RESULTS_W
    original = (ROOT / path).read_bytes()
    before = json.loads(original)
    planted = json.loads(change(original))
    # The seed head() shows the page as the one the run recorded for the bootstrap, on world W.
    assert str(before["analysis"]["seed"]) == proofmap.head()["worlds"]["W"]["bootstrap_seed"]
    assert first_difference(planted, before) == (
        "/analysis/seed: 5750896185605433588 here, 5750896185605433587 in the reference"
    )
    planted["analysis"]["seed"] -= 1
    assert planted == before


def test_the_substituted_plant_reports_another_signature_and_changes_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the analysis standing in for the committed results, as in the recompute tests above,
    the planted mirror returns the same results and names a signature of zeros."""
    import numpy as np

    import scripts.proof_map.__main__ as frozen
    from scripts.confirm import run as runner
    from scripts.proof_map import recompute as rc

    inputs = rc.load_inputs(frozen.INPUTS)
    own = {
        world: json.loads(
            (inputs.results / f"{inputs.results_label}-{world}.json").read_text(encoding="utf-8")
        )
        for world in rc.WORLDS
    }

    def analyse_world(world: str, *_: Any) -> dict[str, Any]:
        out: dict[str, Any] = copy.deepcopy(own[world])
        out["analysis"]["numpy"] = np.__version__
        return out

    monkeypatch.setattr(runner, "analyse_world", analyse_world)
    monkeypatch.setattr(rc, "load_parts", lambda folder: [])
    results, substituted = proofmap.recompute(inputs)
    planted_results, planted = _planted_mirror("proof-substituted", tmp_path).recompute(inputs)
    assert planted_results == results == own
    assert substituted["signature"] == proofmap.head()["signature"]
    assert planted == {**substituted, "signature": "00" * 48}
