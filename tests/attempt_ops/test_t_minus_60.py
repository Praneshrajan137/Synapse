"""t_minus_60.sh on a confirm.yml run that GitHub still shows queued (CodeRabbit's review of #142).

A re-run requested minutes ago and a record stranded for days can look the same in their jobs:
neither lists a job of its latest attempt that is not complete. The check reads the latest
attempt's jobs, not every attempt's, and takes a run as a stale record only when GitHub has not
updated it for a day. Before that review, a fresh re-run passed as stale, because every job of its
earlier attempt was complete.

Nothing here reaches GitHub: the script runs in a clone of a local repository, with stand-ins for
`gh` and `curl`. The clock check stops it before 2026-12-11, and the tests read only the lines about
queued runs."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "attempt_ops" / "t_minus_60.sh"
BASH = shutil.which("bash")
GIT = shutil.which("git")
NONCE = "0123456789abcdef0123456789abcdef"
SUMS_C = "9a56c70c3f739cab6d8465fe8cb233481e64026a11f7f2f9c2a3b286f88ac6d6"
WORKFLOW = b"name: Confirmatory run\n"

# QUEUED is the one line the run listing answers: "<run id> <latest attempt> <updatedAt>".
GH = """#!/usr/bin/env bash
case "$*" in
  "auth token"*) echo stand-in-token ;;
  "run list --workflow confirm.yml --status completed"*) echo "" ;;
  *"databaseId,status,attempt,updatedAt"*) echo "$QUEUED" ;;
  *"runs/111/attempts/2/jobs"*) : ;;
  *"runs/111/jobs?filter=all"*) printf 'completed\\ncompleted\\n' ;;
  *"status,workflowName"*) echo "" ;;
  *"displayTitle"*) echo 0 ;;
  *) echo "unexpected gh: $*" >&2; exit 2 ;;
esac
"""

CURL = """#!/usr/bin/env bash
case "$*" in
  *components.json*)
    printf '%s' '{"components":[{"name":"Actions","status":"operational"},' \
      '{"name":"API Requests","status":"operational"},' \
      '{"name":"Git Operations","status":"operational"},' \
      '{"name":"Webhooks","status":"operational"}]}' ;;
  *unresolved.json*) echo '{"incidents":[]}' ;;
  *api.github.com/repos/*) echo '{"visibility":"public"}' ;;
  *) echo "unexpected curl: $*" >&2; exit 2 ;;
esac
"""


def _git(*args: str, cwd: Path) -> str:
    identity = {
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    done = subprocess.run(
        [str(GIT), *args], cwd=cwd, check=True, capture_output=True, text=True,
        env={**os.environ, **identity},
    )  # fmt: skip
    return done.stdout.strip()


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    seed = tmp_path / "seed"
    files = {
        f"docs/truth/confirm/attempts/{NONCE}.json": json.dumps(
            {"freeze_c_sums_sha256": SUMS_C, "nonce": NONCE, "round": 34714612}
        ).encode(),
        ".github/workflows/confirm.yml": WORKFLOW,
        "docs/truth/proof/SHA256SUMS-BLIND": b"stand-in sums\n",
        "docs/truth/proof/SHA256SUMS-BLIND.ots": b"stand-in proof",
    }
    for rel, data in files.items():
        (seed / rel).parent.mkdir(parents=True, exist_ok=True)
        (seed / rel).write_bytes(data)
    _git("init", "-q", "-b", "main", cwd=seed)
    _git("add", "-A", cwd=seed)
    _git("commit", "-q", "-m", "record", cwd=seed)
    _git("init", "-q", "--bare", "-b", "main", str(tmp_path / "origin.git"), cwd=tmp_path)
    _git("push", "-q", str(tmp_path / "origin.git"), "main", cwd=seed)
    _git("clone", "-q", str(tmp_path / "origin.git"), str(tmp_path / "work"), cwd=tmp_path)
    shim = tmp_path / "bin"
    shim.mkdir()
    for name, text in (("gh", GH), ("curl", CURL)):
        (shim / name).write_text(text, encoding="utf-8", newline="\n")
        (shim / name).chmod(0o755)
    return tmp_path / "work"


def _t_minus_60(work: Path, updated: dt.datetime) -> str:
    shim = work.parent / "bin"
    stamp = updated.strftime("%Y-%m-%dT%H:%M:%SZ")
    env = {
        **os.environ,
        "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}",
        "QUEUED": f"111 2 {stamp}",
        "OTS_PY": "",
    }
    env.pop("GH_TOKEN", None)
    merge = _git("rev-parse", "HEAD", cwd=work)
    done = subprocess.run(
        [str(BASH), str(SCRIPT), NONCE, merge, hashlib.sha256(WORKFLOW).hexdigest()],
        cwd=work, capture_output=True, text=True, check=False, env=env, timeout=120,
    )  # fmt: skip
    return done.stdout


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_a_re_run_requested_minutes_ago_stops_the_dispatch(clone: Path) -> None:
    out = _t_minus_60(clone, dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5))
    assert "STOP  run(s) 111 of confirm.yml are queued or running" in out, out
    assert "stale record" not in out


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_a_record_stranded_for_days_with_no_open_job_is_stale(clone: Path) -> None:
    out = _t_minus_60(clone, dt.datetime.now(dt.UTC) - dt.timedelta(days=3))
    assert "PASS  no live run of confirm.yml; stale record(s)" in out, out
    assert "queued or running" not in out


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_the_rest_of_the_checks_read_this_stand_in_world(clone: Path) -> None:
    """The harness itself: the checks around the queued runs pass here, so a failure above is the
    queued-run check's own."""
    out = _t_minus_60(clone, dt.datetime.now(dt.UTC) - dt.timedelta(days=3))
    for line in (
        "PASS  GitHub lists Actions, API Requests, Git Operations and Webhooks as operational",
        "PASS  the repository reads anonymously, and is public",
        "PASS  main's head is the record's merge",
        "PASS  the record is on main and names this nonce, R_C and freeze C's sums",
        "PASS  the workflow on main is the rehearsed one",
        "PASS  no run has carried this nonce",
        "WARN  the blind words' stamp was not checked",
    ):
        assert line in out, (line, out)
