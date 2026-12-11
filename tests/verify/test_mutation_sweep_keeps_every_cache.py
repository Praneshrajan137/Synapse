"""Every target the whole-file mutation sweep measures leaves its mutmut cache in the artifact.

`mutation.yml`'s `mutation` job runs one step per target group, each of which runs mutmut, checks
the survival ceiling with `scripts/check_mutation_threshold.py` and moves `.mutmut-cache` to its
labelled name; the job then uploads `.mutmut-cache-*` as `mutation-results`. GitHub runs a step
with no `shell:` as `bash -e {0}`, so while the Guardrails, Audit and Audit chain walker steps
checked BEFORE they moved, a failing ceiling ended the step with the cache unmoved, and the next
step's `rm -rf .mutmut-cache` deleted the survivors of exactly the target that had failed: sweep
run 48772743701 (2026-12-11) failed the audit ceiling at 19/54 and uploaded no
`.mutmut-cache-audit`, so its survivor ids had to be rebuilt from the job log.

These tests run each sweep step's own script, read from the workflow, the way GitHub runs it, in
the job's order, with a stand-in `mutmut` and the real `scripts/check_mutation_threshold.py`.
"""

from __future__ import annotations

import fnmatch
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "mutation.yml"
CHECKER = ROOT / "scripts" / "check_mutation_threshold.py"
BASH = shutil.which("bash")
CHECK = "check_mutation_threshold.py"

# The files the sweep steps test with `[ -f ... ]` before they mutate. One reward agent is
# enough to exercise the reward loop; the others take its SKIP branch.
TARGETS = (
    "agents/demand_prophet/training/rewards.py",
    "agents/demand_prophet/tests/test_reward.py",
    "orchestrator/guardrails/rules.py",
    "orchestrator/audit/logger.py",
    "orchestrator/audit/chain_walk.py",
)

# `mutmut run` copies the database the test chose into `.mutmut-cache` and exits with the code
# the test chose (mutmut 2.x: bit 1 fatal, bit 2 survivors). Every run is logged, so the test
# counts the measurements the step made.
MUTMUT = """#!/usr/bin/env bash
case "$1" in
  run)
    echo run >> "$MUTMUT_STANDIN_LOG"
    cp "$MUTMUT_STANDIN_DB" .mutmut-cache
    exit "$MUTMUT_STANDIN_EXIT"
    ;;
  results)
    echo "stand-in mutmut results"
    exit 0
    ;;
esac
echo "stand-in mutmut: unexpected arguments: $*" >&2
exit 64
"""


def _workflow() -> dict[str, Any]:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def _sweep_steps() -> list[dict[str, Any]]:
    """The `mutation` job's steps that judge a survival ceiling, in the job's order."""
    steps = _workflow()["jobs"]["mutation"]["steps"]
    sweep = [step for step in steps if CHECK in str(step.get("run", ""))]
    names = [str(step["name"]) for step in sweep]
    for group in ("Reward Functions", "Guardrails", "Audit (", "Audit chain walker"):
        assert any(group in name for name in names), f"no sweep step for {group!r}: {names}"
    for step in sweep:
        assert "shell" not in step, f"{step['name']} runs under GitHub's default bash -e {{0}}"
    return sweep


def _upload_step() -> dict[str, Any]:
    steps = _workflow()["jobs"]["mutation"]["steps"]
    uploads = [step for step in steps if step.get("name") == "Upload mutation results"]
    assert len(uploads) == 1, "the sweep uploads its caches in exactly one step"
    return dict(uploads[0])


def _cache(path: Path, survived: int, killed: int) -> Path:
    conn = sqlite3.connect(path)
    try:
        conn.execute('CREATE TABLE "Mutant" (status TEXT NOT NULL)')
        statuses = ["bad_survived"] * survived + ["ok_killed"] * killed
        conn.executemany('INSERT INTO "Mutant" (status) VALUES (?)', [(s,) for s in statuses])
        conn.commit()
    finally:
        conn.close()
    return path


