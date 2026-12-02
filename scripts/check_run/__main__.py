"""``python -m scripts.check_run``: check a finished confirmatory run, and archive it."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.check_run import archive
from scripts.check_run.checks import ROOT, Expect, check_run, gather_only
from scripts.check_run.source import GhSource

MODES = ("rehearse", "dry-run", "attempt")


def origin_repo() -> str:
    url = subprocess.run(
        ["git", "remote", "get-url", "origin"], capture_output=True, text=True, check=True, cwd=ROOT
    ).stdout.strip()
    found = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if found is None:
        raise SystemExit(f"origin is not a GitHub repository: {url}")
    return found.group(1)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--run", type=int, required=True, help="the workflow run's id")
    parser.add_argument("--mode", choices=MODES, help="the mode it was dispatched in")
    parser.add_argument("--nonce", default="", help="the attempt record's nonce (attempt mode)")
    parser.add_argument("--workflow-sha256", help="the rehearsed workflow's sha256, to require")
    parser.add_argument("--results", type=Path, help="the committed results, to compare")
    parser.add_argument("--archive", type=Path, help="write the run's archive here")
    parser.add_argument("--archive-only", action="store_true", help="another workflow's run")
    parser.add_argument("--repo", help="owner/name; default: origin's")
    args = parser.parse_args()
    if args.archive_only == (args.mode is not None):
        raise SystemExit("give --mode, or --archive-only")
    if (args.mode == "attempt") != bool(args.nonce):
        raise SystemExit("an attempt needs --nonce, and only an attempt takes one")
    if args.mode == "attempt" and (not args.workflow_sha256 or args.archive is None):
        raise SystemExit(
            "an attempt is checked against the rehearsed workflow (--workflow-sha256) and "
            "archived (--archive)"
        )
    source = GhSource(args.repo or origin_repo())
    with tempfile.TemporaryDirectory(prefix="check-run-") as scratch_name:
        scratch = Path(scratch_name)
        if args.archive_only:
            report = gather_only(source, args.run)
        else:
            expect = Expect(args.mode, args.nonce, args.workflow_sha256, args.results)
            report = check_run(source, args.run, expect, scratch)
        print(json.dumps(report.summary(), indent=1, sort_keys=True))
        if args.archive is not None:
            written = archive.write(report, args.archive)
            print(f"archived {len(written)} files under {args.archive.as_posix()}", file=sys.stderr)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
