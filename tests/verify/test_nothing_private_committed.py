"""No committed file holds a local home path, or the owner's account name outside the repository's
own address (truth session 8's close).

A home path names a person (``C:\\Users\\<name>\\...``), and the repository is public. Session 8's
record quoted two local paths and the push command's account name, and earlier documents held
more (measured 2026-12-21). Committed text says "the session's working files", "the operator's
home folder" or ``<owner>`` instead.

The owner's handle is not written here: it is read from the ``origin`` remote, so this test
publishes no name. It may appear only as the repository's address (``<owner>/<repository>``), and
in the confirmatory run's evidence, which is never changed. Every tracked text file is read; a
file holding a NUL byte is binary and skipped.

Limits: another account's name, and an e-mail address, cannot be listed here without publishing
them. CodeRabbit's pre-merge check "nothing private published" and the session rule to grep every
diff before pushing cover them.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import pytest

ROOT: Final[Path] = Path(__file__).resolve().parents[2]

#: A home folder with a real name in it. A placeholder (``<name>``) is not one.
HOME: Final[re.Pattern[str]] = re.compile(
    r"(?<![A-Za-z])[A-Za-z]:[\\/]+Users[\\/]+(?![<%$])[^\\/\s'\"`<>|:*?]+"
    r"|(?<![\w.~-])/Users/(?![<%$])[^/\s'\"`<>]+/"
    r"|(?<![\w.~-])/home/(?![<%$])([^/\s'\"`<>]+)/",
    re.IGNORECASE,
)

#: Machine accounts, not people: the home folders the deploy and CI files name.
MACHINES: Final[dict[str, str]] = {
    "runner": "GitHub's hosted runner",
    "ubuntu": "the Oracle VM's default user",
    "synapse": "the GCP VM's service user",
}

#: The confirmatory run's evidence: signed attestations that name the repository's owner. Never
#: changed (the session rules), so never rewritten to satisfy this test.
EVIDENCE: Final[str] = "docs/truth/confirm/"

#: Files that held home paths when this guard was written, with how many (measured 2026-12-21),
#: until the operator decides whether their words are replaced as session 5's and 8's were. Each
#: count must hold exactly, so a new match fails, and so does a removed one until it is struck
#: from this list. Any other file with a home path fails.
KNOWN: Final[dict[str, int]] = {
    ".kiro/specs/decision-quality-proof/SESSION_PROTOCOL.md": 1,
    ".kiro/specs/decision-quality-proof/tasks.md": 1,
    "docs/decision-quality-proof-blueprint.md": 48,
}


def tracked_text() -> dict[str, str]:
    """Every tracked file that is text, by its path, as the working tree holds it."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.split(b"\0")
    texts: dict[str, str] = {}
    for raw in listed:
        if not raw:
            continue
        path = raw.decode("utf-8")
        target = ROOT / path
        if not target.is_file():
            continue
        data = target.read_bytes()
        if b"\0" not in data[:8192]:
            texts[path] = data.decode("utf-8", errors="replace")
    return texts


def owner_and_repository() -> tuple[str, str]:
    """The owner's handle and the repository's name, from the ``origin`` remote's URL."""
    url = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    path = urlsplit(url).path if "://" in url else url.partition(":")[2]
    parts = [part for part in path.strip("/").removesuffix(".git").split("/") if part]
    if len(parts) < 2:
        raise AssertionError(f"origin's URL names no owner and repository: {url!r}")
    return parts[-2], parts[-1]


def home_paths(texts: dict[str, str]) -> list[str]:
    """Every home path with a person's name in it, as ``path:line``. The match itself is never
    printed: a CI log is public, so a red run would publish the name it refuses. A match cannot
    span lines (the pattern excludes whitespace), so each file is searched whole."""
    found: list[str] = []
    for path, text in sorted(texts.items()):
        lowered = text.lower()
        if "users" not in lowered and "/home/" not in lowered:
            continue
        for match in HOME.finditer(text):
            if match.group(1) is not None and match.group(1).lower() in MACHINES:
                continue
            line = text.count("\n", 0, match.start()) + 1
            found.append(f"{path}:{line}: a home path with a person's name in it")
    return found


