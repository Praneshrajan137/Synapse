"""dispatch.sh, the confirmatory attempt's one dispatch (CodeRabbit's review of #142).

A workflow dispatch names a branch, not a commit, so the attempt would run on whatever `main` holds
at that moment. The script reads `main`'s head from the remote just before dispatching, and the new
run's head just after. It stops without the owner's token, and never dispatches twice.

Nothing here reaches GitHub. The script runs in a clone of a local repository, whose `origin` is a
local bare repository that `git ls-remote` reads, with a stand-in for `gh`."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "attempt_ops" / "dispatch.sh"
BASH = shutil.which("bash")
GIT = shutil.which("git")
NONCE = "0123456789abcdef0123456789abcdef"

# MODE: ok (the dispatch succeeds), errored (it answers HTTP 502 but starts the run), norun (no run
# appears), notoken (the owner's login gives no token), listfail (the listing before the dispatch
# fails). Before the dispatch, the run listing gives
# EARLIER, the runs that already carry the nonce. After it, the first listing gives AFTER_FIRST if
# set, and every listing then AFTER (default: the new run 555 on RUN_HEAD), one run per line.
# Every call is logged to gh_calls.
GH = """#!/usr/bin/env bash
echo "$*" >> "$SHIM_DIR/gh_calls"
case "$*" in
  "auth token"*) [ "$MODE" = notoken ] && exit 1; echo stand-in-token ;;
  "workflow run confirm.yml"*)
    echo "$*" >> "$SHIM_DIR/dispatches"
    if [ "$MODE" = errored ]; then echo "HTTP 502: Bad Gateway" >&2; exit 1; fi ;;
  "run list"*"--workflow confirm.yml"*)
    if [ ! -f "$SHIM_DIR/dispatches" ]; then
      if [ "$MODE" = listfail ]; then echo "HTTP 502: Bad Gateway" >&2; exit 1; fi
      [ -n "${EARLIER:-}" ] && printf '%b\n' "$EARLIER"; exit 0
    fi
    [ "$MODE" = norun ] && exit 0
    n=$(cat "$SHIM_DIR/lists" 2>/dev/null || echo 0); echo $((n + 1)) > "$SHIM_DIR/lists"
    if [ "$n" = 0 ] && [ -n "${AFTER_FIRST:-}" ]; then printf '%b\n' "$AFTER_FIRST"; exit 0; fi
    printf '%b\n' "${AFTER:-555 $RUN_HEAD}" ;;
  *) echo "unexpected gh: $*" >&2; exit 2 ;;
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
    seed.mkdir()
    _git("init", "-q", "-b", "main", cwd=seed)
    (seed / "record.txt").write_text("the record\n", encoding="utf-8")
    _git("add", "record.txt", cwd=seed)
    _git("commit", "-q", "-m", "the record's merge", cwd=seed)
    _git("init", "-q", "--bare", "-b", "main", str(tmp_path / "origin.git"), cwd=tmp_path)
    _git("push", "-q", str(tmp_path / "origin.git"), "main", cwd=seed)
    _git("clone", "-q", str(tmp_path / "origin.git"), str(tmp_path / "work"), cwd=tmp_path)
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "gh").write_text(GH, encoding="utf-8", newline="\n")
    (shim / "gh").chmod(0o755)
    return tmp_path / "work"


def _dispatch(
    work: Path, record: str, mode: str = "ok", run_head: str = "", **runs: str
) -> tuple[str, int]:
    """Run dispatch.sh in ``work``; ``runs`` sets EARLIER, AFTER_FIRST and AFTER."""
    shim = work.parent / "bin"
    env = {
        **os.environ,
        "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}",
        "SHIM_DIR": str(work.parent),
        "MODE": mode,
        "RUN_HEAD": run_head or record,
        "PAUSE_SCALE": "0",
        "LOOK_TRIES": "2",
        **runs,
    }
    env.pop("GH_TOKEN", None)
    done = subprocess.run(
        [str(BASH), str(SCRIPT), NONCE, record],
        cwd=work, capture_output=True, text=True, check=False, env=env, timeout=120,
    )  # fmt: skip
    log = work.parent / "dispatches"
    calls = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    return done.stdout + done.stderr, calls


skip = pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")


@skip
def test_main_at_the_records_merge_is_dispatched_once_and_its_run_named(clone: Path) -> None:
    record = _git("rev-parse", "HEAD", cwd=clone)
    out, calls = _dispatch(clone, record)
    assert calls == 1, out
    assert f"run 555, on the record's merge {record[:12]}" in out


