"""``synapse_web.frozen``: freeze W's run-time check on every Python (truth session 8, F-73).

Each case runs in a fresh, isolated interpreter (``-I``), because the frozen check compares the
kernel's bindings with their state when ``integrity`` was first imported, and a planted change
must not leak into another test. On CPython 3.11 the frozen check and this one must agree on every
case but one: after an object of a frozen class is copied, which writes ``copyreg``'s cache onto
its class (F-88). From 3.12 the frozen one refuses a clean kernel and this one must not.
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


INCUMBENT_CACHE = "synapse_kernel.release.incumbent.Incumbent.__slotnames__"


def test_the_cache_that_copying_writes_is_accepted_at_copyregs_own_value() -> None:
    """F-88: Play's advice deep-copies the incumbent, and Python then caches its slot names.

    The cache is an empty list on ``Incumbent``, which has no slots. A check run after Play in the
    same interpreter refused a clean kernel with "was added". This check accepts the cache at
    exactly the value ``copyreg`` computes. The frozen one, which never ran beside copying code,
    refuses it on 3.11.
    """
    from synapse_kernel.release import integrity

    result = _run(
        "import copy\n"
        "from synapse_kernel.release import incumbent\n"
        "copy.deepcopy(object.__new__(incumbent.Incumbent))\n"
        "assert incumbent.Incumbent.__dict__['__slotnames__'] == []\n"
    )
    assert result["sibling"] == f"pass {len(integrity.read_sums())}"
    if sys.version_info < (3, 12):
        assert result["frozen"] == f"refuse {INCUMBENT_CACHE} was added in memory after import"


@pytest.mark.parametrize("value", ["['planted']", "()", "('x',)", "[None]"])
def test_a_cache_planted_at_any_other_value_is_refused(value: str) -> None:
    plant = f"incumbent.Incumbent.__slotnames__ = {value}\n"
    result = _run("from synapse_kernel.release import incumbent\n" + plant)
    assert result["sibling"] == f"refuse {INCUMBENT_CACHE} was added in memory after import"


def test_slot_names_are_what_copyreg_computes() -> None:
    """The check's own computation equals ``copyreg._slotnames`` on every shape of ``__slots__``."""
    import copyreg

    from synapse_web.frozen import slot_names

    class Plain:
        pass

    class One:
        __slots__ = "a"

    class Two(One):
        __slots__ = ("b", "__c", "__dict__", "__weakref__")

    class _Mangled:
        __slots__ = ("__d",)

    class ___:  # noqa: N801 (a name of underscores only, which Python does not mangle with)
        __slots__ = ("__e",)

    for cls in (Plain, One, Two, _Mangled, ___):
        mine = slot_names(cls)
        assert "__slotnames__" not in cls.__dict__  # computed without writing the cache
        assert mine == copyreg._slotnames(cls)  # type: ignore[attr-defined]
    assert slot_names(Two) == ["b", "_Two__c", "a"]


def test_only_a_list_of_plain_names_counts_as_the_cache() -> None:
    """A planted value that only compares equal to the names is refused (F-88)."""
    from synapse_web.frozen import cached_by_copyreg

    class Slotted:
        __slots__ = ("a",)

    class Lying(str):
        """Compares equal to every name, while its own text is another."""

        def __eq__(self, other: object) -> bool:
            return True

        __hash__ = str.__hash__

    key = "m.Slotted.__slotnames__"
    for value, accepted in (
        (["a"], True),
        (("a",), False),
        ([Lying("b")], False),
        (["b"], False),
        ([], False),
    ):
        assert cached_by_copyreg(key, {"m.Slotted": Slotted, key: value}) is accepted, value
    other = "m.Slotted.other"
    assert not cached_by_copyreg(other, {"m.Slotted": Slotted, other: ["a"]})
    assert not cached_by_copyreg(key, {"m.Slotted": object(), key: []})  # its owner is no class
