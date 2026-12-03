"""The map renders only results that are their parts' own (truth session 7, A6).

:func:`scripts.proof_map.recompute.differences` is the refusal rule. Each test plants one kind of
fault in an otherwise faithful pair of documents and requires the rule to name it: a computed number
changed, a field planted, a field removed, the head changed, other sums or a malformed commit. The
full recomputation through the frozen merge runs in ``python -m scripts.proof_map --check`` (CI's
proof-map job), on the committed parts.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.proof_map import recompute as rc

ROOT = Path(__file__).resolve().parents[2]
FROZEN = json.loads(
    (ROOT / "docs" / "truth" / "composition" / "dry-run-W.json").read_text(encoding="utf-8")
)
SUMS = "9a56c70c3f739cab6d8465fe8cb233481e64026a11f7f2f9c2a3b286f88ac6d6"


def faithful() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """A recomputation, the committed document it equals, and the inputs' head."""
    committed = copy.deepcopy(FROZEN)
    committed["freeze_c_sums_sha256"] = SUMS  # the frozen dry run predates freeze C's sums
    recomputed = {k: copy.deepcopy(v) for k, v in committed.items() if k not in rc.HEAD + rc.RUN}
    recomputed["merge_environment"] = {"platform": "elsewhere"}
    head = {key: committed[key] for key in rc.HEAD}
    return recomputed, committed, head


def test_a_faithful_document_passes_wherever_its_merge_ran() -> None:
    recomputed, committed, head = faithful()
    assert committed["merge_environment"] != recomputed["merge_environment"]
    assert rc.differences(recomputed, committed, head, SUMS) == []


def test_the_sealed_sums_are_the_anchored_ones() -> None:
    from scripts.confirm import run as runner

    assert runner.sums_digest() == SUMS


@pytest.mark.parametrize(
    ("plant", "named"),
    [
        (lambda d: d["analysis"]["cells"]["S1"]["delta"].update(mean=-99.0), "analysis"),
        (lambda d: d["rows"]["N"][7]["synapse"].update(cost=0.0), "rows"),
        (lambda d: d["rows"]["S2"][0].update(seed=1), "rows"),
        (lambda d: d["parts"][3].update(sha256="0" * 64), "parts"),
        (lambda d: d.update(headline="SYNAPSE wins"), "headline"),
        (lambda d: d.pop("shock_did"), "shock_did"),
        (lambda d: d.update(signature="ab" * 48), "signature"),
        (lambda d: d.update(attempt="0" * 32), "attempt"),
        (lambda d: d.update(freeze_c_sums_sha256="0" * 64), "freeze_c_sums_sha256"),
        (lambda d: d.update(commit="cc512e2"), "commit"),
        (lambda d: d.pop("merge_environment"), "merge_environment"),
    ],
)
def test_each_planted_fault_is_named(plant: Any, named: str) -> None:
    recomputed, committed, head = faithful()
    plant(committed)
    assert rc.differences(recomputed, committed, head, SUMS) == [named]


def test_unknown_sums_refuse() -> None:
    recomputed, committed, head = faithful()
    assert rc.differences(recomputed, committed, head, None) == ["freeze_c_sums_sha256"]


def _inputs(tmp_path: Path, document: dict[str, Any]) -> Path:
    path = tmp_path / "map-inputs.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "document",
    [
        {"label": "x", "kind": "rehearse", "parts": "p", "results": "r"},
        {"label": "x", "kind": "attempt", "parts": "p", "results": "r"},
        {"label": "x", "kind": "dry-run", "nonce": "0" * 32, "parts": "p", "results": "r"},
    ],
)
def test_inputs_name_a_dry_run_or_an_attempt_with_its_nonce(
    document: dict[str, Any], tmp_path: Path
) -> None:
    with pytest.raises(SystemExit):
        rc.load_inputs(_inputs(tmp_path, document))


def test_no_parts_refuses(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no parts"):
        rc.load_parts(tmp_path)


def test_a_part_reads_the_same_compressed_or_not(tmp_path: Path) -> None:
    import gzip

    data = b'{"world":"W"}\n'
    (tmp_path / "part-a.json").write_bytes(data.replace(b"\n", b"\r\n"))
    (tmp_path / "part-b.json.gz").write_bytes(gzip.compress(data, mtime=0))
    first, second = rc.load_parts(tmp_path)
    assert first["_sha256"] == second["_sha256"]


def test_an_attempt_s_signature_must_be_drand_s_of_its_round() -> None:
    fixture = json.loads(
        (ROOT / "tests" / "beacon" / "fixtures" / "quicknet-round-34000000.json").read_text(
            encoding="utf-8"
        )
    )
    rc.check_signature(34000000, fixture["signature"])
    flipped = fixture["signature"][:-1] + ("0" if fixture["signature"][-1] != "0" else "1")
    for round_number, signature in ((34714612, fixture["signature"]), (34000000, flipped)):
        with pytest.raises(SystemExit, match="not drand's"):
            rc.check_signature(round_number, signature)


@pytest.mark.parametrize(
    ("change", "named"),
    [
        ({"kind": "attempt", "nonce": "0" * 32}, "archived report"),
        ({}, "archived report"),
        ({"deviations": [{"number": "2"}]}, "each deviation"),
        ({"deviations": "none"}, "each deviation"),
    ],
)
def test_inputs_name_the_report_and_well_formed_deviations(
    change: dict[str, Any], named: str, tmp_path: Path
) -> None:
    document = {"label": "x", "kind": "dry-run", "parts": "p", "results": "r", **change}
    with pytest.raises(SystemExit, match=named):
        rc.load_inputs(_inputs(tmp_path, document))


NONCE = "0123456789abcdef" * 2


def _report(tmp_path: Path, **fields: Any) -> Path:
    path = tmp_path / "report.json"
    path.write_text(json.dumps({"run": 1, "checks": [], **fields}), encoding="utf-8")
    return path


def _attempt(report: Path | None) -> rc.Inputs:
    return rc.Inputs("x", "attempt", NONCE, Path("p"), Path("r"), report=report)


@pytest.mark.parametrize(
    ("fields", "named"),
    [
        ({"mode": "dry-run", "nonce": "", "ok": True}, "report is of mode 'dry-run'"),
        ({"mode": "attempt", "nonce": "f" * 32, "ok": True}, "nonce 'fff+', not this run's"),
        ({"mode": "attempt", "nonce": NONCE}, "neither ok nor not ok"),
        ({"mode": "attempt", "nonce": NONCE, "ok": "yes"}, "neither ok nor not ok"),
    ],
)
def test_only_the_run_s_own_report_says_whether_it_was_checked(
    fields: dict[str, Any], named: str, tmp_path: Path
) -> None:
    with pytest.raises(SystemExit, match=named):
        _attempt(_report(tmp_path, **fields)).checked()


@pytest.mark.parametrize("ok", [True, False])
def test_the_run_s_own_report_says_whether_it_was_checked(ok: bool, tmp_path: Path) -> None:
    assert _attempt(_report(tmp_path, mode="attempt", nonce=NONCE, ok=ok)).checked() is ok
    report = _report(tmp_path, mode="dry-run", nonce="", ok=ok)
    assert rc.Inputs("x", "dry-run", "", Path("p"), Path("r"), report=report).checked() is ok
    with pytest.raises(SystemExit, match="no archived report"):
        _attempt(None).checked()


def test_the_stand_in_s_report_is_its_own_and_passed() -> None:
    assert rc.load_inputs(ROOT / "docs" / "truth" / "proof" / "map-inputs.json").checked() is True
