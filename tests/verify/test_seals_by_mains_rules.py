"""`seals-base.yml` judges a pull request by main's rules (F-126, truth session 8's close).

`seals.yml` runs on `pull_request`, so GitHub runs the pull request's own copy of that workflow, of
the add-only gate and of the checkers. A pull request that moved the gate's `SEALED` constant
rewrote `DEVIATIONS.md`'s earlier text and passed every Seals step (S8-M-95). `seals-base.yml` runs
on `pull_request_target`: GitHub runs main's copy of the file, and the job checks out main. It runs
main's gate on the pull request's commit as git objects, and only then checks that commit out to run
the four checkers, which the gate has just shown to be main's bytes.

These tests hold the workflow's shape, and run its steps the way GitHub runs them (`bash -e`, the
step's own `env:`), against a pull request that neuters its own gate and one that changes nothing
sealed. `actions/checkout` and `actions/setup-python` are modelled: a clone of main, and a `python`
that is this interpreter.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "seals-base.yml"
SEALS = ROOT / ".github" / "workflows" / "seals.yml"
GATE = "scripts/audit/sealed_add_only.py"
DEVIATIONS = "docs/truth/sealed/DEVIATIONS.md"
#: A file freeze W lists (SHA256SUMS-W), outside the sealed folder the add-only gate guards.
FROZEN = "synapse_kernel/drive.py"
BASH = shutil.which("bash")
EXPRESSION = re.compile(r"\$\{\{\s*(.*?)\s*\}\}")
WORKTREE = "${{ runner.temp }}/pr"
RAW = "${{ runner.temp }}/raw"
IDENTITY = {
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@invalid",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@invalid",
}


def _load(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(raw, dict), path
    return {("on" if key is True else str(key)): value for key, value in raw.items()}


def _job() -> dict[str, Any]:
    jobs = _load(WORKFLOW)["jobs"]
    assert list(jobs) == ["seals-base"], "one job"
    job = jobs["seals-base"]
    assert isinstance(job, dict)
    return job


def _steps() -> list[dict[str, Any]]:
    return [dict(step) for step in _job()["steps"]]


def _runs(steps: list[dict[str, Any]]) -> list[str]:
    return [str(step.get("run", "")) for step in steps]


# --- The workflow's shape ----------------------------------------------------------------------


def test_main_s_copy_runs_on_every_pull_request_to_main() -> None:
    assert _load(WORKFLOW)["on"] == {"pull_request_target": {"branches": ["main"]}}
    assert "if" not in _job(), "every pull request to main gets the check"


def test_its_token_can_only_read_and_it_names_no_secret() -> None:
    assert _load(WORKFLOW)["permissions"] == {"contents": "read"}
    assert "permissions" not in _job()
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "secrets." not in text
    assert "secrets[" not in text


def test_it_checks_out_main_and_keeps_no_credential() -> None:
    checkouts = [s for s in _steps() if str(s.get("uses", "")).startswith("actions/checkout@")]
    assert len(checkouts) == 1
    options = checkouts[0].get("with") or {}
    assert options.get("persist-credentials") is False
    assert "ref" not in options, "pull_request_target's default checkout is the base branch"
    assert "repository" not in options


def test_no_expression_reaches_a_shell() -> None:
    """A pull request's title or branch name inside `run:` would be run as code (GitHub's hardening
    guide). Every value reaches a step through `env:`."""
    for step in _steps():
        assert "${{" not in str(step.get("run", "")), step.get("name")


def test_every_python_runs_isolated() -> None:
    commands = [
        line
        for run in _runs(_steps())
        for line in run.splitlines()
        if re.search(r"\bpython3?\b", line)
    ]
    assert commands, "the job runs python"
    for line in commands:
        assert re.search(r"\bpython3?\s+-I\s", line), line
        assert " -m " not in line, line


def test_the_pull_request_is_checked_out_only_after_main_s_gate() -> None:
    steps = _steps()
    runs = _runs(steps)
    gates = [i for i, run in enumerate(runs) if GATE in run]
    checkouts = [i for i, run in enumerate(runs) if "worktree add" in run]
    assert len(gates) == 1, "one gate step"
    assert len(checkouts) == 1, "one checkout of the pull request"
    assert gates[0] < checkouts[0]
    assert "--head" in runs[gates[0]]
    assert all("working-directory" not in step for step in steps[: checkouts[0] + 1])
    for step in steps[checkouts[0] + 1 :]:
        assert step.get("working-directory") == WORKTREE, step.get("name")


def test_it_runs_the_four_checkers_seals_yml_runs() -> None:
    def checkers(steps: list[dict[str, Any]]) -> list[str]:
        return [run.strip() for run in _runs(steps) if "docs/truth/sealed/check_" in run]

    ours = checkers(_steps())
    assert ours == checkers(_load(SEALS)["jobs"]["seals"]["steps"])
    assert len(ours) == 4


# --- Its steps, run as GitHub runs them --------------------------------------------------------


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env=env
    )
    return done.stdout.strip()


def _git_bytes(cwd: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True).stdout


def _commit_with(git_dir: Path, parent: str, files: dict[str, bytes], index: Path) -> str:
    """A commit of ``parent``'s tree with ``files`` written over it, made without a checkout."""
    env = {**os.environ, **IDENTITY, "GIT_INDEX_FILE": str(index)}
    _git(git_dir, "read-tree", parent, env=env)
    for path, data in files.items():
        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin", "--no-filters"],
            cwd=git_dir, input=data, capture_output=True, check=True,
        ).stdout.decode().strip()  # fmt: skip
        _git(git_dir, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
    tree = _git(git_dir, "write-tree", env=env)
    return _git(git_dir, "commit-tree", tree, "-p", parent, "-m", index.name, env=env)


@dataclass(frozen=True)
class Origin:
    """GitHub's side: main, with this checkout's gate, and three pull requests."""

    path: Path
    main: str
    neutered: str
    clean: str
    encoded: str


@pytest.fixture(scope="module")
def origin(tmp_path_factory: pytest.TempPathFactory) -> Origin:
    tmp = tmp_path_factory.mktemp("seals-base")
    path = tmp / "origin.git"
    _git(tmp, "clone", "-q", "--bare", "--shared", str(ROOT), str(path))
    head = _git(ROOT, "rev-parse", "HEAD")
    gate = (ROOT / GATE).read_bytes().replace(b"\r\n", b"\n")
    main = _commit_with(path, head, {GATE: gate}, tmp / "index-main")
    _git(path, "update-ref", "refs/heads/main", main)
    _git(path, "symbolic-ref", "HEAD", "refs/heads/main")
    # GitHub serves a pull request's commit by its id (actions/checkout fetches commits so); a
    # local origin does so only when told to.
    _git(path, "config", "uploadpack.allowAnySHA1InWant", "true")
    moved = gate.replace(b'= "docs/truth/sealed/"', b'= "docs/truth/elsewhere/"')
    assert moved != gate, "the gate's SEALED constant is where the plant expects it"
    deviations = _git_bytes(path, "show", f"{main}:{DEVIATIONS}")
    rewritten = deviations.replace(b"None as of the seal", b"Rewritten after the seal")
    assert rewritten != deviations, "DEVIATIONS.md's first entry is where the plant expects it"
    neutered = _commit_with(
        path, main, {GATE: moved, DEVIATIONS: rewritten}, tmp / "index-neutered"
    )
    clean = _commit_with(
        path, main, {"docs/a-note-from-a-pull-request.md": b"A note.\n"}, tmp / "index-clean"
    )
    _git(path, "update-ref", "refs/pull/1/head", neutered)
    _git(path, "update-ref", "refs/pull/2/head", clean)
    # F-136: a frozen file stored as other bytes, with an attribute that writes them as its
    # sealed bytes. Git stores a working-tree-encoding file as UTF-8 and writes it in that
    # encoding, so the stored text is the sealed bytes read as UTF-16LE.
    original = _git_bytes(path, "show", f"{main}:{FROZEN}")
    assert original.isascii() and b"\r" not in original and len(original) % 2 == 0, (
        "the plant needs an even-length ASCII file: each byte pair reads as one UTF-16 unit"
    )
    stored = original.decode("utf-16-le").encode("utf-8")
    attributes = _git_bytes(path, "show", f"{main}:.gitattributes").rstrip(b"\n")
    line = f"\n{FROZEN} working-tree-encoding=UTF-16LE\n".encode()
    encoded = _commit_with(
        path, main, {FROZEN: stored, ".gitattributes": attributes + line}, tmp / "index-encoded"
    )
    _git(path, "update-ref", "refs/pull/3/head", encoded)
    return Origin(path=path, main=main, neutered=neutered, clean=clean, encoded=encoded)


@dataclass(frozen=True)
class Ran:
    run: str
    code: int
    output: str


def _checkout_main(origin: Origin, tmp: Path) -> Path:
    """actions/checkout on pull_request_target: main, every branch fetched. Only the gate's file is
    written, which is all the steps read from it."""
    base = tmp / "base"
    _git(tmp, "clone", "-q", "--shared", "--no-checkout", str(origin.path), str(base))
    _git(base, "checkout", "-q", "main", "--", GATE)
    return base


class Runner:
    """A step runner as GitHub's: `bash -e`, the step's own `env:`, `RUNNER_TEMP`, and a `python` on
    PATH that is this interpreter (actions/setup-python, modelled)."""

    def __init__(self, temp: Path, values: dict[str, str]) -> None:
        self.temp = temp
        self.values = {**values, "runner.temp": temp.as_posix()}
        self.shim = temp / "bin"
        self.shim.mkdir()
        python = self.shim / "python"
        python.write_text(
            f'#!/usr/bin/env bash\nexec "{Path(sys.executable).as_posix()}" "$@"\n',
            encoding="utf-8",
            newline="\n",
        )
        python.chmod(0o755)

    def substitute(self, text: str) -> str:
        def value(match: re.Match[str]) -> str:
            assert match.group(1) in self.values, f"the test does not model {match.group(1)}"
            return self.values[match.group(1)]

        return EXPRESSION.sub(value, text)

    def run(self, step: dict[str, Any], default_cwd: Path) -> Ran:
        env = {
            **os.environ,
            "PATH": f"{self.shim}{os.pathsep}{os.environ['PATH']}",
            "RUNNER_TEMP": self.temp.as_posix(),
        }
        for key, raw in (step.get("env") or {}).items():
            env[str(key)] = self.substitute(str(raw))
        cwd = Path(self.substitute(str(step.get("working-directory", default_cwd.as_posix()))))
        script = self.temp / "step.sh"
        script.write_text(self.substitute(str(step["run"])), encoding="utf-8", newline="\n")
        done = subprocess.run(
            [str(BASH), "-e", script.as_posix()],
            cwd=cwd, env=env, capture_output=True, text=True, check=False, timeout=600,
        )  # fmt: skip
        return Ran(run=str(step["run"]), code=done.returncode, output=done.stdout + done.stderr)


def _run_job(base: Path, runner: Path, number: str, head: str) -> list[Ran]:
    steps = Runner(
        runner,
        {
            "github.event.pull_request.number": number,
            "github.event.pull_request.head.sha": head,
            "github.base_ref": "main",
        },
    )
    ran: list[Ran] = []
    for step in _steps():
        if "uses" in step:
            continue
        ran.append(steps.run(step, base))
        if ran[-1].code != 0:
            break
    return ran


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_main_s_gate_refuses_a_pull_request_that_neuters_its_own(
    origin: Origin, tmp_path: Path
) -> None:
    base = _checkout_main(origin, tmp_path)
    runner = tmp_path / "runner"
    runner.mkdir()
    ran = _run_job(base, runner, "1", origin.neutered)
    last = ran[-1]
    assert GATE in last.run, [r.run for r in ran]
    assert last.code == 1, last.output
    assert DEVIATIONS in last.output
    assert not (runner / "pr").exists(), "nothing of the pull request was checked out"
    # The pull request's own copy of the rules passes it: the reason this workflow exists.
    own = runner / "own_gate.py"
    own.write_bytes(_git_bytes(base, "show", f"{origin.neutered}:{GATE}"))
    itself = subprocess.run(
        [sys.executable, "-I", str(own), "origin/main", "--head", origin.neutered],
        cwd=base, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert itself.returncode == 0, itself.stdout + itself.stderr


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_pull_request_that_changes_nothing_sealed_passes_every_step(
    origin: Origin, tmp_path: Path
) -> None:
    base = _checkout_main(origin, tmp_path)
    runner = tmp_path / "runner"
    runner.mkdir()
    ran = _run_job(base, runner, "2", origin.clean)
    assert [r.code for r in ran] == [0] * len(ran), [(r.run, r.output) for r in ran]
    assert len(ran) == len([step for step in _steps() if "run" in step]), "every step ran"
    assert _git(runner / "pr", "rev-parse", "HEAD") == origin.clean
    checkers = [r for r in ran if "docs/truth/sealed/check_" in r.run]
    assert len(checkers) == 4
    for checker in checkers:
        assert checker.output.splitlines()[-1].startswith("OK"), checker.output


# --- seals.yml runs main's copy of the gate too, with no owner setting -------------------------
#
# GitHub blocks `pull_request_target` in public repositories unless an Actions event policy allows
# it (GitHub changelog, 2026-11-02), and this repository had none (S8-M-96). Until one allows
# seals-base.yml, a step in seals.yml runs main's copy of the gate on the pull request's commit. It
# stops a pull request that changes the gate alone, not one that also edits seals.yml.

MAINS_COPY = "Sealed files are only ever added, by main's copy of the rule (pull requests)"
OWN_COPY = "Sealed files are only ever added (pull requests)"


def _seals_step(name: str) -> dict[str, Any]:
    found = [dict(s) for s in _load(SEALS)["jobs"]["seals"]["steps"] if s.get("name") == name]
    assert len(found) == 1, name
    return found[0]


def test_seals_yml_reads_main_s_copy_as_data_and_runs_it_isolated() -> None:
    step = _seals_step(MAINS_COPY)
    assert step.get("if") == "github.event_name == 'pull_request'"
    assert (step.get("env") or {}) == {"BASE_REF": "${{ github.base_ref }}"}
    run = str(step["run"])
    assert "${{" not in run
    lines = [line.strip() for line in run.splitlines() if line.strip()]
    assert lines == [
        f'git show "origin/$BASE_REF:{GATE}" > "$RUNNER_TEMP/sealed_add_only.py"',
        'python -I "$RUNNER_TEMP/sealed_add_only.py" "origin/$BASE_REF"',
    ]


def _checkout_pull_request(origin: Origin, tmp: Path, head: str) -> Path:
    """actions/checkout on pull_request, writing only the files these steps read. HEAD is the pull
    request's commit; GitHub's merge commit has the same tree, since each was cut from main's
    head. The commit is fetched by its id, as actions/checkout fetches it: a clone of a shallow
    repository shares no objects, so it would not hold a commit made only in the origin."""
    pr = tmp / "checkout"
    _git(tmp, "clone", "-q", "--shared", "--no-checkout", str(origin.path), str(pr))
    _git(pr, "fetch", "-q", "--no-tags", "origin", head)
    _git(pr, "sparse-checkout", "set", "--no-cone", f"/{GATE}", "/scripts/audit/__init__.py")
    _git(pr, "-c", "advice.detachedHead=false", "checkout", "-q", "--detach", head)
    assert _git(pr, "rev-parse", "HEAD") == head
    return pr


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_seals_yml_refuses_a_pull_request_that_moves_its_own_gate(
    origin: Origin, tmp_path: Path
) -> None:
    pr = _checkout_pull_request(origin, tmp_path, origin.neutered)
    runner = tmp_path / "runner"
    runner.mkdir()
    steps = Runner(runner, {"github.base_ref": "main"})
    mains = steps.run(_seals_step(MAINS_COPY), pr)
    assert mains.code == 1, mains.output
    assert DEVIATIONS in mains.output
    assert f"judged {origin.neutered}" in mains.output
    # The negative control: the pull request's own copy of the gate passes it (S8-M-95).
    own = steps.run(_seals_step(OWN_COPY), pr)
    assert own.code == 0, own.output


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_seals_yml_passes_a_pull_request_that_changes_nothing_sealed(
    origin: Origin, tmp_path: Path
) -> None:
    pr = _checkout_pull_request(origin, tmp_path, origin.clean)
    runner = tmp_path / "runner"
    runner.mkdir()
    steps = Runner(runner, {"github.base_ref": "main"})
    for name in (MAINS_COPY, OWN_COPY):
        ran = steps.run(_seals_step(name), pr)
        assert ran.code == 0, (name, ran.output)


# --- The checkers judge what git stores (F-136) -----------------------------------------------
#
# The checkers read a checkout, and git writes a checkout through the checked commit's own
# .gitattributes. A pull request that stored a frozen file as other bytes, and gave it an encoding
# that writes those bytes as its sealed ones, passed all four checkers on an ordinary checkout,
# while git, and every archive of the commit, held other bytes (measured on the laptop with this
# file, truth session 8's close). Each workflow's checkout applies no attribute and no line-ending
# conversion, so the checkers read the bytes git stores.

RAW_CHECKOUT = "Check the commit out with no attributes"
NO_ATTRIBUTES = 'empty="$(git hash-object -t tree -w /dev/null)"'
CHECKOUT = '-c core.autocrlf=false --attr-source="$empty" worktree add --detach'


def _checker_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [step for step in steps if "docs/truth/sealed/check_" in str(step.get("run", ""))]


def _run_checkers(tree: Path) -> dict[str, tuple[int, str]]:
    found: dict[str, tuple[int, str]] = {}
    for step in _checker_steps(_steps()):
        done = subprocess.run(
            [sys.executable, "-I", *str(step["run"]).split()[2:]],
            cwd=tree, capture_output=True, text=True, check=False,
        )  # fmt: skip
        found[str(step["name"])] = (done.returncode, done.stdout + done.stderr)
    return found


def test_both_workflows_check_what_git_stores() -> None:
    seals = [dict(step) for step in _load(SEALS)["jobs"]["seals"]["steps"]]
    for steps, tree in ((_steps(), WORKTREE), (seals, RAW)):
        made = [step for step in steps if "worktree add" in str(step.get("run", ""))]
        assert len(made) == 1, [step.get("name") for step in steps]
        run = str(made[0]["run"])
        assert NO_ATTRIBUTES in run and CHECKOUT in run, run
        checkers = _checker_steps(steps)
        assert len(checkers) == 4
        assert steps.index(made[0]) < steps.index(checkers[0])
        for step in checkers:
            assert step.get("working-directory") == tree, step.get("name")


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_main_s_rules_judge_what_git_stores_not_what_a_checkout_shows(
    origin: Origin, tmp_path: Path
) -> None:
    base = _checkout_main(origin, tmp_path)
    # The negative control: an ordinary checkout writes the sealed bytes, and every checker
    # passes it. The pull request's own attributes are all that hide the change.
    _git(base, "fetch", "-q", "--no-tags", "origin", origin.encoded)
    ordinary = tmp_path / "ordinary"
    _git(base, "-c", "core.autocrlf=false", "worktree", "add", "--detach", str(ordinary),
         origin.encoded)  # fmt: skip
    original = _git_bytes(base, "show", f"{origin.main}:{FROZEN}")
    stored = _git_bytes(base, "show", f"{origin.encoded}:{FROZEN}")
    assert stored != original
    assert (ordinary / FROZEN).read_bytes() == original
    assert {name: code for name, (code, _) in _run_checkers(ordinary).items()} == {
        "The seal of PREREG-1 holds": 0,
        "Freeze W holds": 0,
        "Deviation 1 holds": 0,
        "Freeze C holds": 0,
    }
    # The job: main's gate passes it (nothing in the sealed folder changed), and its checkout
    # holds what git stores, which freeze W refuses by name.
    runner = tmp_path / "runner"
    runner.mkdir()
    ran = _run_job(base, runner, "3", origin.encoded)
    last = ran[-1]
    assert "check_freeze_w" in last.run, [(r.run, r.code) for r in ran]
    assert last.code == 1 and FROZEN in last.output, last.output
    assert (runner / "pr" / FROZEN).read_bytes() == stored


def _clone_at(origin: Origin, tmp: Path, head: str) -> Path:
    """A clone whose HEAD is ``head`` and that writes no file: the step makes its own checkout.
    The commit is fetched by its id, as in :func:`_checkout_pull_request`."""
    clone = tmp / "clone"
    _git(tmp, "clone", "-q", "--shared", "--no-checkout", str(origin.path), str(clone))
    _git(clone, "fetch", "-q", "--no-tags", "origin", head)
    _git(clone, "update-ref", "--no-deref", "HEAD", head)
    return clone


def _seals_checkers(origin: Origin, tmp: Path, head: str) -> dict[str, int]:
    """seals.yml's checkout and its four checkers, run as GitHub runs them."""
    clone = _clone_at(origin, tmp, head)
    runner = tmp / "runner"
    runner.mkdir()
    steps = Runner(runner, {"github.base_ref": "main"})
    made = steps.run(_seals_step(RAW_CHECKOUT), clone)
    assert made.code == 0, made.output
    seals = [dict(step) for step in _load(SEALS)["jobs"]["seals"]["steps"]]
    return {str(step["name"]): steps.run(step, clone).code for step in _checker_steps(seals)}


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_seals_yml_judges_what_git_stores_not_what_a_checkout_shows(
    origin: Origin, tmp_path: Path
) -> None:
    assert _seals_checkers(origin, tmp_path, origin.encoded) == {
        "The seal of PREREG-1 holds": 0,
        "Freeze W holds": 1,
        "Deviation 1 holds": 0,
        "Freeze C holds": 1,
    }


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_seals_yml_passes_a_clean_commit_checked_out_with_no_attributes(
    origin: Origin, tmp_path: Path
) -> None:
    assert set(_seals_checkers(origin, tmp_path, origin.clean).values()) == {0}
