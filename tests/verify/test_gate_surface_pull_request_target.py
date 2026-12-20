"""`gate_surface` reads a `pull_request_target` workflow as running on a pull request (F-126).

`seals-base.yml` is the first workflow that runs on `pull_request_target`. GitHub starts it for every
pull request to `main`, from main's copy of the file. Before this repair the generated record read
only `on: pull_request` in its pull-request context, so it would have rendered that job NOT EXECUTED
on every pull request: a record that understates a gate is as false as one that overstates it. The
event's own `github.event_name` (`pull_request_target`) and `github.ref` (the base branch, not the
merge ref) decide the job's `if:`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from scripts.audit import gate_surface as gs

ROOT = Path(__file__).resolve().parents[2]
PULL_REQUEST = next(context for context in gs.TRIGGER_CONTEXTS if context.id == "pull_request")


def _document(on: object, condition: str | None = None) -> dict[str, Any]:
    job: dict[str, Any] = {"runs-on": "ubuntu-latest", "steps": [{"run": "true"}]}
    if condition is not None:
        job["if"] = condition
    return {"on": on, "jobs": {"j": job}}


def _state(document: dict[str, Any]) -> tuple[str, tuple[str, ...]]:
    selection = gs.select_jobs(document, ".github/workflows/x.yml", PULL_REQUEST)["j"]
    return selection.state, selection.reasons


def test_a_pull_request_target_workflow_runs_on_a_pull_request() -> None:
    match = gs.workflow_trigger_state(
        _document({"pull_request_target": {"branches": ["main"]}}), PULL_REQUEST
    )
    assert match.state == "selected"
    assert "pull_request_target" in match.reason


def test_its_branch_filter_reads_the_base_branch() -> None:
    state, reasons = _state(_document({"pull_request_target": {"branches": ["release"]}}))
    assert state == "not-executed"
    assert any("pull_request_target" in reason for reason in reasons)


def test_its_if_reads_its_own_event() -> None:
    on = {"pull_request_target": {"branches": ["main"]}}
    assert _state(_document(on, "github.event_name == 'pull_request_target'"))[0] == "selected"
    assert _state(_document(on, "github.event_name == 'pull_request'"))[0] == "not-executed"
    assert _state(_document(on, "github.ref == 'refs/heads/main'"))[0] == "selected"


def test_a_plain_pull_request_workflow_reads_as_before() -> None:
    on = {"pull_request": {"branches": ["main"]}}
    assert _state(_document(on, "github.event_name == 'pull_request'"))[0] == "selected"
    assert _state(_document(on, "github.ref == 'refs/heads/main'"))[0] == "not-executed"


def test_the_committed_seals_by_mains_rules_job_runs_on_pull_requests() -> None:
    path = ROOT / ".github" / "workflows" / "seals-base.yml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    document = {("on" if key is True else str(key)): value for key, value in raw.items()}
    selection = gs.select_jobs(document, ".github/workflows/seals-base.yml", PULL_REQUEST)
    assert selection["seals-base"].state == "selected"
