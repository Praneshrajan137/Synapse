"""Judge the runner's rehearsal report: the relays and git reads the confirmatory workflow needs.

``python -I .github/confirm/relays.py REPORT MODE``, after
``python -I -u scripts/confirm/launch.py --rehearse`` wrote REPORT (the frozen runner's report on a
known past round; it never reads R_C). Standard library only. The rules (truth session 7, gate A2):

- in ``rehearse`` mode every relay the runner uses must verify the known round (A4's acceptance);
- as the preflight of a ``dry-run`` or an ``attempt``, two of the three must, so one relay's outage
  delays nothing while redundancy is still shown (the runner itself needs one);
- the git reads pass: the fetch worked, ``origin/main`` holds freeze C's sums with the digest
  anchored in Bitcoin (blocks 978278 to 978307), and this commit is on ``origin/main``;
- the report came from a process importing as the frozen launcher arranges, on the frozen numpy.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

#: The sha256 of SHA256SUMS-C as git stores it, anchored in Bitcoin (truth session 7, A1).
FREEZE_C_SUMS = "9a56c70c3f739cab6d8465fe8cb233481e64026a11f7f2f9c2a3b286f88ac6d6"
RELAYS = ("https://api.drand.sh", "https://api2.drand.sh", "https://drand.cloudflare.com")
KNOWN_ROUND = 34052212
NUMPY = "2.4.4"


def judge(report: dict[str, Any], mode: str) -> list[str]:
    """Every rule the report breaks, empty when it passes."""
    problems: list[str] = []
    if report.get("round") != KNOWN_ROUND:
        problems.append(f"the rehearsal used round {report.get('round')}, not {KNOWN_ROUND}")
    relays = report.get("relays") or {}
    verified = [relay for relay in RELAYS if relays.get(relay) == "verified"]
    need = len(RELAYS) if mode == "rehearse" else 2
    if len(verified) < need:
        problems.append(
            f"{len(verified)} of {len(RELAYS)} relays verified, {need} needed: {relays}"
        )
    git = report.get("git") or {}
    if git.get("fetch") != "ok":
        problems.append(f"git fetch: {git.get('fetch')}")
    if git.get("freeze_c_on_main") != FREEZE_C_SUMS:
        problems.append(
            f"origin/main's freeze C sums are {git.get('freeze_c_on_main')}, not the anchored ones"
        )
    if git.get("head_on_main") is not True:
        problems.append("this commit is not on origin/main")
    environment = report.get("environment") or {}
    if environment.get("launched_frozen") is not True:
        problems.append("the rehearsal did not import as the frozen launcher arranges")
    if environment.get("numpy") != NUMPY:
        problems.append(f"numpy {environment.get('numpy')}, not {NUMPY}")
    return problems


def main(path: str, mode: str) -> int:
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = judge(report, mode)
    for problem in problems:
        print("refused:", problem, file=sys.stderr)
    if not problems:
        relays = report["relays"]
        print(
            f"rehearsal holds for {mode}: "
            + ", ".join(f"{k} {v}" for k, v in sorted(relays.items()))
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
