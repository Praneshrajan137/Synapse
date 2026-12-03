"""The confirmatory workflow's invariants, as code: ``problems(workflow, lock)`` lists each broken.

Used by ``tests/confirm_workflow`` (each rule shown failing on a plant) and by the run checker,
which applies it to the workflow file at a finished run's commit. Standard library only, apart
from the parsed YAML the caller passes. The rules (truth session 7, gate A2; freeze C, "Rules from
here"):

- dispatched by hand only, with the three modes;
- exactly four permissions; one concurrency group that never cancels; bash with ``pipefail``;
- three jobs, every one on ``ubuntu-26.04``, CPython ``3.11.18``, a full-history checkout without
  persisted credentials, and the hash-locked install;
- every action pinned by a full commit SHA;
- freeze C's checker as a step of its own before any runner step, in every job;
- every part and the merge started with exactly ``python -I -u scripts/confirm/launch.py`` and the
  runner's arguments; no other step runs the repository's Python but the checker and the workflow's
  own helpers;
- in every job, the output attested before it is uploaded, one path for both;
- in every job, one guard (``plan.py held <artifact>``, its step's id ``held``) before the
  attestation and the upload, and in a part and the merge before the launcher. No step up to the
  guard has a condition, and every step after it has exactly ``steps.held.outputs.uploaded ==
  'false'``: a job whose artifact this run already holds does nothing after its guard, so no re-run
  of a job that had uploaded reads the round twice, and no re-run can leave the run unable to
  finish;
- the modes share every step: no condition reads the mode;
- the matrix covers both worlds, the five cells and ten slices;
- the lock pins exactly the run's thirteen packages, each with hashes, numpy at freeze C's 2.4.4.
"""

from __future__ import annotations

import re
from typing import Any

RUNNER = "ubuntu-26.04"
PYTHON = "3.11.18"
PERMISSIONS = {"contents": "read", "actions": "read", "id-token": "write", "attestations": "write"}
CONCURRENCY = {"group": "confirmatory-run", "cancel-in-progress": False}
MODES = ["rehearse", "dry-run", "attempt"]
INSTALL = (
    "python -m pip install --require-hashes --only-binary :all: -r .github/confirm/requirements.txt"
)
CHECKER = "python -I docs/truth/sealed/check_freeze_c.py"
LAUNCH = "python -I -u scripts/confirm/launch.py"
COMMANDS = {
    "plan": f'{LAUNCH} --rehearse | tee "$RUNNER_TEMP/rehearsal.json"',
    "part": (
        f"{LAUNCH} ${{{{ needs.plan.outputs.mode-args }}}} --worlds ${{{{ matrix.world }}}} "
        "--cells ${{ matrix.cell }} --chunk ${{ matrix.slice }}/10 --workers 4 "
        "--raw-out ${{ runner.temp }}/parts"
    ),
    "merge": (
        f"{LAUNCH} ${{{{ needs.plan.outputs.mode-args }}}} --merge ${{{{ runner.temp }}}}/parts"
    ),
}
GUARDS = {
    "plan": 'python -I .github/confirm/plan.py held rehearsal >> "$GITHUB_OUTPUT"',
    "part": (
        "python -I .github/confirm/plan.py held "
        'part-${{ matrix.world }}-${{ matrix.cell }}-${{ matrix.slice }} >> "$GITHUB_OUTPUT"'
    ),
    "merge": 'python -I .github/confirm/plan.py held results >> "$GITHUB_OUTPUT"',
}
#: The one condition a step may carry, on every step after its job's guard: this run does not yet
#: hold the job's artifact. It reads the run's artifacts, never the mode.
HELD = "steps.held.outputs.uploaded == 'false'"
HELPERS = (
    "python -I .github/confirm/plan.py",
    "python -I .github/confirm/relays.py",
)
PINNED = re.compile(r"[a-z0-9-]+/[a-z0-9-]+@[0-9a-f]{40}")
MATRIX = {
    "world": ["W", "W-d1"],
    "cell": ["N", "L", "S1", "S2", "S3"],
    "slice": list(range(10)),
}
LOCK = {
    "annotated-types": "0.8.0",
    "cytoolz": "1.2.0",
    "eth-hash": "0.8.0",
    "eth-typing": "6.0.0",
    "eth-utils": "6.0.0",
    "numpy": "2.4.4",
    "py-ecc": "8.0.0",
    "pydantic": "2.14.4",
    "pydantic-core": "2.50.5",
    "simpy": "4.1.1",
    "toolz": "1.2.0",
    "typing-extensions": "4.16.0",
    "typing-inspection": "0.4.5",
}
REQUIREMENT = re.compile(r"^([A-Za-z0-9_.-]+)==([^\s;]+)")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _trigger(workflow: dict[Any, Any]) -> Any:
    # YAML 1.1 reads the key `on` as the boolean True.
    return workflow.get("on", workflow.get(True))


