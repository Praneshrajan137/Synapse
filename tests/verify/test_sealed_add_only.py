"""Sealed files are only ever added. The rules:
- edits fail, except an append to DEVIATIONS.md and an upgraded .ots proof, which must still commit
  to the same digest;
- what git cannot show fails;
- an added file may not be importable;
- a push may not rewrite history."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.audit.sealed_add_only import OTS_MAGIC, edited, is_appended, ots_digest, violations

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


PROOF = OTS_MAGIC + b"\x01\x08" + bytes(range(32)) + b"pending attestations"


def test_a_proof_commits_to_a_digest() -> None:
    assert ots_digest(PROOF) == bytes(range(32)).hex()
    assert ots_digest(PROOF + b"a bitcoin attestation") == bytes(range(32)).hex()
    assert ots_digest(b"not a proof") is None


def test_an_allowed_edit_that_git_cannot_show_fails() -> None:
    """Second review of freeze C, N4: an empty answer from git used to read as an unchanged file."""
    diff = "M\tdocs/truth/sealed/DEVIATIONS.md\nM\tdocs/truth/sealed/SHA256SUMS.ots\n"
    assert len(edited(diff, None)) == 2


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    sealed = repo / "docs" / "truth" / "sealed"
    sealed.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@invalid")
    _git(repo, "config", "user.name", "test")
    (sealed / "DEVIATIONS.md").write_bytes(b"# Deviations\n\n- 1. the calibration\n")
    (sealed / "SHA256SUMS-C.ots").write_bytes(PROOF)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "sealed")
    return repo


def _gate(repo: Path, base: str) -> int:
    return subprocess.run(
        [sys.executable, "-m", "scripts.audit.sealed_add_only", base],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        check=False,
    ).returncode


@pytest.mark.parametrize(
    ("deviations", "proof", "passes"),
    [
        (b"# Deviations\n\n- 1. the calibration\n- 2. another\n", PROOF + b" bitcoin", True),
        (b"# Deviations\n\n- 1. rewritten\n", PROOF, False),
        (None, OTS_MAGIC + b"\x01\x08" + bytes(32) + b"pending", False),
    ],
    ids=["appended-and-upgraded", "deviations-rewritten", "proof-of-another-digest"],
)
def test_the_gate_reads_both_versions_of_an_allowed_edit(
    tmp_path: Path, deviations: bytes | None, proof: bytes, passes: bool
) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    sealed = repo / "docs" / "truth" / "sealed"
    if deviations is not None:
        (sealed / "DEVIATIONS.md").write_bytes(deviations)
    (sealed / "SHA256SUMS-C.ots").write_bytes(proof)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "an edit")
    assert (_gate(repo, base) == 0) is passes


def _gate_run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "scripts.audit.sealed_add_only", *args],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )


def _a_rewrite_on_a_branch(repo: Path) -> str:
    """A commit on branch ``pr`` that rewrites DEVIATIONS.md's earlier text; the checkout is left on
    ``main``, which that commit never touched."""
    _git(repo, "checkout", "-q", "-b", "pr")
    (repo / "docs" / "truth" / "sealed" / "DEVIATIONS.md").write_bytes(b"# Deviations\n\n- 1. x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a rewrite")
    rewrite = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "main")
    return rewrite


def test_the_gate_judges_the_commit_head_names_not_the_checkout(tmp_path: Path) -> None:
    """F-126: `seals.yml` runs on `pull_request`, so a pull request ran its own copy of this gate
    and could move what it guards. `seals-base.yml` runs main's copy, which must judge the pull
    request's commit as git objects, without checking it out: `--head` names that commit."""
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    rewrite = _a_rewrite_on_a_branch(repo)
    assert _gate_run(repo, base).returncode == 0, "the checkout itself changed nothing"
    judged = _gate_run(repo, base, "--head", rewrite)
    assert judged.returncode == 1, judged.stdout + judged.stderr
    assert "DEVIATIONS.md" in judged.stdout
    assert f"judged {rewrite}" in judged.stdout
    unchanged = _gate_run(repo, base, "--head", base)
    assert unchanged.returncode == 0, unchanged.stdout + unchanged.stderr
    assert f"judged {base}" in unchanged.stdout


def test_a_push_named_by_head_that_rewrites_history_fails(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    rewrite = _a_rewrite_on_a_branch(repo)
    assert _gate_run(repo, rewrite, "--push", "--head", base).returncode == 1


@pytest.mark.parametrize(
    "head",
    ["no-such-revision", "--output=elsewhere", "-h", "HEAD:docs", "HEAD^{tree}", ""],
    ids=["unknown", "option-shaped", "short-option", "a-tree-path", "a-tree", "empty"],
)
def test_a_head_that_is_not_a_commit_is_refused_by_name(tmp_path: Path, head: str) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    refused = _gate_run(repo, base, "--head", head)
    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert "is not a commit" in refused.stdout


def test_an_annotated_tag_is_refused_by_its_type(tmp_path: Path) -> None:
    """A name that peels to a commit is not one: the head must be a commit itself (F-125's
    lesson)."""
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "tag", "-a", "-m", "a tag", "v-tag", base)
    tag = _git(repo, "rev-parse", "v-tag")
    refused = _gate_run(repo, base, "--head", tag)
    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert "is not a commit" in refused.stdout


def test_head_needs_its_value(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    assert _gate_run(repo, base, "--head").returncode == 2