@skip
def test_main_that_moved_after_the_check_is_not_dispatched(clone: Path) -> None:
    """The guard reads main from the remote just before dispatching, not from the local clone."""
    record = _git("rev-parse", "HEAD", cwd=clone)
    seed = clone.parent / "seed"
    (seed / "later.txt").write_text("merged after T-5\n", encoding="utf-8")
    _git("add", "later.txt", cwd=seed)
    _git("commit", "-q", "-m", "a merge after T-5", cwd=seed)
    _git("push", "-q", str(clone.parent / "origin.git"), "main", cwd=seed)
    out, calls = _dispatch(clone, record)
    assert calls == 0, out
    assert "STOP  main's head is" in out and "main moved. Nothing was dispatched." in out


@skip
def test_no_token_from_the_owners_login_dispatches_nothing(clone: Path) -> None:
    out, calls = _dispatch(clone, _git("rev-parse", "HEAD", cwd=clone), mode="notoken")
    assert calls == 0
    assert "STOP  the owner's stored login gave no token" in out


@skip
def test_a_run_on_another_commit_is_named_with_its_cancel_command(clone: Path) -> None:
    record = _git("rev-parse", "HEAD", cwd=clone)
    out, calls = _dispatch(clone, record, run_head="f" * 40)
    assert calls == 1
    assert "STOP  run 555 is on ffffffffffff, not the record's merge" in out
    assert "gh run cancel 555" in out


@skip
def test_an_errored_dispatch_is_looked_for_and_never_sent_twice(clone: Path) -> None:
    record = _git("rev-parse", "HEAD", cwd=clone)
    out, calls = _dispatch(clone, record, mode="errored")
    assert calls == 1
    assert "the dispatch errored" in out and "run 555, on the record's merge" in out


@skip
def test_no_run_appearing_stops_without_a_second_dispatch(clone: Path) -> None:
    out, calls = _dispatch(clone, _git("rev-parse", "HEAD", cwd=clone), mode="norun")
    assert calls == 1
    assert "STOP  no new run carrying the nonce appeared" in out


@skip
def test_a_record_that_is_not_a_commit_here_dispatches_nothing(clone: Path) -> None:
    out, calls = _dispatch(clone, "deadbeef" * 5)
    assert calls == 0
    assert "is not a commit here" in out


@skip
def test_mains_head_that_cannot_be_read_dispatches_nothing(clone: Path) -> None:
    record = _git("rev-parse", "HEAD", cwd=clone)
    _git("remote", "set-url", "origin", str(clone.parent / "nowhere.git"), cwd=clone)
    out, calls = _dispatch(clone, record)
    assert calls == 0
    assert "STOP  main's head could not be read from GitHub" in out


@skip
def test_an_earlier_run_of_the_nonce_is_never_taken_for_the_new_one(clone: Path) -> None:
    """After a refusal before any part, the nonce is usable again, and its earlier run is still
    listed. The new run may not be listed yet on the first look."""
    record = _git("rev-parse", "HEAD", cwd=clone)
    earlier = f"444 {record}"
    out, calls = _dispatch(
        clone, record, EARLIER=earlier, AFTER_FIRST=earlier, AFTER=f"{earlier}\n555 {record}"
    )
    assert calls == 1, out
    assert f"run 555, on the record's merge {record[:12]}" in out
    assert "run 444," not in out


@skip
def test_two_new_runs_of_the_nonce_stop(clone: Path) -> None:
    record = _git("rev-parse", "HEAD", cwd=clone)
    out, calls = _dispatch(clone, record, AFTER=f"555 {record}\n556 {record}")
    assert calls == 1
    assert "STOP  2 new runs carry this nonce" in out


@skip
def test_every_actions_call_names_the_repository_it_checked(clone: Path) -> None:
    out, calls = _dispatch(clone, _git("rev-parse", "HEAD", cwd=clone))
    assert calls == 1, out
    logged = (clone.parent / "gh_calls").read_text(encoding="utf-8").splitlines()
    actions = [line for line in logged if not line.startswith("auth token")]
    assert actions and all("--repo " in line for line in actions), actions


@skip
def test_runs_that_cannot_be_listed_before_the_dispatch_dispatch_nothing(clone: Path) -> None:
    """Without the runs that already carry the nonce, the new run could not be told from them."""
    out, calls = _dispatch(clone, _git("rev-parse", "HEAD", cwd=clone), mode="listfail")
    assert calls == 0
    assert "STOP  the runs of confirm.yml could not be listed. Nothing was dispatched." in out
