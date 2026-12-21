"""Every checkout in every workflow names the commit its run reports on (truth session 8, F-132).

A job tests what it checks out, and reports the result on the event's commit. A branch name is
resolved when the step runs, and in this repository (``actions/checkout``'s ``repository``
defaults to ``github.repository``). So a push made after the event is tested and reported on the
event's commit, and a fork's pull request is tested on whatever this repository holds under the
fork's branch name: its ``main`` is this repository's ``main``. The visual gate checked out
``github.head_ref`` so (F-132, found by reading in truth session 8's census of cause 9).

So a checkout names a commit, in one of the forms reviewed below, and any other form is refused
by name until it is reviewed. A branch name is refused outright. In a workflow that runs with the
base repository's rights (``pull_request_target``, ``workflow_run``), the pull request's head is
refused too: checking it out there runs a pull request's code with those rights.

The workflows are read as YAML from the working tree; nothing is executed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

import pytest
import yaml

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
WORKFLOWS: Final[Path] = ROOT / ".github" / "workflows"

#: Each ref form the workflows' checkouts use, and the commit it names. A new form is refused
#: until it is reviewed and added here with the commit it names.
REVIEWED: Final[dict[str | None, str]] = {
    None: "the event's own commit: a pull request's merge commit, or a push's or a tag's commit",
    "${{ github.event.pull_request.head.sha }}": "the pull request's head commit",
    "${{ github.event.pull_request.head.sha || github.sha }}": (
        "the pull request's head commit, or the event's own commit on any other event"
    ),
}

#: A context that names a branch or another moving ref, never a commit.
BRANCH: Final[re.Pattern[str]] = re.compile(
    r"github\.(?:head_ref|base_ref|ref_name|ref)(?![\w.])"
    r"|\.(?:head|base)\.ref(?![\w.])"
    r"|workflow_run\.head_branch(?![\w.])"
)

#: Events whose runs hold the base repository's rights while a pull request is their subject.
PRIVILEGED: Final[frozenset[str]] = frozenset({"pull_request_target", "workflow_run"})


def events(workflow: dict[object, object]) -> set[str]:
    """The events a workflow runs on. YAML 1.1 reads a bare ``on`` key as ``True``."""
    on = workflow.get("on", workflow.get(True))
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return {str(event) for event in on}
    if isinstance(on, dict):
        return {str(event) for event in on}
    return set()


def checkouts(workflow: dict[object, object]) -> list[tuple[str, str | None, str | None]]:
    """Each ``actions/checkout`` step: its job, its ``ref`` and its ``repository``."""
    found: list[tuple[str, str | None, str | None]] = []
    jobs = workflow.get("jobs")
    for job_id, job in (jobs if isinstance(jobs, dict) else {}).items():
        steps = job.get("steps") if isinstance(job, dict) else None
        for step in steps if isinstance(steps, list) else []:
            uses = step.get("uses") if isinstance(step, dict) else None
            if isinstance(uses, str) and uses.split("@")[0] == "actions/checkout":
                given = step.get("with")
                given = given if isinstance(given, dict) else {}
                ref, repository = given.get("ref"), given.get("repository")
                found.append(
                    (
                        str(job_id),
                        None if ref is None else str(ref),
                        None if repository is None else str(repository),
                    )
                )
    return found


def problems(name: str, text: str) -> list[str]:
    """Every checkout in one workflow that does not name the commit its run reports on."""
    workflow = yaml.safe_load(text)
    if not isinstance(workflow, dict):
        return [f"{name} is not a workflow"]
    privileged = sorted(events(workflow) & PRIVILEGED)
    found: list[str] = []
    for job, ref, repository in checkouts(workflow):
        where = f"{name}::{job}"
        if repository is not None:
            found.append(f"{where} checks out another repository, {repository!r}: review it")
        if ref is not None and BRANCH.search(ref):
            found.append(
                f"{where} checks out {ref!r}, a branch name: it moves, and it resolves in this"
                " repository, so check out the commit the run reports on (F-132)"
            )
        elif ref not in REVIEWED:
            found.append(f"{where} checks out {ref!r}, a ref form this guard has not reviewed")
        if privileged and ref is not None and "pull_request.head" in ref:
            found.append(
                f"{where} checks out the pull request's head in a workflow on {privileged}, which"
                " runs it with the base repository's rights"
            )
    return found


def test_every_checkout_names_the_commit_its_run_reports_on() -> None:
    names = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))
    texts = {path.name: path.read_text(encoding="utf-8") for path in names}
    total = sum(len(checkouts(yaml.safe_load(text))) for text in texts.values())
    assert total > 50, f"the reader found only {total} checkouts: it reads no workflow"
    assert [p for name, text in texts.items() for p in problems(name, text)] == []


PLANTED = """\
name: planted
on: {on}
jobs:
  planted:
    runs-on: ubuntu-latest
    steps:
      - uses: {uses}
        with:
{given}
"""


@pytest.mark.parametrize(
    ("on", "uses", "given", "refusal"),
    [
        ("pull_request", "actions/checkout@v4", "ref: ${{ github.head_ref }}", "a branch name"),
        ("pull_request", "actions/checkout@v5", "ref: ${{ github.head_ref }}", "a branch name"),
        (
            "pull_request",
            "actions/checkout@v4",
            "ref: ${{ github.event.pull_request.head.ref }}",
            "a branch name",
        ),
        ("push", "actions/checkout@v4", "ref: ${{ github.ref_name }}", "a branch name"),
        ("push", "actions/checkout@v4", "ref: ${{ github.ref }}", "a branch name"),
        (
            "workflow_run",
            "actions/checkout@v4",
            "ref: ${{ github.event.workflow_run.head_branch }}",
            "a branch name",
        ),
        ("workflow_call", "actions/checkout@v4", "ref: ${{ github.head_ref }}", "a branch name"),
        ("pull_request", "actions/checkout@v4", "ref: main", "has not reviewed"),
        ("workflow_dispatch", "actions/checkout@v4", "ref: ${{ inputs.ref }}", "has not reviewed"),
        ("pull_request", "actions/checkout@v4", "repository: someone/else", "another repository"),
        (
            "pull_request_target",
            "actions/checkout@v4",
            "ref: ${{ github.event.pull_request.head.sha }}",
            "with the base repository's rights",
        ),
        (
            "[pull_request, workflow_run]",
            "actions/checkout@v4",
            "ref: ${{ github.event.pull_request.head.sha || github.sha }}",
            "with the base repository's rights",
        ),
    ],
)
def test_a_checkout_that_names_no_reported_commit_is_refused(
    on: str, uses: str, given: str, refusal: str
) -> None:
    """Each planted checkout is refused, and by the reason it was planted for."""
    text = PLANTED.format(on=on, uses=uses, given=" " * 10 + given)
    found = problems("planted.yml", text)
    assert len(found) == 1 and refusal in found[0], found


@pytest.mark.parametrize("ref", [ref for ref in REVIEWED if ref is not None])
def test_each_reviewed_form_passes_where_it_is_safe(ref: str) -> None:
    """The positive control: each reviewed form, on a pull request, is accepted."""
    text = PLANTED.format(
        on="pull_request", uses="actions/checkout@v4", given=" " * 10 + f"ref: {ref}"
    )
    assert problems("planted.yml", text) == []


def test_a_bare_on_key_is_read_as_the_events() -> None:
    """PyYAML reads ``on:`` as the boolean ``True``; the reader must still see the events."""
    workflow = yaml.safe_load("on:\n  pull_request_target:\n    types: [opened]\njobs: {}\n")
    assert events(workflow) == {"pull_request_target"}
