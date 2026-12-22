"""`gate_surface` reads a `pull_request_target` workflow as conditional on a pull request (F-126).

`seals-base.yml` is the first workflow that runs on `pull_request_target`. GitHub starts it for a
pull request to `main` from the default branch's copy of the file, but since 2026-12-02 only where
the repository's Actions event policy allows the event: GitHub blocks it by default in public
repositories (GitHub changelog, 2026-11-02). That policy is a repository setting, outside this tree,
so the record cannot say the job runs, and must not say it never does. It renders CONDITIONAL,
naming the policy.

Before this repair the record read only `on: pull_request` in its pull-request context, and rendered
such a job NOT EXECUTED with the reason "no pull_request trigger": a record that understates a gate
is as false as one that overstates it. The event's own `github.event_name` (`pull_request_target`)
and `github.ref` (the base branch, not the merge ref) decide the job's `if:`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from scripts.audit import gate_surface as gs

ROOT = Path(__file__).resolve().parents[2]
PULL_REQUEST = next(context for context in gs.TRIGGER_CONTEXTS if context.id == "pull_request")
TARGET = {"pull_request_target": {"branches": ["main"]}}


def _document(on: object, condition: str | None = None) -> dict[str, Any]:
    job: dict[str, Any] = {"runs-on": "ubuntu-latest", "steps": [{"run": "true"}]}
    if condition is not None:
        job["if"] = condition
    return {"on": on, "jobs": {"j": job}}


def _state(document: dict[str, Any]) -> tuple[str, tuple[str, ...]]:
    selection = gs.select_jobs(document, ".github/workflows/x.yml", PULL_REQUEST)["j"]
    return selection.state, selection.reasons


def test_a_pull_request_target_workflow_is_conditional_on_the_event_policy() -> None:
    match = gs.workflow_trigger_state(_document(TARGET), PULL_REQUEST)
    assert match.state == "conditional"
    assert "pull_request_target" in match.reason
    assert "event policy" in match.reason


def test_its_branch_filter_reads_the_base_branch() -> None:
    state, reasons = _state(_document({"pull_request_target": {"branches": ["release"]}}))
    assert state == "not-executed"
    assert any("pull_request_target" in reason for reason in reasons)


def test_its_if_reads_its_own_event() -> None:
    assert _state(_document(TARGET, "github.event_name == 'pull_request_target'"))[0] == (
        "conditional"
    )
    assert _state(_document(TARGET, "github.event_name == 'pull_request'"))[0] == "not-executed"
    assert _state(_document(TARGET, "github.ref == 'refs/heads/main'"))[0] == "conditional"
    assert _state(_document(TARGET, "github.ref == 'refs/pull/1/merge'"))[0] == "not-executed"


def test_a_plain_pull_request_workflow_reads_as_before() -> None:
    on = {"pull_request": {"branches": ["main"]}}
    assert _state(_document(on))[0] == "selected"
    assert _state(_document(on, "github.event_name == 'pull_request'"))[0] == "selected"
    assert _state(_document(on, "github.ref == 'refs/heads/main'"))[0] == "not-executed"


def test_the_committed_seals_by_mains_rules_job_is_conditional_on_pull_requests() -> None:
    path = ROOT / ".github" / "workflows" / "seals-base.yml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    document = {("on" if key is True else str(key)): value for key, value in raw.items()}
    selection = gs.select_jobs(document, ".github/workflows/seals-base.yml", PULL_REQUEST)
    assert selection["seals-base"].state == "conditional"
    assert any("event policy" in reason for reason in selection["seals-base"].reasons)