#: A Python interpreter started anywhere in a line, not only at its start (`exec python3 ...`).
INTERPRETER = re.compile(r"(?:^|[\s;&|(`'\"])python[0-9.]*(?=[\s'\"]|$)")


def _python_runs(run: str) -> list[str]:
    """Each line of a run script that starts a Python interpreter or names the run's code."""
    return [
        line.strip()
        for line in run.splitlines()
        if INTERPRETER.search(line) or "scripts/confirm" in line or "scripts.confirm" in line
    ]


def check_lock(lock: str) -> list[str]:
    """The lock pins exactly the run's packages, each with at least one sha256 hash."""
    problems: list[str] = []
    pinned: dict[str, str] = {}
    hashes: dict[str, int] = {}
    current = ""
    for raw in lock.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        found = REQUIREMENT.match(line)
        if found:
            current = _norm(found.group(1))
            pinned[current] = found.group(2)
        hashes[current] = hashes.get(current, 0) + line.count("--hash=sha256:")
    if pinned != LOCK:
        problems.append(f"lock: pins {sorted(pinned.items())}, not {sorted(LOCK.items())}")
    for name in pinned:
        if hashes.get(name, 0) < 1:
            problems.append(f"lock: {name} has no sha256 hash")
    return problems


def problems(workflow: dict[Any, Any], lock: str) -> list[str]:  # noqa: C901 - one rule per branch
    """Every invariant ``workflow`` (the parsed YAML) and ``lock`` break."""
    out: list[str] = []
    trigger = _trigger(workflow)
    if not isinstance(trigger, dict) or list(trigger) != ["workflow_dispatch"]:
        out.append(f"trigger: {trigger!r}, not workflow_dispatch alone")
    else:
        inputs = (trigger["workflow_dispatch"] or {}).get("inputs") or {}
        mode = inputs.get("mode") or {}
        if mode.get("type") != "choice" or mode.get("options") != MODES:
            out.append(f"inputs: mode is not the choice {MODES}")
        if (inputs.get("nonce") or {}).get("type") != "string":
            out.append("inputs: nonce is not a string")
    if workflow.get("permissions") != PERMISSIONS:
        out.append(f"permissions: {workflow.get('permissions')}, not {PERMISSIONS}")
    if workflow.get("concurrency") != CONCURRENCY:
        out.append(f"concurrency: {workflow.get('concurrency')}, not {CONCURRENCY}")
    if ((workflow.get("defaults") or {}).get("run") or {}).get("shell") != "bash":
        out.append("defaults: run steps do not use bash (pipefail)")
    jobs = workflow.get("jobs") or {}
    if sorted(jobs) != ["merge", "part", "plan"]:
        out.append(f"jobs: {sorted(jobs)}, not merge, part and plan")
    for name, job in jobs.items():
        out += _job_problems(name, job or {})
    out += check_lock(lock)
    return out


