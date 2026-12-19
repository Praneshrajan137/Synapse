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

import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.web import assemble
from tests.kernel.test_exactness_closure import imported_but_unscanned

if TYPE_CHECKING:
    from collections.abc import Iterable

ROOT = Path(__file__).resolve().parents[2]
#: Each group's entry modules: what its pages' worker runs.
ENTRIES: dict[str, tuple[str, ...]] = {
    "parity": ("synapse_web/parity.py",),
    "budget": ("synapse_web/budget.py",),
    "play": ("synapse_web/play.py",),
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


#: Each page's script, and the module its worker runs for that page.
PAGES: dict[str, tuple[str, str]] = {
    "parity": ("web/parity/parity.mjs", "synapse_web/parity.py"),
    "budget": ("web/budget/budget.mjs", "synapse_web/budget.py"),
    "play": ("web/play/play.mjs", "synapse_web/play.py"),
    "contest": ("web/contest/contest.mjs", "synapse_web/contest.py"),
    "proof": ("web/proof/proof.mjs", "synapse_web/proofmap.py"),
}


def booted_group(script: str) -> str:
    """The group a page's script boots: the ``group`` of its one ``startEngine`` call."""
    found: list[str] = re.findall(r"startEngine\(\{\s*group:\s*'([a-z]+)'", script)
    assert len(found) == 1, f"a page boots exactly one group, by a literal name: {found}"
    return found[0]


def test_each_page_boots_a_group_of_exactly_its_own_python() -> None:
    """A page verifies, and so depends on, every file of the group it boots (truth session 8, F-97).

    A group shared by two pages made each depend on the other's files: a Play-only file that failed
    verification also stopped Budget, and the CI job that writes Budget's timing record
    (CodeRabbit on #166). Each page now boots a group of exactly its own worker's Python.
    """
    groups = assemble.page_groups("HEAD")
    data = sealed_listed()
    assert {page for page in PAGES} == {
        p.parent.name
        for p in (ROOT / "web").glob("*/*.mjs")
        if p.parent.name not in {"engine", "tests", "node_modules"}
        and p.name == f"{p.parent.name}.mjs"
    }
    for page, (script, entry) in PAGES.items():
        group = booted_group((ROOT / script).read_text(encoding="utf-8"))
        lacking, extra = python_mismatch(set(groups[group]), (entry,), data)
        assert not lacking, f"the {page} page boots {group!r}, which lacks {lacking}"
        assert not extra, (
            f"the {page} page boots {group!r}, which holds another page's Python: {extra}"
        )


def test_a_page_booting_a_shared_group_is_caught() -> None:
    """The negative control: a page that boots a group holding another page's code is reported."""
    assert booted_group("const e = startEngine({\n  group: 'play',\n  onProgress });") == "play"
    planted = set(assemble.page_groups("HEAD")["play"]) | {"synapse_web/budget.py"}
    lacking, extra = python_mismatch(planted, ("synapse_web/play.py",), sealed_listed())
    assert lacking == []
    assert extra == ["synapse_web/budget.py"]


def test_a_group_without_the_contest_program_is_caught() -> None:
    """The negative control: Play's group as it was before its repair."""
    play = set(assemble.page_groups("HEAD")["play"])
    before = {path for path in play if not path.startswith("synapse_contest/")}
    lacking = import_closure(ENTRIES["play"]) - before
    # Play runs the contest's day-by-day engine (and its package initializer), not its world.
    assert lacking == {"synapse_contest/__init__.py", "synapse_contest/engine.py"}


def test_a_group_holding_another_pages_code_is_caught() -> None:
    """The negative control for the other direction: Play's group with code it cannot run."""
    play = set(assemble.page_groups("HEAD")["play"])
    planted = play | {"synapse_web/parity.py", "synapse_contest/run.py"}
    lacking, extra = python_mismatch(planted, ENTRIES["play"], sealed_listed())
    assert lacking == []
    assert extra == ["synapse_contest/run.py", "synapse_web/parity.py"]


#: The workflow that runs the pages in three browsers (truth session 8, F-91).
WORKFLOW = ROOT / ".github" / "workflows" / "web.yml"


def trigger_paths(text: str) -> dict[str, list[str]]:
    """The ``paths`` patterns of each event under the workflow's ``on:``, as written.

    A reader for this one file's shape, so that the native job needs no YAML library: two-space
    events, four-space keys, six-space quoted patterns. It refuses a shape it does not know, so a
    rewritten file cannot pass the check by yielding nothing.

    Raises:
        ValueError: No ``on:`` block, or an event whose ``paths:`` list holds no pattern.
    """
    _, found, rest = text.partition("\non:\n")
    if not found:
        raise ValueError("the workflow has no top-level on: block")
    block = rest.split("\njobs:", 1)[0]
    out: dict[str, list[str]] = {}
    event = ""
    listing = False
    for line in block.splitlines():
        if match := re.fullmatch(r"  ([a-z_]+):\s*", line):
            event, listing = match.group(1), False
        elif re.fullmatch(r"    paths:\s*", line):
            listing = True
            out[event] = []
        elif listing and (match := re.fullmatch(r'      - "([^"]+)"\s*', line)):
            out[event].append(match.group(1))
        elif re.match(r"    \S", line):
            listing = False
    if not out or not all(out.values()):
        raise ValueError(f"the workflow's paths lists could not be read: {out}")
    return out


def matches(path: str, pattern: str) -> bool:
    """Whether GitHub's path filter ``pattern`` selects ``path``: ``**`` crosses folders, ``*``
    does not."""
    regex = re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.fullmatch(regex, path) is not None


def uncovered(paths: Iterable[str], patterns: Iterable[str]) -> list[str]:
    """The paths no pattern selects, in order."""
    chosen = tuple(patterns)
    return sorted(path for path in paths if not any(matches(path, p) for p in chosen))


def test_the_browser_tests_run_on_every_file_a_page_loads() -> None:
    """A change to any file a page loads runs the pages in three browsers (truth session 8, F-91).

    The workflow's trigger was a list of folders. Eleven files the pages load matched none of them,
    so a pull request that changed only one of them, such as the round the contest page checks or
    the package parity imports, would never have run the pages it could break.
    """
    triggers = trigger_paths(WORKFLOW.read_text(encoding="utf-8"))
    assert set(triggers) == {"pull_request", "push"}, triggers
    loaded = set().union(*assemble.page_groups("HEAD").values())
    for event, patterns in triggers.items():
        missed = uncovered(loaded, patterns)
        assert not missed, f"web.yml's {event} trigger misses files a page loads (F-91): {missed}"


def test_a_file_outside_the_trigger_is_caught() -> None:
    """The negative control: the reader finds both events, and a planted path no pattern selects
    is reported, while one under a ``**`` folder and an exact path are not."""
    text = (
        'name: x\non:\n  pull_request:\n    paths:\n      - "web/**"\n      # a comment\n'
        '      - "scripts/kernel/bench.py"\n  push:\n    branches: [main]\n    paths:\n'
        '      - "web/**"\n  workflow_dispatch:\n\njobs:\n'
    )
    triggers = trigger_paths(text)
    assert triggers == {
        "pull_request": ["web/**", "scripts/kernel/bench.py"],
        "push": ["web/**"],
    }
    planted = ["web/play/play.mjs", "scripts/kernel/bench.py", "tests/beacon/fixtures/round.json"]
    assert uncovered(planted, triggers["pull_request"]) == ["tests/beacon/fixtures/round.json"]
    assert uncovered(planted, triggers["push"]) == [
        "scripts/kernel/bench.py",
        "tests/beacon/fixtures/round.json",
    ]
    for unreadable in ("name: x\njobs:\n", "name: x\non:\n  push:\n    paths:\njobs:\n"):
        with pytest.raises(ValueError):
            trigger_paths(unreadable)
