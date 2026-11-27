"""Sealed files are only ever added. The rules:
- edits fail, except an append to DEVIATIONS.md and an upgraded .ots proof;
- an added file may not be importable;
- a push may not rewrite history."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.audit.sealed_add_only import is_appended, violations

ROOT = Path(__file__).resolve().parents[2]


def test_additions_and_the_two_editable_kinds_pass() -> None:
    diff = (
        "A\tdocs/truth/sealed/FREEZE-W.md\n"
        "A\tdocs/truth/sealed/SHA256SUMS-W\n"
        "A\tdocs/truth/sealed/check_freeze_c.py\n"
        "A\tdocs/truth/sealed/SHA256SUMS-C.ots\n"
        "M\tdocs/truth/sealed/DEVIATIONS.md\n"
        "M\tdocs/truth/sealed/SHA256SUMS.ots\n"
    )
    assert violations(diff) == []


def test_an_edit_or_a_removal_of_a_sealed_file_fails() -> None:
    for line in (
        "M\tdocs/truth/sealed/SHA256SUMS-W",
        "M\tdocs/truth/sealed/prereg-1.json",
        "D\tdocs/truth/sealed/PREREG-1.md",
        "D\tdocs/truth/sealed/SHA256SUMS.ots",
    ):
        assert violations(line + "\n") == [line]


@pytest.mark.parametrize(
    "path",
    [
        "docs/truth/sealed/hashlib.py",
        "docs/truth/sealed/__init__.py",
        "docs/truth/sealed/json.pyc",
        "docs/truth/sealed/re.cpython-311-x86_64-linux-gnu.so",
        "docs/truth/sealed/math.pyd",
        "docs/truth/sealed/x.pth",
        "docs/truth/sealed/pkg/notes.md",
    ],
)
def test_an_importable_file_or_a_folder_may_not_be_added(path: str) -> None:
    assert len(violations(f"A\t{path}\n")) == 1


def test_deviations_may_only_be_appended_to() -> None:
    before = b"# Deviations\r\n\r\n- 1. the calibration\r\n"
    assert is_appended(before, before.replace(b"\r\n", b"\n") + b"- 2. another\n")
    assert not is_appended(before, b"# Deviations\n\n- 1. rewritten\n- 2. another\n")


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def test_a_push_that_rewrites_history_fails(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@invalid")
    _git(repo, "config", "user.name", "test")
    sealed = repo / "docs" / "truth" / "sealed"
    sealed.mkdir(parents=True)
    (sealed / "SHA256SUMS-C").write_text("a\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "freeze")
    frozen = _git(repo, "rev-parse", "HEAD")
    (repo / "notes.md").write_text("later\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "later")
    env = {**os.environ, "PYTHONPATH": str(ROOT)}

    def gate(base: str) -> int:
        return subprocess.run(
            [sys.executable, "-m", "scripts.audit.sealed_add_only", base, "--push"],
            cwd=repo,
            env=env,
            capture_output=True,
            check=False,
        ).returncode

    assert gate(frozen) == 0
    tip = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "--orphan", "rebuilt")
    (sealed / "SHA256SUMS-C").write_text("b\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "rebuilt with other sums")
    assert gate(tip) == 1
