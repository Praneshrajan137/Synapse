"""Freeze C holds, and its checker catches each planted fault (truth session 6, stage E).

``docs/truth/sealed/check_freeze_c.py`` runs isolated (``-I``) on a copy of every file it reads. The
copy must hold before anything is planted. Each plant then changes one thing in it. Most plants also
rewrite the file's line in ``SHA256SUMS-C``, so the sums still agree and only the item check can
catch the fault. Each plant must turn the checker red, and it must be the named item that fails,
not some other.
"""

from __future__ import annotations

import hashlib
import json
import os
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
    f"{SEALED}/SHA256SUMS-C",
    f"{SEALED}/SHA256SUMS-C.ots",
)
OTS_HEADER = 31 + 2  # the magic bytes, the version, the hash operation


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
    for rel in [*_listed(ROOT), *READS]:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        data = (ROOT / rel).read_bytes()
        target.write_bytes(data if rel.endswith(".ots") else data.replace(b"\r\n", b"\n"))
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


def _write(root: Path, rel: str, data: bytes = b"") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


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
    _write(root, "scripts/confirm/extra.py", b"X = 1\n")


def _plant_scripts_package(root: Path) -> None:
    _write(root, "scripts/__init__.py", b"import os\n")


def _plant_root_shadow(root: Path) -> None:
    _write(root, "json.py", b"loads = None\n")


def _plant_package_beside_frozen(root: Path) -> None:
    _write(root, "synapse_kernel/release/engine/__init__.py", b"")


def _plant_extension_beside_frozen(root: Path) -> None:
    _write(root, "synapse_kernel/release/engine.cpython-311-x86_64-linux-gnu.so", b"\x7fELF")


def _plant_unchecked_bytecode(root: Path) -> None:
    header = b"\xa7\r\r\n" + (1).to_bytes(4, "little") + bytes(8)
    _write(root, "synapse_kernel/challengers/__pycache__/surge.cpython-311.pyc", header)


def _plant_name_escapes(root: Path) -> None:
    sums = root / SEALED / "SHA256SUMS-C"
    sums.write_text(sums.read_text(encoding="utf-8") + "0" * 64 + " *../outside.txt\n")


def _plant_trust_map(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["worlds"]["W"]["trust"] = {"P/surge": "surge_today", "P/calm": "sensing"}

    _edit_json(root, f"{SEALED}/freeze-c.json", change)


def _plant_params_kappa(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["surge_today_kappa"][0][0] += 0.5  # one item's kappa, one part of the day

    _edit_json(root, "docs/truth/composition/params-W.json", change)


def _plant_kappa_counts(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["replicate_evaluations"] += 1

    _edit_json(root, "docs/truth/composition/kappa-supply-W.json", change)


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


def _plant_instruments_in_d1(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["seeds_k"] = [64, 127]

    _edit_json(root, "docs/truth/challengers/instruments.json", change)


def _plant_measurement_on_validation(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["seeds_k"] = [32, 63]

    _edit_json(root, "docs/truth/challengers/measure-d1-W.json", change)


def _plant_power_off_validation(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["rule"] = doc["rule"].replace("(k 32-63)", "(k 64-95)")

    _edit_json(root, "docs/truth/composition/power.json", change)


def _plant_dry_run_code(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["code"]["all"] = "0" * 64

    _edit_json(root, "docs/truth/composition/dry-run-W.json", change)


def _plant_no_per_item(root: Path) -> None:
    def change(doc: Any) -> None:
        del doc["per_item"]

    _edit_json(root, "docs/truth/composition/dry-run-W-d1.json", change)


def _plant_dry_run_off_runner(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["parts"][0]["environment"]["github"]["GITHUB_RUN_ID"] = None

    _edit_json(root, "docs/truth/composition/dry-run-W.json", change)


def _plant_dry_run_numpy(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["parts"][0]["environment"]["numpy"] = "2.4.6"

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


def _plant_defect_tests(root: Path) -> None:
    def change(doc: Any) -> None:
        doc["defect_tests"].pop()

    _edit_json(root, f"{SEALED}/freeze-c.json", change)


def _plant_ots_of_other_sums(root: Path) -> None:
    path = root / SEALED / "SHA256SUMS-C.ots"
    data = bytearray(path.read_bytes())
    data[OTS_HEADER] ^= 0xFF
    path.write_bytes(bytes(data))


@pytest.mark.parametrize(
    ("plant", "item"),
    [
        (_plant_code_byte, "is not freeze C's"),
        (_plant_added_module, "the frozen code trees hold nothing"),
        (_plant_scripts_package, "nothing unfrozen can stand in"),
        (_plant_root_shadow, "nothing unfrozen can stand in"),
        (_plant_package_beside_frozen, "nothing unfrozen can stand in"),
        (_plant_extension_beside_frozen, "nothing unfrozen can stand in"),
        (_plant_unchecked_bytecode, "nothing unfrozen can stand in"),
        (_plant_name_escapes, "a plain path inside the repository"),
        (_plant_trust_map, "its trust map (W)"),
        (_plant_params_kappa, "the kappa table and its evaluation counts (kappa-surge_today-W"),
        (_plant_kappa_counts, "the kappa table and its evaluation counts (kappa-supply-W"),
        (_plant_power_delta, "s_c and n_c"),
        (_plant_round, "the confirmatory round"),
        (_plant_fit_on_validation, "fitted on exploratory seeds only"),
        (_plant_instruments_in_d1, "fitted on exploratory seeds only"),
        (_plant_measurement_on_validation, "fitted on exploratory seeds only"),
        (_plant_power_off_validation, "fitted on exploratory seeds only"),
        (_plant_dry_run_code, "the challenger code the dry run ran"),
        (_plant_no_per_item, "could not be read"),
        (_plant_dry_run_off_runner, "the dry run, on D3"),
        (_plant_dry_run_numpy, "the numpy version"),
        (_plant_chain, "chained to PREREG-1's seal"),
        (_plant_numpy, "the numpy version"),
        (_plant_runner_round, "the runner and its attempt rule"),
        (_plant_defect_tests, "the tests that define a defect"),
        (_plant_ots_of_other_sums, "the OpenTimestamps proof is of these sums"),
    ],
)
def test_the_checker_catches_each_plant(
    copy: Path, plant: Callable[[Path], None], item: str
) -> None:
    plant(copy)
    done = _check(copy)
    assert done.returncode == 1, done.stdout + done.stderr
    failing = [line for line in done.stdout.splitlines() if line.startswith("FAIL")]
    assert any(item in line for line in failing), done.stdout


def test_a_link_under_a_closed_tree_is_caught(copy: Path) -> None:
    target = copy / "synapse_kernel" / "challengers" / "composition.py"
    link = copy / "scripts" / "confirm" / "linked.py"
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("this machine cannot make a symbolic link")
    done = _check(copy)
    assert done.returncode == 1
    assert "links:" in done.stdout or "the frozen code trees" in done.stdout


def test_the_frozen_tests_are_listed() -> None:
    listed = _listed(ROOT)
    assert "tests/confirm/test_freeze_c.py" in listed
    assert "tests/kernel/__init__.py" in listed
    assert any(rel.startswith("tests/kernel/proof/") for rel in listed)
    assert any(rel.startswith("tests/kernel/challengers/") for rel in listed)