class Sweep:
    """A work tree laid out like the checkout, a stand-in mutmut, and the real checker."""

    def __init__(self, tmp_path: Path, db: Path, mutmut_exit: int) -> None:
        self.tmp_path = tmp_path
        self.work = tmp_path / "work"
        self.log = tmp_path / "mutmut-runs.log"
        for relative in TARGETS:
            target = self.work / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("", encoding="utf-8")
        (self.work / "scripts").mkdir()
        shutil.copyfile(CHECKER, self.work / "scripts" / CHECKER.name)
        shim = tmp_path / "bin"
        shim.mkdir()
        self._executable(shim / "mutmut", MUTMUT)
        interpreter = Path(sys.executable).as_posix()
        self._executable(shim / "python", f'#!/usr/bin/env bash\nexec "{interpreter}" "$@"\n')
        self.env = {
            **os.environ,
            "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}",
            "MUTMUT_STANDIN_DB": db.as_posix(),
            "MUTMUT_STANDIN_EXIT": str(mutmut_exit),
            "MUTMUT_STANDIN_LOG": self.log.as_posix(),
        }

    @staticmethod
    def _executable(path: Path, body: str) -> None:
        path.write_text(body, encoding="utf-8", newline="\n")
        path.chmod(0o755)

    def run(self, step: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        script = self.tmp_path / "step.sh"
        script.write_text(str(step["run"]), encoding="utf-8", newline="\n")
        return subprocess.run(
            [str(BASH), "-e", script.as_posix()],
            cwd=self.work, env=self.env, capture_output=True, text=True, check=False, timeout=120,
        )  # fmt: skip

    def measurements(self) -> int:
        if not self.log.exists():
            return 0
        return len(self.log.read_text(encoding="utf-8").splitlines())

    def kept(self) -> list[Path]:
        caches = self.work.iterdir()
        return sorted(path for path in caches if path.name.startswith(".mutmut-cache-"))


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_every_measured_cache_survives_a_sweep_whose_every_ceiling_fails(tmp_path: Path) -> None:
    """The incident's shape: one step fails its ceiling and the next one still runs."""
    db = _cache(tmp_path / "over.db", survived=19, killed=35)  # run 48772743701's audit numbers
    sweep = Sweep(tmp_path, db, mutmut_exit=2)
    steps = _sweep_steps()
    for later in steps[1:]:
        assert "!cancelled()" in str(later.get("if", "")), (
            f"{later['name']} must run after an earlier ceiling failed"
        )
    for step in steps:
        done = sweep.run(step)
        assert done.returncode != 0, f"{step['name']} passed a 35% survival:\n{done.stdout}"
        assert "- FAIL" in done.stdout, f"{step['name']}:\n{done.stdout}\n{done.stderr}"

    kept = sweep.kept()
    assert len(kept) == sweep.measurements() == len(steps), (
        f"{sweep.measurements()} measurements, caches kept: {[path.name for path in kept]}"
    )
    assert not (sweep.work / ".mutmut-cache").exists(), "a measured cache was left unmoved"
    assert all(path.read_bytes() == db.read_bytes() for path in kept)
    upload = _upload_step()
    assert upload.get("if") == "always()", "the caches upload even when a ceiling failed"
    assert upload["with"].get("include-hidden-files") is True
    pattern = str(upload["with"]["path"])
    assert all(fnmatch.fnmatch(path.name, pattern) for path in kept), pattern


@pytest.mark.skipif(BASH is None, reason="no bash")
@pytest.mark.parametrize("index", range(4))
def test_a_ceiling_met_passes_and_keeps_its_cache(tmp_path: Path, index: int) -> None:
    """The check reads the cache where the step moved it; a pass is a pass."""
    step = _sweep_steps()[index]
    db = _cache(tmp_path / "under.db", survived=0, killed=54)
    sweep = Sweep(tmp_path, db, mutmut_exit=0)
    done = sweep.run(step)
    assert done.returncode == 0, f"{step['name']}:\n{done.stdout}\n{done.stderr}"
    assert "- PASS" in done.stdout, done.stdout
    assert len(sweep.kept()) == sweep.measurements() == 1


@pytest.mark.skipif(BASH is None, reason="no bash")
@pytest.mark.parametrize("index", range(4))
def test_a_mutmut_crash_still_fails_the_step(tmp_path: Path, index: int) -> None:
    """A crash is not a measurement: the step ends with mutmut's own status, before any check."""
    step = _sweep_steps()[index]
    db = _cache(tmp_path / "under.db", survived=0, killed=54)
    sweep = Sweep(tmp_path, db, mutmut_exit=1)
    done = sweep.run(step)
    assert done.returncode == 1, f"{step['name']}:\n{done.stdout}\n{done.stderr}"
    assert "[mutation-threshold]" not in done.stdout + done.stderr
