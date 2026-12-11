"""The confirmatory attempt's operator scripts (scripts/attempt_ops): they parse, they name no
account and no local path, and the re-run helper issues only `--failed`, reading the run's attempt
before it asks again (truth session 7, E-TP-25 and E-TP-27). `gh` is never run for real here: a
stand-in on PATH answers as GitHub did on 2026-12-03, when a re-run request answered HTTP 502 and
had begun."""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OPS = ROOT / "scripts" / "attempt_ops"
SHELL = sorted(OPS.glob("*.sh"))
PYTHON = sorted(OPS.glob("*.py"))
BASH = shutil.which("bash")


def test_every_script_is_here() -> None:
    names = {p.name for p in SHELL + PYTHON}
    assert names == {
        "after_run.sh", "dispatch.sh", "rerun_failed.sh", "t_minus_60.sh", "blind_sums.py",
        "ots_stamp.py", "ots_upgrade.py", "ots_info.py", "btc_check.py",
    }  # fmt: skip


@pytest.mark.skipif(BASH is None, reason="no bash")
@pytest.mark.parametrize("script", SHELL, ids=lambda p: p.name)
def test_every_shell_script_parses(script: Path) -> None:
    assert subprocess.run([str(BASH), "-n", str(script)], check=False).returncode == 0


@pytest.mark.parametrize("script", PYTHON, ids=lambda p: p.name)
def test_every_python_script_compiles(script: Path, tmp_path: Path) -> None:
    py_compile.compile(str(script), cfile=str(tmp_path / "out.pyc"), doraise=True)


def _owner() -> str:
    """The repository's owner, from the origin remote, so this test names no account either."""
    url = subprocess.run(
        ["git", "remote", "get-url", "origin"], capture_output=True, text=True, check=True, cwd=ROOT
    ).stdout.strip()
    return url.split("github.com", 1)[1].lstrip(":/").split("/", 1)[0]


def test_no_script_names_an_account_or_a_local_path() -> None:
    owner = _owner()
    assert owner
    for script in SHELL + PYTHON:
        text = script.read_text(encoding="utf-8")
        assert owner not in text, f"{script.name} names the owner's account"
        for local in ("C:/Users", "C:\\Users", "/c/Users", "AppData", ".gl_scratch"):
            assert local not in text, f"{script.name} names a local path ({local})"


@pytest.mark.parametrize("script", SHELL, ids=lambda p: p.name)
def test_every_shell_script_reads_the_repository_from_origin(script: Path) -> None:
    assert 'SLUG="$(git remote get-url origin)"' in script.read_text(encoding="utf-8")


STAND_IN = """#!/usr/bin/env bash
# A stand-in gh for rerun_failed.sh. MODE:
#   accepted       the re-run answers HTTP 502 but begins;
#   lost           it answers HTTP 502 and does not begin;
#   succeeded      the run succeeded;
#   blind          it answers HTTP 502, and every read of the run fails after it, transiently;
#   refused        it answers HTTP 403: a refusal, not a lost request;
#   gone           every read of the run answers HTTP 404;
#   garbled-first  the first read gives no number for the attempt;
#   garbled-after  it answers HTTP 502, and the next read gives no number for the attempt;
#   notoken        the owner's stored login gives no token;
#   settling       it answers HTTP 502, and the next read shows the same attempt, queued.
# Every re-run request is logged to calls, and every read of the run's state to reads.
state="$SHIM_DIR/state"; [ -f "$state" ] || echo 3 > "$state"
case "$*" in
  "auth token"*) [ "$MODE" = notoken ] && exit 1; echo stand-in-token ;;
  "run view"*"attempt,status,conclusion"*)
    echo read >> "$SHIM_DIR/reads"
    if [ "$MODE" = gone ]; then echo "HTTP 404: Not Found" >&2; exit 1; fi
    if [ "$MODE" = blind ] && [ -f "$SHIM_DIR/requested" ]; then echo "HTTP 502" >&2; exit 1; fi
    if [ "$MODE" = garbled-first ]; then echo "null completed failure"; exit 0; fi
    if [ "$MODE" = settling ] && [ -f "$SHIM_DIR/requested" ]; then echo "3 queued none"; exit 0; fi
    if [ "$MODE" = garbled-after ] && [ -f "$SHIM_DIR/requested" ]; then
      echo "x completed failure"; exit 0
    fi
    a=$(cat "$state")
    if [ "$MODE" = succeeded ]; then echo "3 completed success"
    elif [ "$a" = 3 ]; then echo "3 completed failure"; else echo "$a in_progress none"; fi ;;
  "run view"*"jobs"*) echo "  failure  part W L 5/10" ;;
  "run rerun"*"--failed"*)
    echo "failed $*" >> "$SHIM_DIR/calls"
    touch "$SHIM_DIR/requested"
    [ "$MODE" = accepted ] && echo 4 > "$state"
    if [ "$MODE" = refused ]; then
      echo "HTTP 403: Must have admin rights to Repository." >&2; exit 1
    fi
    echo "failed to rerun: HTTP 502: Server Error" >&2; exit 1 ;;
  "run rerun"*) echo "WHOLE $*" >> "$SHIM_DIR/calls"; exit 1 ;;
  *) echo "unexpected: $*" >&2; exit 2 ;;
esac
"""


