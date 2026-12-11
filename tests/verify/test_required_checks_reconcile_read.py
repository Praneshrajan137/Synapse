"""The live read in `required-checks-reconcile.yml` hands every outcome to the gate.

GitHub runs a `run:` step with no `shell:` as `bash -e {0}` (the job log prints it). `set -uo
pipefail` adds options and does not clear `-e`, so before this repair a failed `gh api` read ended
the step at once with exit 1: `read_exit_code` was never written, the reconcile step that exists to
CLASSIFY the failure never ran, and every scheduled run from 2026-11-02 to 2026-12-07 failed with
no reason recorded (the read is refused with HTTP 403 "Resource not accessible by integration" to
the workflow's own token). These tests run the step's own script, read from the workflow, the way
GitHub runs it, with a stand-in `gh`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "required-checks-reconcile.yml"
BASH = shutil.which("bash")

# The answer the workflow's token got on 2026-12-07 (run 47913378192's uploaded gh-api-error.txt).
REFUSED = 'echo "gh: Resource not accessible by integration (HTTP 403)" >&2; exit 1'
PROTECTED = 'echo \'{"required_status_checks":{"strict":true,"contexts":[]}}\'; exit 0'


def _read_step_script() -> str:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = document["jobs"]["reconcile"]["steps"]
    matches = [step for step in steps if step.get("id") == "read"]
    assert len(matches) == 1, "the workflow has exactly one step with id 'read'"
    step = matches[0]
    assert "shell" not in step, "the step runs under GitHub's default shell, bash -e {0}"
    return str(step["run"])


def _run_as_github(tmp_path: Path, gh_body: str) -> tuple[int, dict[str, str], Path]:
    shim = tmp_path / "bin"
    shim.mkdir()
    gh = shim / "gh"
    gh.write_text(f"#!/usr/bin/env bash\n{gh_body}\n", encoding="utf-8", newline="\n")
    gh.chmod(0o755)
    script = tmp_path / "step.sh"
    script.write_text(_read_step_script(), encoding="utf-8", newline="\n")
    output = tmp_path / "github_output"
    output.write_text("", encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    env = {
        **os.environ,
        "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}",
        "GITHUB_OUTPUT": output.as_posix(),
        "GITHUB_REPOSITORY": "owner/repo",
        "BRANCH": "main",
        "GH_TOKEN": "stand-in",
    }
    done = subprocess.run(
        [str(BASH), "-e", script.as_posix()],
        cwd=work, env=env, capture_output=True, text=True, check=False, timeout=60,
    )  # fmt: skip
    values = dict(
        line.split("=", 1)
        for line in output.read_text(encoding="utf-8").splitlines()
        if "=" in line
    )
    return done.returncode, values, work


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_refused_read_is_recorded_for_the_gate_not_aborted(tmp_path: Path) -> None:
    code, values, work = _run_as_github(tmp_path, REFUSED)
    assert code == 0, "the step must end on its own printf, leaving the verdict to the gate"
    assert values.get("read_exit_code") == "1", values
    assert values.get("read_at"), values
    assert "HTTP 403" in (work / "gh-api-error.txt").read_text(encoding="utf-8")


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_successful_read_is_recorded_with_its_body(tmp_path: Path) -> None:
    code, values, work = _run_as_github(tmp_path, PROTECTED)
    assert code == 0
    assert values.get("read_exit_code") == "0", values
    assert '"required_status_checks"' in (work / "live-protection.json").read_text(encoding="utf-8")
