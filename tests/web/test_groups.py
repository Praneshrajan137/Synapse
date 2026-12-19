"""Each page's file group holds exactly the repository Python its worker can run (truth session 8).

Play's first browser run hung at "Preparing the next decision": its group lacked
``synapse_contest``, which ``synapse_web/play.py`` imports, and the page swallowed the error. So
here each page's entry modules are followed as the exactness guard follows code (deferred and
dynamic imports, and every package initializer an import runs), and the files they can import
must all be in the group the assembler serves for that page.

The other direction matters too (CodeRabbit on #166). A page refuses to boot when any file of its
group is missing or differs. A group that held every module under ``synapse_web`` made the parity
page depend on Play's code, which it never runs. So a group's Python outside the kernel must be no
more than that closure either. Two kinds of other Python are expected: the kernel's whole tree,
loaded so that its tree id is checked by content, and the files a sealed sums list names, which
the run-time checks read as data.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from scripts.web import assemble
from tests.kernel.test_exactness_closure import imported_but_unscanned

if TYPE_CHECKING:
    from collections.abc import Iterable

ROOT = Path(__file__).resolve().parents[2]
#: Each group's entry modules: what its pages' worker runs.
ENTRIES: dict[str, tuple[str, ...]] = {
    "parity": ("synapse_web/parity.py",),
    "store": ("synapse_web/budget.py", "synapse_web/play.py"),
    "contest": ("synapse_web/contest.py",),
    "proof": ("synapse_web/proofmap.py",),
}
#: The module ``web/engine/worker.mjs`` runs first on every page, before the page's own.
BOOT = "synapse_web/boot.py"


def import_closure(entries: Iterable[str], root: Path = ROOT) -> set[str]:
    """Every repository file the entries can import, by the guard's rule, to a fixed point."""
    found = set(entries)
    while True:
        edges = imported_but_unscanned(sorted(found), root)
        unsettled = [edge for edge in edges if "literals do not settle" in edge]
        assert not unsettled, f"an import no literal settles: {unsettled}"
        new = {edge.split(" -> ", 1)[1] for edge in edges} - found
        if not new:
            return found
        found |= new


def sealed_listed(rev: str = "HEAD") -> set[str]:
    """Every file a sealed sums list names: the run-time checks read these as data."""
    blobs = assemble.read_blobs(rev, assemble.SEALED)
    return {path for sums in assemble.SEALED for path in assemble._sums_paths(blobs, sums)}


def python_mismatch(
    group: set[str], entries: Iterable[str], data: set[str]
) -> tuple[list[str], list[str]]:
    """What a group lacks of its worker's import closure, and the Python outside the kernel that
    it holds beyond that closure and the sealed lists."""
    closure = import_closure((BOOT, *entries))
    lacking = sorted(closure - group)
    held = {p for p in group if p.endswith(".py") and not p.startswith(f"{assemble.KERNEL}/")}
    return lacking, sorted(held - closure - data)


def test_every_group_declares_what_its_worker_runs() -> None:
    """A new group cannot skip the next test: it must name its entry modules here."""
    groups = assemble.page_groups("HEAD")
    assert set(ENTRIES) == set(groups)
    for group, entries in ENTRIES.items():
        assert {BOOT, *entries} <= set(groups[group]), group


def test_each_pages_group_holds_exactly_the_python_its_worker_can_run() -> None:
    groups = assemble.page_groups("HEAD")
    data = sealed_listed()
    for group, entries in ENTRIES.items():
        lacking, extra = python_mismatch(set(groups[group]), entries, data)
        assert not lacking, f"the {group} group lacks {lacking}"
        assert not extra, f"the {group} group holds Python its worker cannot run: {extra}"


def test_a_group_without_the_contest_program_is_caught() -> None:
    """The negative control: Play's group as it was before its repair."""
    store = set(assemble.page_groups("HEAD")["store"])
    before = {path for path in store if not path.startswith("synapse_contest/")}
    lacking = import_closure(ENTRIES["store"]) - before
    # Play runs the contest's day-by-day engine (and its package initializer), not its world.
    assert lacking == {"synapse_contest/__init__.py", "synapse_contest/engine.py"}


def test_a_group_holding_another_pages_code_is_caught() -> None:
    """The negative control for the other direction: the store group with code it cannot run."""
    store = set(assemble.page_groups("HEAD")["store"])
    planted = store | {"synapse_web/parity.py", "synapse_contest/run.py"}
    lacking, extra = python_mismatch(planted, ENTRIES["store"], sealed_listed())
    assert lacking == []
    assert extra == ["synapse_contest/run.py", "synapse_web/parity.py"]
