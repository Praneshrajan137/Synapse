"""after_run.sh across tries (CodeRabbit's review of #142): each try archives into a folder of its
own, so an earlier try's report is never shown as this try's verdict, and an earlier try's archive
is kept, never overwritten (F-65: it may hold parts that GitHub has deleted since).

Nothing here reaches GitHub or the real checker. The script runs in a clone of a local repository;
stand-ins for `gh` and for the checker's Python answer as each scenario needs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "attempt_ops" / "after_run.sh"
BASH = shutil.which("bash")
GIT = shutil.which("git")

GH = """#!/usr/bin/env bash
case "$*" in "auth token"*) echo stand-in-token ;; *) echo "unexpected gh: $*" >&2; exit 2 ;; esac
"""

# The checker's stand-in. CHECKER: pass or fail (it checks, writes its archive last and says so),
# noresults (it passes, but its archive holds no results files),
# crash (it stops before writing anything, as an HTTP 502 left unretried would), partial (it
# writes report.json, then stops before the rest and before saying it wrote the archive).
# Every other call goes to the real Python: after_run.sh reads the report with `-I -c`.
CHECKER = """#!/usr/bin/env bash
if [ "$1" = "-I" ] && [ "$2" = "-c" ]; then exec "$REAL_PY" "$@"; fi
if [ "$1" = "-m" ] && [ "$2" = "scripts.check_run" ]; then
  archive=""; prev=""
  for a in "$@"; do [ "$prev" = "--archive" ] && archive="$a"; prev="$a"; done
  case "$CHECKER" in
    pass|fail|noresults)
      ok=true; [ "$CHECKER" = fail ] && ok=false
      mkdir -p "$archive/results"
      printf '{"checks":[{"detail":"%s","name":"run","ok":%s}],"ok":%s}' "$TRY_LABEL" "$ok" "$ok" \\
        > "$archive/report.json"
      [ "$CHECKER" = noresults ] || for world in W W-d1; do
        printf '{"try":"%s"}' "$TRY_LABEL" > "$archive/results/dry-run-$world.json"
      done
      echo "archived 3 files under $archive" >&2
      [ "$CHECKER" != fail ] ;;
    crash) echo "RuntimeError: HTTP 502 from GitHub" >&2; exit 1 ;;
    partial)
      mkdir -p "$archive"
      printf '{"checks":[{"detail":"%s","name":"run","ok":true}],"ok":true}' "$TRY_LABEL" \\
        > "$archive/report.json"
      echo "OSError: No space left on device" >&2; exit 1 ;;
  esac
  exit
