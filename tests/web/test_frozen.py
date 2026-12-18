"""``synapse_web.frozen``: freeze W's run-time check on every Python (truth session 8, F-73).

Each case runs in a fresh, isolated interpreter (``-I``), because the frozen check compares the
kernel's bindings with their state when ``integrity`` was first imported, and a planted change
must not leak into another test. On CPython 3.11 the frozen check and this one must agree on every
case; from 3.12 the frozen one refuses a clean kernel and this one must not.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRELUDE = (
    "import sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from synapse_kernel.release import integrity\n"
    "from synapse_web import frozen\n"
)
REPORT = (
    "for name, check in (('frozen', integrity.assert_frozen), ('sibling', frozen.assert_frozen)):\n"
    "    try:\n"
    "        print(name, 'pass', check())\n"
    "    except integrity.FrozenKernelError as exc:\n"
    "        print(name, 'refuse', exc)\n"
)


def _run(plant: str) -> dict[str, str]:
    done = subprocess.run(
        [sys.executable, "-I", "-c", PRELUDE + plant + REPORT, str(ROOT)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return dict(line.split(" ", 1) for line in done.stdout.splitlines())


def test_a_clean_kernel_passes_the_check_with_every_frozen_file() -> None:
    from synapse_kernel.release import integrity

    result = _run("")
    assert result["sibling"] == f"pass {len(integrity.read_sums())}"
    if sys.version_info >= (3, 12):
        # F-73: the frozen check refuses a clean kernel from 3.12, right after import.
        assert result["frozen"] == (
            "refuse synapse_kernel.release.engine.ReleasePolicy.__protocol_attrs__ was changed in "
            "place in memory after import"
        )
    else:
        assert result["frozen"] == result["sibling"]


PLANTS = {
    "replaced": (
        "from synapse_kernel.release import objective\n"
        "objective.replicate_costs = lambda *a, **k: None\n",
        "synapse_kernel.release.objective.replicate_costs was replaced in memory after import",
    ),
    "added": (
        "from synapse_kernel.release import engine\nengine.planted = 1\n",
        "synapse_kernel.release.engine.planted was added in memory after import",
    ),
    "a default changed in place": (
        "from pathlib import Path\n"
        "from synapse_kernel.release import world\n"
        "world.load_release_world.__defaults__ = (Path('elsewhere.json'),)\n",
        "synapse_kernel.release.world.load_release_world was changed in place in memory "
        "after import",
    ),
}


@pytest.mark.parametrize("name", sorted(PLANTS))
def test_a_planted_change_in_memory_is_refused(name: str) -> None:
    plant, message = PLANTS[name]
    result = _run(plant)
    assert result["sibling"] == f"refuse {message}"
    if sys.version_info < (3, 12):
        assert result["frozen"] == result["sibling"]


@pytest.mark.skipif(sys.version_info < (3, 12), reason="3.11's Protocols hold no set to change")
def test_a_set_changed_in_place_is_still_refused() -> None:
    """Comparing sets by value must not blind the check to a set that really changed."""
    result = _run(
        "from synapse_kernel.release import engine\n"
        "engine.ReleasePolicy.__protocol_attrs__.add('planted')\n"
    )
    assert result["sibling"] == (
        "refuse synapse_kernel.release.engine.ReleasePolicy.__protocol_attrs__ was changed in "
        "place in memory after import"
    )


def test_a_frozen_file_changed_on_disk_is_refused(tmp_path: Path) -> None:
    from synapse_kernel.release import integrity
    from synapse_web import frozen

    listed = integrity.read_sums()
    for name in listed:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    victim = "synapse_kernel/release/objective.py"
    (tmp_path / victim).write_bytes((tmp_path / victim).read_bytes() + b"# planted\n")
    with pytest.raises(integrity.FrozenKernelError, match=f"frozen file {victim}: sha256"):
        frozen.assert_frozen(root=tmp_path)


def test_sets_are_compared_by_value_and_everything_else_as_the_frozen_check_does() -> None:
    import numpy as np

    from synapse_kernel.release import integrity
    from synapse_web.frozen import same

    assert same((frozenset({"a", "b"}),), (frozenset({"b", "a"}),))
    assert not same((frozenset({"a"}),), (frozenset({"a", "b"}),))
    assert not integrity._same((frozenset({"a"}),), (frozenset({"a"}),))  # F-73's cause
    for kept, now in (
        ((1, "x"), (1, "x")),
        ((1, "x"), (1, "y")),
        ((np.arange(3),), (np.arange(3),)),
        ((np.arange(3),), (np.arange(4),)),
        ((object(),), (object(),)),
    ):
        assert same(kept, now) is integrity._same(kept, now)