def _rerun(mode: str, tmp_path: Path) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    shim = tmp_path / "bin"
    shim.mkdir(parents=True)
    gh = shim / "gh"
    gh.write_text(STAND_IN, encoding="utf-8", newline="\n")
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}"}
    env.update(SHIM_DIR=str(tmp_path), MODE=mode, PAUSE_SCALE="0")
    done = subprocess.run(
        [str(BASH), str(OPS / "rerun_failed.sh"), "999"],
        capture_output=True, text=True, check=False, cwd=ROOT, env=env, timeout=120,
    )  # fmt: skip
    calls = tmp_path / "calls"
    return done, calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_rerun_that_answered_502_but_began_is_not_asked_again(tmp_path: Path) -> None:
    done, calls = _rerun("accepted", tmp_path)
    assert "had begun anyway: attempt 4" in done.stdout
    assert len(calls) == 1 and calls[0].startswith("failed")


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_rerun_that_was_lost_is_asked_once_more_then_stops(tmp_path: Path) -> None:
    done, calls = _rerun("lost", tmp_path)
    assert "asking once more" in done.stdout and "STOP" in done.stdout
    assert len(calls) == 2 and all(c.startswith("failed") for c in calls)


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_run_that_succeeded_is_not_re_run_and_nothing_is_ever_re_run_whole(
    tmp_path: Path,
) -> None:
    done, calls = _rerun("succeeded", tmp_path)
    assert "STOP" in done.stdout and done.returncode == 1
    assert calls == []
    for mode in ("accepted", "lost"):
        _, made = _rerun(mode, tmp_path / mode)
        assert not any(c.startswith("WHOLE") for c in made)


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_rerun_whose_attempt_cannot_be_read_after_an_error_stops_and_never_asks_again(
    tmp_path: Path,
) -> None:
    """An unread attempt is not an unmoved one: the request may have begun a re-run, so asking
    again could start a second (CodeRabbit's review of #142)."""
    done, calls = _rerun("blind", tmp_path)
    assert done.returncode == 1
    assert "STOP" in done.stdout and "could not be read after the error" in done.stdout
    assert "asking once more" not in done.stdout
    assert len(calls) == 1 and calls[0].startswith("failed")


def _reads(tmp_path: Path) -> int:
    reads = tmp_path / "reads"
    return len(reads.read_text(encoding="utf-8").splitlines()) if reads.exists() else 0


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_no_token_from_the_owners_login_stops_before_any_call(tmp_path: Path) -> None:
    """Without the owner's token, gh would act through whichever account the CLI has active."""
    done, calls = _rerun("notoken", tmp_path)
    assert done.returncode == 1
    assert "STOP  the owner's stored login gave no token" in done.stdout
    assert calls == [] and _reads(tmp_path) == 0


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_run_github_does_not_find_is_read_once_not_three_times(tmp_path: Path) -> None:
    """A 404 is an answer, and is not tried again."""
    done, calls = _rerun("gone", tmp_path)
    assert done.returncode == 1 and "STOP  the run's state could not be read" in done.stdout
    assert _reads(tmp_path) == 1 and calls == []


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_refused_request_is_not_asked_again(tmp_path: Path) -> None:
    """A refusal (HTTP 403) did not take effect and will not on a second try: it stops."""
    done, calls = _rerun("refused", tmp_path)
    assert done.returncode == 1 and "refused, not lost" in done.stdout
    assert "asking once more" not in done.stdout
    assert len(calls) == 1


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_an_attempt_that_reads_as_no_number_stops_before_any_request(tmp_path: Path) -> None:
    done, calls = _rerun("garbled-first", tmp_path)
    assert done.returncode == 1 and "STOP  the run's attempt read as 'null'" in done.stdout
    assert calls == []


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_an_attempt_that_reads_as_no_number_after_an_error_is_not_asked_again(
    tmp_path: Path,
) -> None:
    done, calls = _rerun("garbled-after", tmp_path)
    assert done.returncode == 1 and "STOP  the run's attempt read as 'x'" in done.stdout
    assert len(calls) == 1


@pytest.mark.skipif(BASH is None, reason="no bash")
def test_a_run_that_moved_on_without_a_new_attempt_is_not_asked_again(tmp_path: Path) -> None:
    """The same attempt, now queued: a request may still be settling, so it stops."""
    done, calls = _rerun("settling", tmp_path)
    assert done.returncode == 1 and "may still be settling" in done.stdout
    assert "asking once more" not in done.stdout
    assert len(calls) == 1