fi
echo "unexpected python: $*" >&2; exit 2
"""


def _git(*args: str, cwd: Path) -> None:
    identity = {
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    subprocess.run(
        [str(GIT), *args], cwd=cwd, check=True, capture_output=True, env={**os.environ, **identity}
    )


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    seed = tmp_path / "seed"
    seed.mkdir()
    _git("init", "-q", "-b", "main", cwd=seed)
    (seed / "README.md").write_text("seed\n", encoding="utf-8")
    _git("add", "README.md", cwd=seed)
    _git("commit", "-q", "-m", "seed", cwd=seed)
    _git("init", "-q", "--bare", "-b", "main", str(tmp_path / "origin.git"), cwd=tmp_path)
    _git("push", "-q", str(tmp_path / "origin.git"), "main", cwd=seed)
    _git("clone", "-q", str(tmp_path / "origin.git"), str(tmp_path / "work"), cwd=tmp_path)
    shim = tmp_path / "bin"
    shim.mkdir()
    for name, text in (("gh", GH), ("checker", CHECKER)):
        (shim / name).write_text(text, encoding="utf-8", newline="\n")
        (shim / name).chmod(0o755)
    return tmp_path / "work"


def _try(work: Path, checker: str, label: str) -> subprocess.CompletedProcess[str]:
    shim = work.parent / "bin"
    env = {
        **os.environ,
        "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}",
        "MODE": "dry-run",
        "PY": (shim / "checker").as_posix(),
        "REAL_PY": Path(sys.executable).as_posix(),
        "CHECKER": checker,
        "TRY_LABEL": label,
    }
    return subprocess.run(
        [str(BASH), str(SCRIPT), "999", "", "0" * 64],
        cwd=work, capture_output=True, text=True, check=False, env=env, timeout=120,
    )  # fmt: skip


def _report(work: Path) -> dict[str, object]:
    path = work / "docs" / "truth" / "confirm" / "archive" / "999" / "report.json"
    data: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return data


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_a_failed_try_never_shows_an_earlier_try_as_its_verdict(clone: Path) -> None:
    first = _try(clone, "pass", "one")
    assert first.returncode == 0, first.stdout + first.stderr
    assert "PASSES IN FULL" in first.stdout

    crashed = _try(clone, "crash", "two")
    assert crashed.returncode == 1
    assert "PASSES IN FULL" not in crashed.stdout
    assert "its report is not this try's verdict" in crashed.stdout
    assert _report(clone)["checks"] == [{"detail": "one", "name": "run", "ok": True}]


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_a_new_complete_archive_replaces_the_earlier_one_which_is_kept(clone: Path) -> None:
    assert _try(clone, "pass", "one").returncode == 0
    second = _try(clone, "fail", "three")
    assert second.returncode == 1
    assert "DOES NOT PASS" in second.stdout and "PASSES IN FULL" not in second.stdout
    assert _report(clone)["ok"] is False
    archives = clone / "docs" / "truth" / "confirm" / "archive"
    earlier = sorted(archives.glob("999.earlier-*"))
    assert len(earlier) == 1
    kept = json.loads((earlier[0] / "report.json").read_text(encoding="utf-8"))
    assert kept["ok"] is True
    assert not list(archives.glob(".try-*"))
    copied = clone / "docs" / "truth" / "confirm" / "results" / "dry-run-W.json"
    assert json.loads(copied.read_text(encoding="utf-8")) == {"try": "three"}


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_a_partial_archive_is_kept_apart_and_never_taken_as_the_verdict(clone: Path) -> None:
    """report.json alone does not make an archive: the checker writes it first, and says it wrote
    the archive only after the last file."""
    assert _try(clone, "pass", "one").returncode == 0
    partial = _try(clone, "partial", "two")
    assert partial.returncode == 1
    assert "PASSES IN FULL" not in partial.stdout
    assert _report(clone)["checks"] == [{"detail": "one", "name": "run", "ok": True}]
    kept = sorted((clone / "docs" / "truth" / "confirm" / "archive").glob("999.incomplete-*"))
    assert len(kept) == 1
    assert (
        json.loads((kept[0] / "report.json").read_text(encoding="utf-8"))["checks"][0]["detail"]
        == "two"
    )


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_a_failing_report_gives_no_instruction_to_commit(clone: Path) -> None:
    failing = _try(clone, "fail", "one")
    assert failing.returncode == 1
    assert "DOES NOT PASS" in failing.stdout
    assert "commit the archive and results" not in failing.stdout
    assert "Nothing here is ready to" in failing.stdout


@pytest.mark.skipif(BASH is None or GIT is None, reason="no bash or git")
def test_the_results_folder_never_keeps_an_earlier_trys_copy(clone: Path) -> None:
    """What is committed is the results folder, so an earlier try's copies are moved aside."""
    assert _try(clone, "pass", "one").returncode == 0
    later = _try(clone, "noresults", "two")
    assert later.returncode == 0, later.stdout + later.stderr
    results = clone / "docs" / "truth" / "confirm" / "results"
    assert sorted(results.glob("*.json")) == []
    kept = sorted((clone / "docs" / "truth" / "confirm").glob("results.earlier-*/dry-run-W.json"))
    assert len(kept) == 1
    assert json.loads(kept[0].read_text(encoding="utf-8")) == {"try": "one"}