def _job_problems(name: str, job: dict[str, Any]) -> list[str]:  # noqa: C901, PLR0912
    out: list[str] = []
    where = f"job {name}"
    if job.get("runs-on") != RUNNER:
        out.append(f"{where}: runs-on {job.get('runs-on')!r}, not {RUNNER}")
    for key in ("permissions", "concurrency", "continue-on-error"):
        if key in job:
            out.append(f"{where}: sets {key}")
    if name in ("part", "merge") and job.get("if") != "inputs.mode != 'rehearse'":
        out.append(f"{where}: its condition is {job.get('if')!r}")
    if name == "part":
        strategy = job.get("strategy") or {}
        if strategy.get("matrix") != MATRIX or strategy.get("fail-fast") is not False:
            out.append(f"{where}: the matrix or fail-fast is not the run's")
    steps = job.get("steps") or []
    checker_at = launch_at = guard_at = -1
    attest: list[tuple[int, str]] = []
    upload: list[tuple[int, str]] = []
    for index, step in enumerate(steps):
        uses = step.get("uses")
        if uses is not None:
            if PINNED.fullmatch(uses) is None:
                out.append(f"{where}: {uses} is not pinned by a full commit SHA")
            action = uses.split("@")[0]
            settings = step.get("with") or {}
            if action == "actions/setup-python" and settings.get("python-version") != PYTHON:
                out.append(f"{where}: Python {settings.get('python-version')!r}, not {PYTHON}")
            if action == "actions/checkout" and (
                settings.get("fetch-depth") != 0 or settings.get("persist-credentials") is not False
            ):
                out.append(f"{where}: the checkout is shallow or persists credentials")
            if action == "actions/attest":
                attest.append((index, str(settings.get("subject-path"))))
            if action == "actions/upload-artifact":
                upload.append((index, str(settings.get("path"))))
                if (
                    settings.get("retention-days") != 90
                    or settings.get("if-no-files-found") != "error"
                ):
                    out.append(f"{where}: an upload is not kept 90 days or tolerates no file")
        if step.get("continue-on-error"):
            out.append(f"{where}: step {index} continues on error")
        run = str(step.get("run") or "")
        for line in _python_runs(run):
            if line == CHECKER:
                checker_at = index if checker_at < 0 else checker_at
            elif line == GUARDS.get(name):
                guard_at = index if guard_at < 0 else guard_at
            elif "scripts/confirm" in line or "scripts.confirm" in line:
                # Any start of the launcher is judged against the fixed command, so a dropped -I or
                # an added option reads as what it is.
                launch_at = index
                if line != COMMANDS.get(name):
                    out.append(f"{where}: the launcher runs as {line!r}, not the fixed command")
            elif line != INSTALL and not line.startswith(HELPERS):
                out.append(f"{where}: an unexpected Python command {line!r}")
    if launch_at < 0:
        out.append(f"{where}: no step starts the launcher")
    if checker_at < 0 or (launch_at >= 0 and checker_at > launch_at):
        out.append(f"{where}: freeze C's checker does not run before the launcher")
    if not any(_python_runs(str(s.get("run") or "")) == [INSTALL] for s in steps):
        out.append(f"{where}: the hash-locked install is missing")
    out += _guard_problems(name, steps)
    if name in ("part", "merge") and (guard_at < 0 or (launch_at >= 0 and guard_at > launch_at)):
        out.append(f"{where}: the guard against a second read does not run before the launcher")
    if len(attest) != 1 or len(upload) != 1:
        out.append(f"{where}: one attestation and one upload expected")
    elif attest[0][0] > upload[0][0] or attest[0][1] != upload[0][1]:
        out.append(f"{where}: the upload precedes its attestation, or they name other paths")
    elif guard_at < 0 or attest[0][0] < guard_at:
        out.append(f"{where}: the guard does not run before the attestation and the upload")
    return out


def _guard_problems(name: str, steps: list[dict[str, Any]]) -> list[str]:
    """One guard, its step's id ``held``; no condition up to it, exactly :data:`HELD` after it. With
    no single guard, no step may have a condition at all."""
    where = f"job {name}"
    out: list[str] = []
    guards = [i for i, s in enumerate(steps) if str(s.get("run") or "").strip() == GUARDS.get(name)]
    held = [i for i, s in enumerate(steps) if s.get("id") == "held"]
    if len(guards) != 1 or held != guards:
        out.append(f"{where}: not exactly one guard against a second read, its step's id held")
    after = guards[0] if len(guards) == 1 else len(steps)
    for index, step in enumerate(steps):
        want = HELD if index > after else None
        if step.get("if") != want:
            out.append(
                f"{where}: step {index}'s condition is {step.get('if')!r}, not {want!r}; the "
                "modes share every step, and only the guard decides what runs after it"
            )
    return out
