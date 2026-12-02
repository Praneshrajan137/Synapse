"""Read a GitHub Actions job log: the scripts its steps ran, and the runner image it ran on.

A job log (``GET /repos/{owner}/{repo}/actions/jobs/{id}/logs``) is plain text. It starts with a
byte-order mark, and every line starts with an ISO timestamp and a space. A ``run:`` step opens a
group, ``##[group]Run <first line>``, then echoes each line of its script after ``${{ }}``
substitution, wrapped in the colour codes ``ESC[36;1m`` and ``ESC[0m``, then ``shell: ...``, its
environment, and ``##[endgroup]``. A ``uses:`` step's group shows the action and its inputs instead.
The header shows the runner image's name and version. Standard library only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ")
ECHO = re.compile(r"^\x1b\[36;1m(.*)\x1b\[0m$")
GROUP = "##[group]"
END = "##[endgroup]"


@dataclass(frozen=True)
class Step:
    """One step's group: its header, and for a ``run:`` step the script it ran, line by line."""

    header: str
    script: tuple[str, ...]

    @property
    def is_run(self) -> bool:
        return self.header.startswith("Run ") and bool(self.script)


@dataclass(frozen=True)
class Log:
    steps: tuple[Step, ...]
    image: str | None
    image_version: str | None


def lines(text: str) -> list[str]:
    """The log's lines without the byte-order mark and the timestamps."""
    out = []
    for raw in text.lstrip("\ufeff").splitlines():
        out.append(TIMESTAMP.sub("", raw, count=1))
    return out


def parse(text: str) -> Log:
    """The steps a job log shows, and its runner image."""
    steps: list[Step] = []
    image = version = None
    header: str | None = None
    script: list[str] = []
    in_image = False
    for line in lines(text):
        if line.startswith(GROUP):
            header, script = line[len(GROUP) :], []
            in_image = header == "Runner Image"
            continue
        if line.startswith(END):
            if header is not None:
                steps.append(Step(header, tuple(script)))
            header, script, in_image = None, [], False
            continue
        if in_image:
            if line.startswith("Image: "):
                image = line[len("Image: ") :].strip()
            elif line.startswith("Version: "):
                version = line[len("Version: ") :].strip()
            continue
        if header is not None:
            echoed = ECHO.match(line)
            if echoed:
                script.append(echoed.group(1))
    return Log(tuple(steps), image, version)
