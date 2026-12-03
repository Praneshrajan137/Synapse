"""The confirmatory workflow and its helpers (truth session 7, A2), each rule failing on a plant.

The workflow is not frozen (freeze C fixes the command it runs, not the file), so its invariants
are code: ``.github/confirm/shape.py``. These tests show that the real workflow and lock hold every
invariant, and that each planted violation is caught by the rule that names it. The plan job's rules
(``plan.py``) and the preflight's (``relays.py``) are tested as functions, without the network.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import importlib.util
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import yaml

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
CONFIRM = ROOT / ".github" / "confirm"
WORKFLOW = ROOT / ".github" / "workflows" / "confirm.yml"
LOCK = CONFIRM / "requirements.txt"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"confirm_{name}", CONFIRM / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


shape = _load("shape")
plan = _load("plan")
relays = _load("relays")


def _workflow() -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return loaded


def _lock() -> str:
    return LOCK.read_text(encoding="utf-8")


def _step(job: dict[str, Any], needle: str) -> dict[str, Any]:
    steps: list[dict[str, Any]] = job["steps"]
    for step in steps:
        if needle in str(step.get("run", "")) or needle in str(step.get("uses", "")):
            return step
    raise AssertionError(f"no step with {needle!r}")


def test_the_workflow_and_lock_hold_every_invariant() -> None:
    assert shape.problems(_workflow(), _lock()) == []


def _push_trigger(w: dict[Any, Any]) -> None:
    w[True]["push"] = {"branches": ["main"]}


def _write_permission(w: dict[Any, Any]) -> None:
    w["permissions"]["contents"] = "write"


def _cancelling(w: dict[Any, Any]) -> None:
    w["concurrency"]["cancel-in-progress"] = True


def _no_bash(w: dict[Any, Any]) -> None:
    del w["defaults"]


def _latest_image(w: dict[Any, Any]) -> None:
    w["jobs"]["part"]["runs-on"] = "ubuntu-latest"


def _tag_pin(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["merge"], "actions/checkout")["uses"] = "actions/checkout@v7"


def _loose_python(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["part"], "actions/setup-python")["with"]["python-version"] = "3.11"


def _shallow(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["plan"], "actions/checkout")["with"]["fetch-depth"] = 1


def _not_isolated(w: dict[Any, Any]) -> None:
    step = _step(w["jobs"]["part"], "scripts/confirm/launch.py")
    step["run"] = step["run"].replace("python -I -u", "python -u")


def _started_at_root(w: dict[Any, Any]) -> None:
    step = _step(w["jobs"]["merge"], "scripts/confirm/launch.py")
    step["run"] = step["run"].replace(
        "python -I -u scripts/confirm/launch.py", "python -m scripts.confirm.run"
    )


def _checker_after(w: dict[Any, Any]) -> None:
    steps = w["jobs"]["merge"]["steps"]
    checker = _step(w["jobs"]["merge"], "check_freeze_c.py")
    steps.remove(checker)
    steps.append(checker)


def _upload_first(w: dict[Any, Any]) -> None:
    steps = w["jobs"]["part"]["steps"]
    attest = _step(w["jobs"]["part"], "actions/attest")
    steps.remove(attest)
    steps.append(attest)


def _mode_condition(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["part"], "check_freeze_c.py")["if"] = "inputs.mode == 'attempt'"


def _short_matrix(w: dict[Any, Any]) -> None:
    w["jobs"]["part"]["strategy"]["matrix"]["cell"] = ["N", "L", "S1", "S2"]


def _unhashed_install(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["part"], "pip install")["run"] = "python -m pip install numpy==2.4.4"


def _continue(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["merge"], "gh run download")["continue-on-error"] = True


def _job_permissions(w: dict[Any, Any]) -> None:
    w["jobs"]["merge"]["permissions"] = {"contents": "write"}


def _stray_python(w: dict[Any, Any]) -> None:
    w["jobs"]["part"]["steps"].insert(3, {"name": "stray", "run": "python stand_in.py"})


def _hidden_python(w: dict[Any, Any]) -> None:
    w["jobs"]["merge"]["steps"].insert(3, {"name": "hidden", "run": 'sh -c "python3 stand_in.py"'})


def _prefixed_launch(w: dict[Any, Any]) -> None:
    step = _step(w["jobs"]["part"], "scripts/confirm/launch.py")
    step["run"] = "exec " + step["run"]


def _modes(w: dict[Any, Any]) -> None:
    w[True]["workflow_dispatch"]["inputs"]["mode"]["options"].append("attempt-again")


def _other_paths(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["merge"], "actions/attest")["with"]["subject-path"] = (
        "docs/truth/confirm/results/*.json"
    )


def _no_guard(w: dict[Any, Any]) -> None:
    w["jobs"]["part"]["steps"].remove(_step(w["jobs"]["part"], "plan.py held"))


def _guard_after(w: dict[Any, Any]) -> None:
    steps = w["jobs"]["merge"]["steps"]
    guard = _step(w["jobs"]["merge"], "plan.py held")
    steps.remove(guard)
    steps.append(guard)


def _guard_elsewhere(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["part"], "plan.py held")["run"] = (
        'python -I .github/confirm/plan.py held results >> "$GITHUB_OUTPUT"'
    )


def _guard_without_id(w: dict[Any, Any]) -> None:
    del _step(w["jobs"]["plan"], "plan.py held")["id"]


def _second_held_id(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["merge"], "gh run download")["id"] = "held"


def _plan_guard_after_upload(w: dict[Any, Any]) -> None:
    steps = w["jobs"]["plan"]["steps"]
    guard = _step(w["jobs"]["plan"], "plan.py held")
    steps.remove(guard)
    steps.append(guard)
    for step in steps:
        step.pop("if", None)


def _condition_before_guard(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["part"], "pip install")["if"] = shape.HELD


def _another_condition(w: dict[Any, Any]) -> None:
    _step(w["jobs"]["part"], "scripts/confirm/launch.py")["if"] = (
        "steps.held.outputs.uploaded != 'true'"
    )


def _unguarded_upload(w: dict[Any, Any]) -> None:
    del _step(w["jobs"]["merge"], "actions/upload-artifact")["if"]


PLANTS: list[tuple[str, Callable[[dict[Any, Any]], None], str]] = [
    ("a push trigger", _push_trigger, "trigger"),
    ("a write permission", _write_permission, "permissions"),
    ("a cancelling concurrency group", _cancelling, "concurrency"),
    ("no bash pipefail", _no_bash, "defaults"),
    ("ubuntu-latest", _latest_image, "runs-on"),
    ("an action pinned by tag", _tag_pin, "not pinned"),
    ("Python 3.11 unpinned", _loose_python, "Python '3.11'"),
    ("a shallow checkout", _shallow, "shallow"),
    ("the launcher without -I", _not_isolated, "fixed command"),
    ("the runner started at the root", _started_at_root, "fixed command"),
    ("the launcher behind a prefix", _prefixed_launch, "fixed command"),
    ("Python hidden inside a shell string", _hidden_python, "unexpected Python command"),
    ("the checker after the launcher", _checker_after, "checker does not run before"),
    ("the upload before the attestation", _upload_first, "upload precedes"),
    ("a step only one mode runs", _mode_condition, "share every step"),
    ("a cell missing from the matrix", _short_matrix, "matrix"),
    ("an install without hashes", _unhashed_install, "hash-locked install is missing"),
    ("a step that continues on error", _continue, "continues on error"),
    ("a job's own permissions", _job_permissions, "sets permissions"),
    ("another Python command", _stray_python, "unexpected Python command"),
    ("a fourth mode", _modes, "inputs"),
    ("the attestation and upload naming other paths", _other_paths, "other paths"),
    ("a part without the guard", _no_guard, "second read"),
    ("the merge's guard after its launcher", _guard_after, "second read"),
    ("a part's guard naming another artifact", _guard_elsewhere, "second read"),
    ("the plan's guard without its id", _guard_without_id, "its step's id held"),
    ("a second step with the guard's id", _second_held_id, "its step's id held"),
    ("the plan's guard after its upload", _plan_guard_after_upload, "before the attestation"),
    ("a condition before the guard", _condition_before_guard, "only the guard decides"),
    ("another condition after the guard", _another_condition, "only the guard decides"),
    ("an upload the guard does not hold back", _unguarded_upload, "condition is None"),
]


@pytest.mark.parametrize(("plant", "mutate", "named"), PLANTS, ids=[p[0] for p in PLANTS])
def test_each_planted_violation_is_caught_by_its_rule(
    plant: str, mutate: Callable[[dict[Any, Any]], None], named: str
) -> None:
    workflow = copy.deepcopy(_workflow())
    mutate(workflow)
    found = shape.problems(workflow, _lock())
    assert any(named in problem for problem in found), (plant, found)


@pytest.mark.parametrize(
    ("edit", "named"),
    [
        (lambda t: t.replace("numpy==2.4.4", "numpy==2.4.6"), "lock: pins"),
        (lambda t: t.replace("simpy==4.1.1", "simpy==4.1.2"), "lock: pins"),
        (lambda t: t + "\nrequests==2.32.0\n", "lock: pins"),
    ],
)
def test_the_lock_pins_exactly_the_run_packages(edit: Callable[[str], str], named: str) -> None:
    assert any(named in p for p in shape.check_lock(edit(_lock())))


def test_a_lock_entry_without_a_hash_is_caught() -> None:
    kept, current = [], ""
    for line in _lock().splitlines():
        found = shape.REQUIREMENT.match(line.strip())
        if found:
            current = shape._norm(found.group(1))
        elif current == "toolz" and "--hash=" in line:
            continue
        kept.append(line)
    assert any("toolz has no sha256 hash" in p for p in shape.check_lock("\n".join(kept)))


# The plan job's rules.

NONCE = "0123456789abcdef0123456789abcdef"


def test_each_mode_plans_its_arguments_and_results() -> None:
    assert plan.plan_for("rehearse", "", plan.MAIN) == plan.Plan("--rehearse", ())
    dry = plan.plan_for("dry-run", "", plan.MAIN)
    assert dry.mode_args == "--dry-run"
    assert dry.results == (
        "docs/truth/confirm/rehearsals/dry-run-W.json",
        "docs/truth/confirm/rehearsals/dry-run-W-d1.json",
    )
    attempt = plan.plan_for("attempt", NONCE, plan.MAIN)
    assert attempt.mode_args == f"--attempt {NONCE}"
    assert attempt.results == (
        f"docs/truth/confirm/results/{NONCE}-W.json",
        f"docs/truth/confirm/results/{NONCE}-W-d1.json",
    )
    assert attempt.lines()[1:] == [
        f"results<<{plan.DELIMITER}",
        *attempt.results,
        plan.DELIMITER,
    ]


@pytest.mark.parametrize(
    ("mode", "nonce", "ref", "named"),
    [
        ("attempt", NONCE, "refs/heads/feature", "runs on refs/heads/main only"),
        ("dry-run", "", "refs/tags/v1", "runs on refs/heads/main only"),
        ("attempt", NONCE.upper(), plan.MAIN, "32 lowercase hex"),
        ("attempt", NONCE[:-1], plan.MAIN, "32 lowercase hex"),
        ("attempt", NONCE + " --merge x", plan.MAIN, "32 lowercase hex"),
        ("dry-run", NONCE, plan.MAIN, "takes no nonce"),
        ("rehearse", NONCE, plan.MAIN, "takes no nonce"),
        ("attempt-again", "", plan.MAIN, "expected one of"),
    ],
)
def test_the_plan_refuses_what_may_not_run(mode: str, nonce: str, ref: str, named: str) -> None:
    with pytest.raises(plan.RefusedError, match=named):
        plan.plan_for(mode, nonce, ref)


def test_r_c_is_emitted_when_prereg_1_says_and_the_beacon_agrees() -> None:
    emitted = dt.datetime.fromtimestamp(plan.EMITTED, dt.UTC)
    assert emitted == dt.datetime(2026, 12, 11, tzinfo=dt.UTC)
    import synapse_beacon

    assert synapse_beacon.emitted_at(plan.ROUND) == plan.EMITTED
    assert plan.EARLIEST - plan.EMITTED == 300


def test_an_attempt_waits_for_the_clock() -> None:
    with pytest.raises(plan.RefusedError, match="starts at"):
        plan.check_clock(plan.EARLIEST - 1)
    with pytest.raises(plan.RefusedError, match="starts at"):
        plan.check_clock(plan.EMITTED)
    plan.check_clock(plan.EARLIEST)


def test_an_attempt_needs_its_record_naming_r_c(tmp_path: Path) -> None:
    with pytest.raises(plan.RefusedError, match="no attempt record"):
        plan.check_record(NONCE, tmp_path)
    folder = tmp_path / plan.ATTEMPTS
    folder.mkdir(parents=True)
    record = folder / f"{NONCE}.json"
    record.write_text(f'{{"nonce": "{NONCE}", "round": 34714611}}', encoding="utf-8")
    with pytest.raises(plan.RefusedError, match="another round"):
        plan.check_record(NONCE, tmp_path)
    record.write_text(f'{{"nonce": "{"f" * 32}", "round": 34714612}}', encoding="utf-8")
    with pytest.raises(plan.RefusedError, match="another nonce"):
        plan.check_record(NONCE, tmp_path)
    record.write_text("{not json", encoding="utf-8")
    with pytest.raises(plan.RefusedError, match="does not parse"):
        plan.check_record(NONCE, tmp_path)
    record.write_text(f'{{"nonce": "{NONCE}", "round": 34714612}}', encoding="utf-8")
    plan.check_record(NONCE, tmp_path)


def test_a_nonce_another_run_started_parts_with_is_refused() -> None:
    job = plan.Job
    ran = [job("plan - x", "completed", "success"), job("part W N 0/10", "completed", "failure")]
    refused_early = [
        job("plan - x", "completed", "failure"),
        # GitHub lists a matrix that never started under its unexpanded name.
        job(
            "part ${{ matrix.world }} ${{ matrix.cell }} ${{ matrix.slice }}/10",
            "completed",
            "cancelled",
        ),
        job("part W N 0/10", "completed", "skipped"),
    ]
    running = [job("part W L 3/10", "in_progress", None)]
    this_attempt = [job("plan - x", "in_progress", None), job("part W L 3/10", "queued", None)]
    plan.check_unique(NONCE, 7, {})
    plan.check_unique(NONCE, 7, {7: this_attempt})  # its parts wait for this job
    plan.check_unique(NONCE, 7, {5: refused_early})  # refused before the round: blocks nothing
    for jobs in (ran, running):
        with pytest.raises(plan.RefusedError, match="needs a new record"):
            plan.check_unique(NONCE, 7, {5: jobs})
        with pytest.raises(plan.RefusedError, match=r"run\(s\) \[5\]"):
            plan.check_unique(NONCE, 7, {5: jobs, 7: this_attempt})
        # This run re-run, whichever of its jobs: each job's guard decides whether it launches.
        plan.check_unique(NONCE, 7, {7: this_attempt + jobs})


def test_a_nonce_with_whitespace_is_refused_not_stripped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(plan.sys, "argv", ["plan.py"])
    monkeypatch.setenv("MODE", "attempt")
    monkeypatch.setenv("GITHUB_REF", plan.MAIN)
    for nonce in (" " + NONCE, NONCE + " ", NONCE + "\n"):
        monkeypatch.setenv("NONCE", nonce)
        assert plan.main() == 1
        # The format refuses it, before the clock: a stripped nonce would reach the clock.
        assert "32 lowercase hex" in capsys.readouterr().err


def test_a_run_s_title_names_the_nonce_whatever_its_spacing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = Pages(
        {
            "repos/o/r/actions/workflows/confirm.yml/runs": [
                {"id": 11, "display_title": f"confirm attempt  {NONCE}"},
                {"id": 12, "display_title": f"confirm attempt {NONCE}0"},
            ],
            "repos/o/r/actions/runs/11/jobs?filter=all": [
                {"id": 1, "name": "part W N 0/10", "status": "completed", "conclusion": "success"}
            ],
        }
    )
    monkeypatch.setattr(plan, "_call", pages)
    assert plan.runs_with_nonce("o/r", NONCE) == {
        11: [plan.Job("part W N 0/10", "completed", "success")]
    }
    assert all("per_page=32&page=1" in url for url in pages.urls)


def test_the_guard_tells_each_job_whether_this_run_holds_its_artifact(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert plan.held_line("part-W-d1-S3-9", 0) == "uploaded=false"
    assert plan.held_line("results", 1) == "uploaded=true"
    assert plan.held_line("rehearsal", 2) == "uploaded=true"
    for name in ("part-W-N-10", "part-X-N-0", "result", "parts"):
        with pytest.raises(plan.RefusedError, match="not a part"):
            plan.held_line(name, 0)
    with pytest.raises(plan.RefusedError, match="artifacts named"):
        plan.held_line("results", -1)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")

    def unreadable(*args: str) -> str:
        raise subprocess.CalledProcessError(1, ["gh"])

    # An unreadable list fails the step and writes no output, so every later step is skipped
    # and the job fails, having launched nothing: fail closed.
    monkeypatch.setattr(plan, "_gh", unreadable)
    assert plan.held("results") == 1
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(plan, "_gh", lambda *args: "not a number\n")
    assert plan.held("results") == 1
    assert capsys.readouterr().out == ""
    for listed, line in (("0\n", "uploaded=false"), ("1\n", "uploaded=true")):
        monkeypatch.setattr(plan, "_gh", lambda *args, listed=listed: listed)
        assert plan.held("results") == 0
        assert capsys.readouterr().out == line + "\n"
    monkeypatch.setattr(plan.sys, "argv", ["plan.py", "held"])
    assert plan.main() == 2
    monkeypatch.setattr(plan.sys, "argv", ["plan.py", "held", "results"])
    assert plan.main() == 0
    assert capsys.readouterr().out == "uploaded=true\n"


def test_the_guard_asks_for_this_run_s_artifacts_of_that_name_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[tuple[str, ...]] = []

    def gh(*args: str) -> str:
        asked.append(args)
        return "0\n"

    monkeypatch.setattr(plan, "_gh", gh)
    assert plan.artifacts_named("o/r", "42", "part-W-N-0") == 0
    assert asked == [
        ("repos/o/r/actions/runs/42/artifacts?name=part-W-N-0", "--jq", ".total_count")
    ]


# The guard's second record: the run's earlier executions of the job (truth session 7, C1). While
# a whole re-run is in progress GitHub's artifact list hides a large share of the run's earlier
# uploads (measured 2026-12-03, run 47102719313: 45 and then 40 of 100 parts launched again), so the
# guard holds a job whose earlier execution's upload step succeeded, whatever the list says.

UPLOAD = "Run actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
_IDS = itertools.count(70000)


def _record(job: str, attempt: int, conclusion: str | None, upload: str | None) -> dict[str, Any]:
    """A job record as GitHub's jobs listing gives it; ``upload`` is the upload step's conclusion,
    or None for a record with no upload step at all (a job cancelled while queued)."""
    steps = [{"name": "Set up job", "conclusion": "success"}]
    if upload is not None:
        steps.append({"name": UPLOAD, "conclusion": upload})
    return {
        "id": next(_IDS),
        "name": job,
        "run_attempt": attempt,
        "status": "completed" if conclusion else "queued",
        "conclusion": conclusion,
        "steps": steps if conclusion != "cancelled" or upload else [],
    }


class Pages:
    """A stand-in for ``gh api`` (``plan._call``) over paged listings: ``listings`` maps a path,
    without its paging, to its items; ``fails(url, call)`` may answer with ``gh``'s error text."""

    def __init__(
        self,
        listings: dict[str, list[dict[str, Any]]],
        key: str = "jobs",
        fails: Callable[[str, int], str | None] = lambda url, call: None,
    ) -> None:
        self.listings, self.key, self.fails = listings, key, fails
        self.urls: list[str] = []

    def __call__(self, *args: str) -> subprocess.CompletedProcess[str]:
        url = args[0]
        self.urls.append(url)
        said = self.fails(url, len(self.urls))
        if said is not None:
            return subprocess.CompletedProcess(list(args), 1, "", said)
        path, _, query = url.partition("?")
        params = dict(part.split("=") for part in query.split("&"))
        base = path + ("?filter=all" if params.get("filter") == "all" else "")
        size, page = int(params["per_page"]), int(params["page"])
        items = self.listings[base][(page - 1) * size : page * size]
        key = "workflow_runs" if "/workflows/" in path else self.key
        return subprocess.CompletedProcess(list(args), 0, json.dumps({key: items}), "")


