"""Sealed files are only ever added.

    python -m scripts.audit.sealed_add_only <base ref> [--push]

``check_prereg.py``, ``check_freeze_w.py``, ``check_deviation_1.py`` and ``check_freeze_c.py``
recompute every digest against their sums files. So they catch an edit to a frozen file, but not an
edit made together with its line in the sums file. This gate closes that: between ``<base ref>``
and ``HEAD``, a file under ``docs/truth/sealed/`` may be added, never modified, renamed or
deleted. There are two exceptions, files the seals expect to change:
- ``DEVIATIONS.md``: PREREG-1 section 11 appends deviations to it, so it may only be appended to;
  its earlier text stays as it was;
- the OpenTimestamps proofs (``*.ots``), upgraded once their Bitcoin attestation exists.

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
    if f"M\t{APPEND_ONLY}" in diff.splitlines():
        start = _git("merge-base", base, "HEAD").stdout.decode().strip()
        before = _git("show", f"{start}:{APPEND_ONLY}").stdout
        after = _git("show", f"HEAD:{APPEND_ONLY}").stdout
        if not is_appended(before, after):
            found.append(f"M\t{APPEND_ONLY}  (edited, not appended to)")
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
