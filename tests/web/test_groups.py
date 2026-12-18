"""Each page's file group holds every repository module its Python can import (truth session 8).

Play's first browser run hung at "Preparing the next decision": its group lacked
``synapse_contest``, which ``synapse_web/play.py`` imports, and the page swallowed the error. So
here each page's entry modules are followed as the exactness guard follows code (deferred and
dynamic imports, and every package initializer an import runs), and the files they can import
must all be in the group the assembler serves for that page.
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


def test_every_group_has_its_entries() -> None:
    groups = assemble.page_groups("HEAD")
    assert set(ENTRIES) <= set(groups)
    for group, entries in ENTRIES.items():
        assert set(entries) <= set(groups[group]), group


def test_each_pages_group_holds_its_import_closure() -> None:
    groups = assemble.page_groups("HEAD")
    for group, entries in ENTRIES.items():
        lacking = sorted(import_closure(entries) - set(groups[group]))
        assert not lacking, f"the {group} group lacks {lacking}"


def test_a_group_without_the_contest_program_is_caught() -> None:
    """The negative control: Play's group as it was before its repair."""
    store = set(assemble.page_groups("HEAD")["store"])
    before = {path for path in store if not path.startswith("synapse_contest/")}
    lacking = import_closure(ENTRIES["store"]) - before
    # Play runs the contest's day-by-day engine (and its package initializer), not its world.
    assert lacking == {"synapse_contest/__init__.py", "synapse_contest/engine.py"}
