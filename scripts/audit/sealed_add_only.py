"""Sealed files are only ever added.

    python -m scripts.audit.sealed_add_only <base ref> [--push]

``check_prereg.py``, ``check_freeze_w.py``, ``check_deviation_1.py`` and ``check_freeze_c.py``
recompute every digest against their sums files. So they catch an edit to a frozen file, but not an
edit made together with its line in the sums file. This gate closes that: between ``<base ref>``
and ``HEAD``, a file under ``docs/truth/sealed/`` may be added, never modified, renamed or
deleted. There are two exceptions, files the seals expect to change:
- ``DEVIATIONS.md``: PREREG-1 section 11 appends deviations to it, so it may only be appended to;
  its earlier text stays as it was;
- the OpenTimestamps proofs (``*.ots``), upgraded once their Bitcoin attestation exists. An upgrade
  adds attestations; it never changes the file digest the proof commits to, so a changed proof
  must still commit to the same digest.

Where git cannot show what either rule compares (no merge base, a missing blob), the gate fails:
an empty answer is never read as an unchanged file.

A deviation never edits a sealed or frozen file. It adds files beside them (PREREG-1 section 5:
"reported on both worlds").

An added file must not be importable: no ``.py`` other than a ``check_*.py`` checker, no ``.pth``,
bytecode or extension module, and no folder. The checkers are run beside these files. Run isolated
(``-I``), they import nothing from here; this rule stops a file that could stand in for a module
one of them imports when it is run without ``-I`` (attack on freeze C, finding B1).

With ``--push`` (a push to ``main``), ``<base ref>`` must be an ancestor of ``HEAD``. A push that
rewrites history could otherwise re-add a different sealed file and pass as an addition.

Standard library and git only. Exit 0 when the rule holds, 1 when it does not, 2 on a usage error.
"""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Final

SEALED: Final[str] = "docs/truth/sealed/"
EDITABLE: Final[re.Pattern[str]] = re.compile(r"^docs/truth/sealed/(DEVIATIONS\.md|[^/]+\.ots)$")
APPEND_ONLY: Final[str] = "docs/truth/sealed/DEVIATIONS.md"
IMPORTABLE: Final[re.Pattern[str]] = re.compile(r"\.(py|pyw|pyc|pyo|pyd|so|pth)$")
CHECKER: Final[re.Pattern[str]] = re.compile(r"check_[a-z0-9_]+\.py")
OTS_MAGIC: Final[bytes] = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"


def ots_digest(data: bytes) -> str | None:
    """The file digest an OpenTimestamps detached proof commits to (version 1, sha256), or None if
    ``data`` is not such a proof. The seal checkers read it the same way."""
    if not data.startswith(OTS_MAGIC) or len(data) < len(OTS_MAGIC) + 34:
        return None
    if data[len(OTS_MAGIC)] != 1 or data[len(OTS_MAGIC) + 1] != 0x08:
        return None
    return data[len(OTS_MAGIC) + 2 : len(OTS_MAGIC) + 34].hex()


def violations(name_status: str) -> list[str]:
    """The lines of ``git diff --name-status --no-renames`` output that break the rule."""
    out: list[str] = []
    for line in name_status.splitlines():
        if not line.strip():
            continue
        status, path = line.split("\t", 1)
        if status == "A":
            name = path.removeprefix(SEALED)
            if "/" in name:
                out.append(f"{line}  (a folder under {SEALED})")
            elif IMPORTABLE.search(name) and not CHECKER.fullmatch(name):
                out.append(f"{line}  (an importable file beside the checkers)")
            continue
        if status == "M" and EDITABLE.match(path):
            continue
        out.append(line)
    return out


def is_appended(before: bytes, after: bytes) -> bool:
    """Whether ``after`` is ``before`` with text added at its end (line endings read as LF)."""
    return after.replace(b"\r\n", b"\n").startswith(before.replace(b"\r\n", b"\n"))


def _git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], capture_output=True, check=False)


def _blob(ref: str, path: str) -> bytes | None:
    """``path`` at ``ref``, or None if git cannot show it."""
    done = _git("show", f"{ref}:{path}")
    return done.stdout if done.returncode == 0 else None


def edited(diff: str, start: str | None) -> list[str]:
    """The modified files the rules allow, checked against ``start`` (the merge base): an append to
    ``DEVIATIONS.md``; a proof that still commits to the same digest. Anything git cannot show
    fails."""
    out: list[str] = []
    for line in diff.splitlines():
        status, _, path = line.partition("\t")
        if status != "M" or not EDITABLE.match(path):
            continue
        before = _blob(start, path) if start else None
        after = _blob("HEAD", path)
        if before is None or after is None:
            out.append(f"{line}  (git cannot show both versions, so the rule cannot be checked)")
        elif path == APPEND_ONLY:
            if not is_appended(before, after):
                out.append(f"{line}  (edited, not appended to)")
        elif ots_digest(before) is None or ots_digest(before) != ots_digest(after):
            out.append(f"{line}  (a proof's upgrade must commit to the same digest)")
    return out


def main(argv: list[str]) -> int:
    push = "--push" in argv
    rest = [arg for arg in argv if arg != "--push"]
    if len(rest) != 1:
        print(__doc__)
        return 2
    base = rest[0]
    if push and _git("merge-base", "--is-ancestor", base, "HEAD").returncode != 0:
        print(f"FAIL the push rewrote history: {base} is not an ancestor of HEAD")
        return 1
    diff = subprocess.run(
        ["git", "diff", "--name-status", "--no-renames", f"{base}...HEAD", "--", SEALED],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    found = violations(diff)
    merge_base = _git("merge-base", base, "HEAD")
    start = merge_base.stdout.decode().strip() if merge_base.returncode == 0 else None
    found += edited(diff, start or None)
    for line in found:
        print(f"FAIL a sealed file was changed or removed, or an added one is not allowed: {line}")
    if found:
        print(
            "A deviation adds files beside the sealed ones; it never edits them (PREREG-1 s.5, 11)."
        )
        return 1
    print(f"OK files under {SEALED} were only added (or an allowed file was appended to)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