def _guard(
    monkeypatch: pytest.MonkeyPatch, attempt: int, listed: int, pages: Pages | None = None
) -> list[str]:
    """Run the guard for part-W-L-5 in attempt ``attempt``, its artifacts listing ``listed``; the
    job records come from ``pages``. Returns the single reads it made."""
    asked: list[str] = []

    def gh(*args: str) -> str:
        asked.append(args[0])
        return f"{listed}\n"

    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", str(attempt))
    monkeypatch.setattr(plan, "_gh", gh)
    monkeypatch.setattr(plan, "_call", pages if pages is not None else Pages({}))
    monkeypatch.setattr(plan.time, "sleep", lambda seconds: None)
    return asked


def _attempts(*per_attempt: list[dict[str, Any]]) -> Pages:
    return Pages(
        {
            f"repos/o/r/actions/runs/42/attempts/{n}/jobs": jobs
            for n, jobs in enumerate(per_attempt, 1)
        }
    )


def test_the_guard_holds_a_job_an_earlier_execution_uploaded_though_the_list_hides_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pages = _attempts(
        [
            _record("part W L 5/10", 1, "success", "success"),
            _record("part W N 0/10", 1, "failure", "skipped"),
        ],
        [_record("part W L 5/10", 2, "success", "skipped")],
    )
    _guard(monkeypatch, attempt=3, listed=0, pages=pages)
    assert plan.held("part-W-L-5") == 0
    captured = capsys.readouterr()
    assert captured.out == "uploaded=true\n"
    assert "attempt 1's job" in captured.err and "launches nothing" in captured.err


