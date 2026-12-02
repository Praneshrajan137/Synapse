"""The confirmatory workflow's plan job: what this run may do, decided before any runner step.

Run as ``python -I .github/confirm/plan.py`` in the plan job of ``.github/workflows/confirm.yml``.
Standard library only. It prints ``key=value`` lines for ``$GITHUB_OUTPUT`` and exits non-zero,
before any part starts, when the run may not proceed. Its rules (truth session 7, gate A2):

- the run is on ``refs/heads/main``, in every mode;
- ``rehearse`` and ``dry-run`` take no nonce; ``attempt`` takes the 32 lowercase hex characters
  ``scripts/confirm/attempt.py`` writes;
- an attempt's record ``docs/truth/confirm/attempts/<nonce>.json`` exists here and names R_C (the
  runner checks it byte for byte against ``origin/main``);
- an attempt starts only once the clock is past R_C's emission plus five minutes, known from the
  clock alone, never by asking a relay (PREREG-1 section 5; the round is not read here);
- no run of this workflow carrying the nonce started a part, this run included. The frozen runner
  refuses a nonce only once its results exist, so before the results reach ``main`` a second
  dispatch would read the round again; this rule closes that. A part needs this job, so at plan time
  a started part of this run is an earlier attempt's: re-running the whole run would read the round
  again, and is refused. A run refused here before the round started no part and blocks nothing;
- a nonce holds no whitespace, so the run's title names it exactly as the record does.

``python -I .github/confirm/plan.py unuploaded <artifact>`` runs in every part and the merge before
the launcher. It refuses when this run already holds the job's artifact. Freeze C lets a part be
re-run only if it failed before its upload, so re-running a job that had uploaded is refused before
it can read the round a second time.

The run's own mode arguments, results paths and artifact names come from here, so every part and the
merge run the same steps in every mode, with only these values differing.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

MODES = ("rehearse", "dry-run", "attempt")
MAIN = "refs/heads/main"
NONCE = re.compile(r"[0-9a-f]{32}")
#: drand quicknet (PREREG-1 section 5): R_C is emitted at genesis + (R_C - 1) * period.
ROUND = 34714612
GENESIS = 1692803367
PERIOD = 3
EMITTED = GENESIS + (ROUND - 1) * PERIOD  # 1796947200 = 2026-12-11T00:00:00Z
MARGIN = 300
EARLIEST = EMITTED + MARGIN  # 2026-12-11T00:05:00Z
WORKFLOW = "confirm.yml"
#: A part job's name once its matrix is expanded; GitHub lists a matrix whose jobs never started
#: under its unexpanded name, which this does not match.
PART_JOB = re.compile(r"part (W|W-d1) (N|L|S1|S2|S3) \d/10")
ARTIFACT = re.compile(r"part-(W|W-d1)-(N|L|S1|S2|S3)-\d|results")
ATTEMPTS = Path("docs/truth/confirm/attempts")


class RefusedError(Exception):
    """The run may not proceed; the message says why."""


#: Where the frozen runner writes each mode's results (scripts/confirm/run.py and outputs.py).
RESULTS_DIR = {"attempt": "docs/truth/confirm/results", "dry-run": "docs/truth/confirm/rehearsals"}
WORLDS = ("W", "W-d1")
#: The delimiter of $GITHUB_OUTPUT's multi-line form; no path contains it.
DELIMITER = "EOF_CONFIRM_RESULTS"


@dataclass(frozen=True)
class Plan:
    mode_args: str
    results: tuple[str, ...]

    def lines(self) -> list[str]:
        """``$GITHUB_OUTPUT`` lines: the mode's arguments, and the results paths one per line."""
        return [f"mode-args={self.mode_args}", f"results<<{DELIMITER}", *self.results, DELIMITER]


def plan_for(mode: str, nonce: str, ref: str) -> Plan:
    """The run's mode arguments and results paths, or :class:`RefusedError`. Reads nothing but its
    arguments."""
    if mode not in MODES:
        raise RefusedError(f"mode {mode!r}: expected one of {', '.join(MODES)}")
    if ref != MAIN:
        raise RefusedError(f"ref {ref!r}: the confirmatory workflow runs on {MAIN} only")
    if mode == "attempt":
        if NONCE.fullmatch(nonce) is None:
            raise RefusedError("an attempt's nonce is 32 lowercase hex characters")
        label = nonce
    elif nonce:
        raise RefusedError(f"mode {mode} takes no nonce")
    else:
        label = "dry-run"
    if mode == "rehearse":
        return Plan("--rehearse", ())
    results = tuple(f"{RESULTS_DIR[mode]}/{label}-{world}.json" for world in WORLDS)
    return Plan("--attempt " + nonce if mode == "attempt" else "--dry-run", results)


def check_clock(now: float) -> None:
    """Refuse an attempt before R_C's emission plus the margin, from the clock alone."""
    if now < EARLIEST:
        raise RefusedError(
            f"the clock reads {int(now)}: an attempt starts at {EARLIEST} "
            "(2026-12-11T00:05:00Z) or later"
        )