def unknown(found: list[str], known: dict[str, int]) -> list[str]:
    """The home paths ``known`` does not account for, and each count in it that no longer holds."""
    counts: dict[str, int] = {}
    for entry in found:
        path = entry.split(":", 1)[0]
        counts[path] = counts.get(path, 0) + 1
    problems = [entry for entry in found if entry.split(":", 1)[0] not in known]
    for path, expected in sorted(known.items()):
        if counts.get(path, 0) != expected:
            problems.append(f"{path} holds {counts.get(path, 0)} home paths, listed as {expected}")
    return problems


def handles(texts: dict[str, str], owner: str, repository: str) -> list[str]:
    """Every use of the owner's handle that is not the repository's address."""
    use = re.compile(rf"(?<![\w-]){re.escape(owner)}(?![\w-])", re.IGNORECASE)
    address = re.compile(rf"{re.escape(owner)}/{re.escape(repository)}(?![\w-])", re.IGNORECASE)
    found: list[str] = []
    for path, text in sorted(texts.items()):
        if path.startswith(EVIDENCE) or owner.lower() not in text.lower():
            continue
        addresses = {match.start() for match in address.finditer(text)}
        for match in use.finditer(text):
            if match.start() not in addresses:
                line = text.count("\n", 0, match.start()) + 1
                found.append(f"{path}:{line}: the owner's handle, outside the address")
    return found


def test_no_committed_file_holds_a_home_path() -> None:
    texts = tracked_text()
    assert len(texts) > 1000, f"only {len(texts)} text files read: the reader reads nothing"
    problems = unknown(home_paths(texts), KNOWN)
    assert not problems, "\n".join(problems)


def test_a_listed_file_is_held_to_its_count() -> None:
    """A listed file's count holds exactly: one more fails, and so does one fewer."""
    found = [f"a.md:{line}: a home path with a person's name in it" for line in (1, 2)]
    assert unknown(found, {"a.md": 2}) == []
    assert unknown(found, {"a.md": 1}) == ["a.md holds 2 home paths, listed as 1"]
    assert unknown(found[:1], {"a.md": 2}) == ["a.md holds 1 home paths, listed as 2"]
    assert unknown(found, {}) == found


def test_the_owner_s_handle_appears_only_as_the_repository_s_address() -> None:
    owner, repository = owner_and_repository()
    texts = tracked_text()
    addressed = sum(
        len(re.findall(rf"{re.escape(owner)}/{re.escape(repository)}", text, re.IGNORECASE))
        for text in texts.values()
    )
    assert addressed > 10, f"the repository's address appears {addressed} times: wrong owner?"
    found = handles(texts, owner, repository)
    assert not found, "\n".join(found)


@pytest.mark.parametrize(
    "line",
    [
        "into `C:\\Users\\alice\\Projects\\data\\`",
        "names `C:/Users/alice/.gitconfig` (global)",
        '{"path": "C:\\\\Users\\\\alice\\\\x.json"}',
        "c:\\users\\alice\\Projects\\synapse",
        "(C:\\Users\\Ali...fbuild\\pro",
        "open /Users/alice/Library/x",
        "cd /home/alice/synapse",
    ],
)
def test_a_planted_home_path_is_refused(line: str) -> None:
    assert len(home_paths({"planted.md": line})) == 1


@pytest.mark.parametrize(
    "line",
    [
        "such as `C:\\Users\\<name>\\` or",
        "%USERPROFILE% is C:\\Users\\%USERNAME%",
        "/home/runner/work/_temp/parts",
        "sudo -u ubuntu git clone x /home/ubuntu/synapse",
        'SYNAPSE_HOME="${SYNAPSE_HOME:-/home/synapse/synapse}"',
        "https://example.com/Users/list",
    ],
)
def test_a_placeholder_or_a_machine_account_passes(line: str) -> None:
    assert home_paths({"planted.md": line}) == []


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ('GH_TOKEN="$(gh auth token --user someone)"', 1),
        ("pushes need the owner Someone", 1),
        ("https://github.com/someone", 1),
        ("https://github.com/someone/synapse/blob/main/x.md", 0),
        ("git clone https://github.com/Someone/Synapse.git", 0),
        ("someone-else and notsomeone are other words", 0),
    ],
)
def test_a_planted_handle_outside_the_address_is_refused(line: str, found: int) -> None:
    assert len(handles({"planted.md": line}, "someone", "synapse")) == found


def test_the_run_evidence_is_not_rewritten() -> None:
    planted = {f"{EVIDENCE}archive/1/attestations.json": "https://github.com/someone"}
    assert handles(planted, "someone", "synapse") == []
