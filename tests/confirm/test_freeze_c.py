"""Freeze C holds, and its checker catches each planted fault (truth session 6, stage E).

``docs/truth/sealed/check_freeze_c.py`` runs on a copy of every file it reads. The copy must hold
before anything is planted. Each plant then changes one thing in it. Most plants also rewrite the
file's line in ``SHA256SUMS-C``, so the sums still agree and only the item check can catch the
fault. Each plant must turn the checker red.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parents[2]
SEALED = "docs/truth/sealed"
#: Files the checker reads beyond those its sums list.
READS = (
    "synapse_kernel/worlds/release_world.json",
    "synapse_kernel/worlds/release_world_d1.json",
    "docs/truth/world/incumbent-report.json",
    "docs/truth/world/incumbent-report-d1.json",
)


def _check(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(root / SEALED / "check_freeze_c.py")],
        capture_output=True,
        text=True,
        check=False,
    )


def _listed(root: Path) -> list[str]:
    lines = (root / SEALED / "SHA256SUMS-C").read_text(encoding="utf-8").splitlines()
    return [line.split(maxsplit=1)[1].lstrip("*") for line in lines if line.strip()]


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    for rel in [*_listed(ROOT), *READS, f"{SEALED}/SHA256SUMS-C"]:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / rel).read_bytes().replace(b"\r\n", b"\n"))
    clean = _check(tmp_path)
    assert clean.returncode == 0, "the clean copy must hold first:\n" + clean.stdout
    return tmp_path


def _rehash(root: Path, rel: str) -> None:
    """Rewrite ``rel``'s line in the copy's sums, so only an item check can catch the plant."""
    sums = root / SEALED / "SHA256SUMS-C"
    digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
    lines = [
        f"{digest} *{rel}" if line.endswith(f"*{rel}") else line
        for line in sums.read_text(encoding="utf-8").splitlines()
    ]
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _edit_json(root: Path, rel: str, change: Callable[[Any], None]) -> None:
    path = root / rel
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    _rehash(root, rel)


def test_freeze_c_holds() -> None:
    done = _check(ROOT)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "OK freeze C holds" in done.stdout


def test_a_clean_copy_holds(copy: Path) -> None:
    """The fixture checks it, so every plant below starts from a copy that holds."""
    assert (copy / SEALED / "SHA256SUMS-C").is_file()


def _plant_code_byte(root: Path) -> None:
    path = root / "synapse_kernel/challengers/composition.py"
    path.write_bytes(path.read_bytes() + b"\n")


def _plant_added_module(root: Path) -> None:
    (root / "scripts/confirm/extra.py").write_text("X = 1\n", encoding="utf-8")


def _plant_trust_map(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["worlds"]["W"]["trust"] = {"P/surge": "surge_today", "P/calm": "sensing"}

    _edit_json(root, f"{SEALED}/freeze-c.json", change)


def _plant_power_delta(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["worlds"]["W"]["S1"]["deltas"][0] += 1.0

    _edit_json(root, "docs/truth/composition/power.json", change)


def _plant_round(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["round"] = 34714613

    _edit_json(root, f"{SEALED}/freeze-c.json", change)


def _plant_fit_on_validation(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["seeds"]["k"] = [0, 40]

    _edit_json(root, "docs/truth/composition/kappa-surge_today-W.json", change)


def _plant_dry_run_code(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["code"]["all"] = "0" * 64

    _edit_json(root, "docs/truth/composition/dry-run-W.json", change)


def _plant_no_per_item(root: Path) -> None:
    def change(doc: Any) -> None:
        del doc["per_item"]

    _edit_json(root, "docs/truth/composition/dry-run-W-d1.json", change)


def _plant_chain(root: Path) -> None:
    path = root / SEALED / "SHA256SUMS-W"
    path.write_bytes(path.read_bytes() + b"\n")
    _rehash(root, f"{SEALED}/SHA256SUMS-W")


def _plant_numpy(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["numpy"]["version"] = "2.4.5"

    _edit_json(root, f"{SEALED}/freeze-c.json", change)


def _plant_runner_round(root: Path) -> None:
    rel = "scripts/confirm/run.py"
    path = root / rel
    path.write_text(
        path.read_text(encoding="utf-8").replace("ROUND = 34714612\n", "ROUND = 34714613\n"),
        encoding="utf-8",
    )
    _rehash(root, rel)


@pytest.mark.parametrize(
    "plant",
    [
        _plant_code_byte,
        _plant_added_module,
        _plant_trust_map,
        _plant_power_delta,
        _plant_round,
        _plant_fit_on_validation,
        _plant_dry_run_code,
        _plant_no_per_item,
        _plant_chain,
        _plant_numpy,
        _plant_runner_round,
    ],
)
def test_the_checker_catches_each_plant(copy: Path, plant: Callable[[Path], None]) -> None:
    plant(copy)
    done = _check(copy)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "FAIL" in done.stdout


def test_the_frozen_tests_are_listed() -> None:
    listed = _listed(ROOT)
    assert "tests/confirm/test_freeze_c.py" in listed
    assert any(rel.startswith("tests/kernel/proof/") for rel in listed)
    assert any(rel.startswith("tests/kernel/challengers/") for rel in listed)