def check_record(nonce: str, root: Path) -> None:
    """Refuse an attempt whose record is missing here or names another round."""
    path = root / ATTEMPTS / f"{nonce}.json"
    if not path.is_file():
        raise RefusedError(f"no attempt record {path.as_posix()} at this commit")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RefusedError(f"the attempt record does not parse: {error}") from None
    if record.get("nonce") != nonce or record.get("round") != ROUND:
        raise RefusedError("the attempt record names another nonce or another round than R_C")


@dataclass(frozen=True)
class Job:
    name: str
    status: str
    conclusion: str | None


def part_started(jobs: list[Job]) -> bool:
    """Whether any part job of a run ran: in progress, or completed and not skipped."""
    for job in jobs:
        if PART_JOB.fullmatch(job.name) is None:
            continue
        if job.status == "in_progress":
            return True
        if job.status == "completed" and job.conclusion not in (None, "skipped"):
            return True
    return False


def check_unique(nonce: str, this_run: int, runs: dict[int, list[Job]]) -> None:
    """Refuse if any run carrying this nonce started a part, this one included. ``runs`` maps each
    run of the workflow whose title names the nonce to its jobs, every attempt. A part needs the
    plan job, so a started part of ``this_run`` is an earlier attempt's: the whole run is being
    re-run, which would read the round again."""
    started = sorted(run for run, jobs in runs.items() if part_started(jobs))
    if this_run in started:
        raise RefusedError(
            f"run {this_run} already started parts of attempt {nonce} in an earlier attempt: "
            "re-run only its failed jobs (gh run rerun <id> --failed), never the whole run"
        )
    if started:
        raise RefusedError(
            f"attempt {nonce} started parts in run(s) {started}: it needs a new record"
        )


def _gh(*args: str) -> str:
    done = subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True)
    return done.stdout


def runs_with_nonce(repo: str, nonce: str) -> dict[int, list[Job]]:
    """Every run of this workflow whose title names the nonce, with its jobs (every attempt)."""
    title = f"confirm attempt {nonce}"
    listed = _gh(
        "--paginate",
        f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=100",
        "--jq",
        ".workflow_runs[] | [.id, .display_title] | @tsv",
    )
    out: dict[int, list[Job]] = {}
    for line in listed.splitlines():
        run_id, _, shown = line.partition("\t")
        if " ".join(shown.split()) != title:
            continue
        jobs_text = _gh(
            "--paginate",
            f"repos/{repo}/actions/runs/{run_id}/jobs?filter=all&per_page=100",
            "--jq",
            '.jobs[] | [.name, .status, (.conclusion // "")] | @tsv',
        )
        jobs = []
        for row in jobs_text.splitlines():
            name, status, conclusion = (row.split("\t") + ["", "", ""])[:3]
            jobs.append(Job(name, status, conclusion or None))
        out[int(run_id)] = jobs
    return out


def check_unuploaded(name: str, held: int) -> None:
    """Refuse when this run already holds ``held`` artifacts named ``name``."""
    if ARTIFACT.fullmatch(name) is None:
        raise RefusedError(f"{name!r} is not a part's or the results' artifact")
    if held:
        raise RefusedError(
            f"this run already holds the artifact {name}: the job uploaded before, so a re-run "
            "would read the round a second time"
        )


def artifacts_named(repo: str, run_id: str, name: str) -> int:
    """How many artifacts of this run carry ``name``, every attempt's."""
    path = f"repos/{repo}/actions/runs/{run_id}/artifacts?name={name}"
    return int(_gh(path, "--jq", ".total_count").strip())


def unuploaded(name: str) -> int:
    """The guard before the launcher in a part and the merge; 0 when not yet held."""
    try:
        repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
        check_unuploaded(name, artifacts_named(repo, run_id, name))
    except RefusedError as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 1
    except (subprocess.CalledProcessError, KeyError, ValueError) as error:
        print(f"refused: this run's artifacts could not be read ({error!r})", file=sys.stderr)
        return 1
    print(f"{name}: not yet uploaded in this run", file=sys.stderr)
    return 0


def main() -> int:
    if sys.argv[1:2] == ["unuploaded"]:
        if len(sys.argv) != 3:
            print("usage: plan.py unuploaded <artifact>", file=sys.stderr)
            return 2
        return unuploaded(sys.argv[2])
    mode = os.environ.get("MODE", "")
    # Not stripped: whitespace in a nonce is refused, so the run's title names it exactly.
    nonce = os.environ.get("NONCE", "")
    try:
        plan = plan_for(mode, nonce, os.environ.get("GITHUB_REF", ""))
        if mode == "attempt":
            check_clock(time.time())
            check_record(nonce, Path.cwd())
            repo = os.environ["GITHUB_REPOSITORY"]
            check_unique(nonce, int(os.environ["GITHUB_RUN_ID"]), runs_with_nonce(repo, nonce))
    except RefusedError as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 1
    for line in plan.lines():
        print(line)
    print(f"plan: {mode} on {MAIN}, {plan.mode_args}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