def test_the_guard_launches_only_when_neither_record_shows_an_upload(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Failed before its upload, cancelled while running, cancelled while queued: none uploaded."""
    pages = _attempts(
        [
            _record("part W L 5/10", 1, "failure", "skipped"),
            _record("part W L 5/10", 1, "cancelled", "cancelled"),
            _record("part W L 5/10", 1, "cancelled", None),
            _record("part W L 4/10", 1, "success", "success"),
        ]
    )
    _guard(monkeypatch, attempt=2, listed=0, pages=pages)
    assert plan.held("part-W-L-5") == 0
    captured = capsys.readouterr()
    assert captured.out == "uploaded=false\n"
    assert "no earlier execution of its job uploaded it" in captured.err


def test_a_first_attempt_or_a_listed_artifact_reads_no_job_records(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for attempt, listed, line in (
        (1, 0, "uploaded=false"),
        (1, 1, "uploaded=true"),
        (4, 1, "uploaded=true"),
    ):
        pages = Pages({})
        _guard(monkeypatch, attempt=attempt, listed=listed, pages=pages)
        assert plan.held("part-W-L-5") == 0
        assert capsys.readouterr().out == line + "\n"
        assert pages.urls == []


def test_unreadable_job_records_refuse_before_anything_launches(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for said in ("gh: Not Found (HTTP 404)", "gh: Server Error (HTTP 502)"):
        pages = _attempts([])

        def fails(url: str, call: int, said: str = said) -> str | None:
            return said

        pages.fails = fails
        _guard(monkeypatch, attempt=2, listed=0, pages=pages)
        assert plan.held("part-W-L-5") == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "could not be read" in captured.err


def test_a_succeeded_execution_with_no_upload_step_the_guard_knows_refuses(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A renamed upload step must not read as "never uploaded"."""
    renamed = _record("part W L 5/10", 1, "success", "success")
    renamed["steps"][1]["name"] = "Upload this part"
    _guard(monkeypatch, attempt=2, listed=0, pages=_attempts([renamed]))
    assert plan.held("part-W-L-5") == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no upload-artifact step the guard recognises" in captured.err


def test_job_records_are_read_attempt_by_attempt_in_small_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    filler = [_record(f"part W-d1 S3 {n}/10", 1, "success", "success") for n in range(10)] * 7
    for n, record in enumerate(filler):
        record["id"] = 50000 + n
    pages = _attempts(filler, [_record("part W L 5/10", 2, "success", "success")])
    pages.fails = (
        lambda url, call: "gh: Server Error (HTTP 502)" if "per_page=32&page=2" in url else None
    )
    _guard(monkeypatch, attempt=3, listed=0, pages=pages)
    assert plan.held("part-W-L-5") == 0
    assert all("--paginate" not in url and "per_page=100" not in url for url in pages.urls)
    assert pages.urls[0] == "repos/o/r/actions/runs/42/attempts/1/jobs?per_page=32&page=1"
    assert "repos/o/r/actions/runs/42/attempts/1/jobs?per_page=16&page=3" in pages.urls
    assert pages.urls[-1].startswith("repos/o/r/actions/runs/42/attempts/2/jobs?per_page=")


def test_a_single_read_is_tried_again_after_a_transient_failure_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = [(1, "gh: HTTP 503"), (1, "gh: Bad Gateway (HTTP 502)"), (0, "1\n")]
    calls: list[tuple[str, ...]] = []

    def call(*args: str) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        code, said = answers[len(calls) - 1]
        return subprocess.CompletedProcess(
            list(args), code, said if code == 0 else "", "" if code == 0 else said
        )

    slept: list[float] = []
    monkeypatch.setattr(plan, "_call", call)
    monkeypatch.setattr(plan.time, "sleep", slept.append)
    assert plan._gh("repos/o/r/x", "--jq", ".total_count") == "1\n"
    assert len(calls) == 3 and len(slept) == 2
    assert 0 <= slept[0] <= 2 and 0 <= slept[1] <= 4
    answers[:] = [(1, "gh: Not Found (HTTP 404)")]
    calls.clear()
    with pytest.raises(subprocess.CalledProcessError):
        plan._gh("repos/o/r/x")
    assert len(calls) == 1


def test_every_artifact_s_job_is_named_as_the_workflow_names_it() -> None:
    """The guard finds a job's earlier executions by the name confirm.yml gives the job."""
    jobs = _workflow()["jobs"]
    template = jobs["part"]["name"]
    matrix = jobs["part"]["strategy"]["matrix"]
    expanded = {
        template.replace("${{ matrix.world }}", world)
        .replace("${{ matrix.cell }}", cell)
        .replace("${{ matrix.slice }}", str(slice_))
        for world in matrix["world"]
        for cell in matrix["cell"]
        for slice_ in matrix["slice"]
    }
    names = expanded | {jobs["plan"]["name"], jobs["merge"]["name"]}
    artifacts = [
        f"part-{w}-{c}-{s}"
        for w in matrix["world"]
        for c in matrix["cell"]
        for s in matrix["slice"]
    ]
    assert {plan.job_for(name) for name in [*artifacts, "rehearsal", "results"]} == names
    assert len(names) == 102
    with pytest.raises(plan.RefusedError, match="not a part"):
        plan.job_for("part-W-N-10")


def test_every_upload_step_is_the_unnamed_pinned_step_the_guard_reads() -> None:
    """GitHub names an unnamed ``uses:`` step "Run <action>", the name ``UPLOAD_STEP`` matches."""
    seen = 0
    for job in _workflow()["jobs"].values():
        for step in job.get("steps", []):
            if "upload-artifact" in str(step.get("uses", "")):
                seen += 1
                assert "name" not in step
                assert plan.UPLOAD_STEP.fullmatch("Run " + step["uses"].split()[0])
    assert seen == 3


# The preflight's rules.


def _report(**changes: Any) -> dict[str, Any]:
    report: dict[str, Any] = {
        "round": relays.KNOWN_ROUND,
        "relays": {relay: "verified" for relay in relays.RELAYS},
        "git": {"fetch": "ok", "freeze_c_on_main": relays.FREEZE_C_SUMS, "head_on_main": True},
        "environment": {"launched_frozen": True, "numpy": "2.4.4"},
    }
    for key, value in changes.items():
        section, _, field = key.partition("__")
        if field:
            report[section][field] = value
        else:
            report[section] = value
    return report


def test_the_anchored_digest_is_freeze_c_s_sums() -> None:
    sums = (
        (ROOT / "docs" / "truth" / "sealed" / "SHA256SUMS-C").read_bytes().replace(b"\r\n", b"\n")
    )
    assert hashlib.sha256(sums).hexdigest() == relays.FREEZE_C_SUMS


def test_a_good_report_passes_in_every_mode() -> None:
    for mode in plan.MODES:
        assert relays.judge(_report(), mode) == []


def test_rehearse_needs_every_relay_a_preflight_two() -> None:
    one_down = {**_report()["relays"], relays.RELAYS[2]: "failed: timed out"}
    assert relays.judge(_report(relays=one_down), "dry-run") == []
    assert relays.judge(_report(relays=one_down), "attempt") == []
    assert any("3 needed" in p for p in relays.judge(_report(relays=one_down), "rehearse"))
    two_down = {**one_down, relays.RELAYS[1]: "refused: does not verify"}
    assert any("2 needed" in p for p in relays.judge(_report(relays=two_down), "attempt"))


@pytest.mark.parametrize(
    ("change", "named"),
    [
        ({"round": 1}, "round"),
        ({"git__fetch": "failed (128): no network"}, "git fetch"),
        ({"git__freeze_c_on_main": "0" * 64}, "anchored"),
        ({"git__head_on_main": False}, "not on origin/main"),
        ({"environment__launched_frozen": False}, "frozen launcher"),
        ({"environment__numpy": "2.4.6"}, "numpy"),
    ],
)
def test_the_preflight_refuses_each_broken_read(change: dict[str, Any], named: str) -> None:
    assert any(named in problem for problem in relays.judge(_report(**change), "attempt"))


# No code but the frozen runner can read R_C (A7 review, finding 14).

RELAY = re.compile(r"api[23]?\.drand\.sh|drand\.cloudflare\.com|drand\.love|api\.drand")
CODE = (".py", ".mjs", ".js", ".ts", ".go", ".yml", ".yaml", ".sh", ".toml")


def test_only_the_frozen_runner_names_a_relay_and_the_judge_opens_no_connection() -> None:
    """Every tracked code file that names a drand relay: the frozen runner, which alone fetches a
    round, and the preflight's judge, which names them only to read the runner's report. A new
    file naming a relay is a new way to read a round, and fails here until it is argued for."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], capture_output=True, check=True, cwd=ROOT
    ).stdout.decode("utf-8")
    naming = sorted(
        path
        for path in listed.split("\0")
        if path.endswith(CODE)
        and RELAY.search((ROOT / path).read_text(encoding="utf-8", errors="replace"))
    )
    assert naming == [".github/confirm/relays.py", "scripts/confirm/run.py"]
    judge = (ROOT / ".github" / "confirm" / "relays.py").read_text(encoding="utf-8")
    network = r"^\s*(import|from)\s+(urllib|http|socket|ssl|requests|httpx|aiohttp)\b"
    assert re.search(network, judge, re.MULTILINE) is None
