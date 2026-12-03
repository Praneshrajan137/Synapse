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
- no other run of this workflow carrying the nonce started a part. The frozen runner refuses a nonce
  only once its results exist, so before the results reach ``main`` a second dispatch would read the
  round again; this rule closes that. A run refused here before the round started no part and blocks
  nothing. This run's own parts do not count: a re-run of this run reads the round again only in a
  job that never uploaded, as the next rule makes sure;
- a nonce holds no whitespace, so the run's title names it exactly as the record does.

``python -I .github/confirm/plan.py held <artifact> >> "$GITHUB_OUTPUT"`` runs in every part and the
merge before the launcher, and in this job before its upload. It writes ``uploaded=true`` when this
run already holds the job's artifact, and every later step of the job then does nothing: the job
launches nothing, uploads nothing, and succeeds. Freeze C lets a part be re-run only if it failed
before its upload, so no re-run reads the round a second time in a job that had uploaded. And no
re-run can leave the run unable to finish: a job that failed after its upload, or one re-run by
mistake after it succeeded, succeeds on its next run without launching.

The guard asks two of GitHub's records, and the job launches only if both say the artifact was
never uploaded: the run's artifacts, and, in a re-run where that list does not name the artifact,
the run's earlier executions of this job, whose upload step's conclusion says whether it uploaded.
The artifact list alone is not enough. While a whole re-run is in progress, GitHub hides a large
share of the run's earlier uploads from it, and ``upload-artifact`` then replaces a hidden one
without a conflict: measured on 2026-12-03, run 47102719313, 45 and then 40 of 100 parts launched
again in two whole re-runs, while the job records named every earlier upload (truth session 7, C1).
The guard exits non-zero, before anything is launched, when either record cannot be read, or when
an earlier execution of the job that succeeded has no upload step it recognises
(:data:`UPLOAD_STEP`), so a renamed step cannot silently empty the job records. Both are read in
small pages, each tried again after a transient failure (:func:`_listing`).

The run's own mode arguments, results paths and artifact names come from here, so every part and the
merge run the same steps in every mode, with only these values differing.
"""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
ARTIFACT = re.compile(r"part-(W|W-d1)-(N|L|S1|S2|S3)-\d|results|rehearsal")
PART_ARTIFACT = re.compile(r"part-(W|W-d1)-(N|L|S1|S2|S3)-(\d)")
ATTEMPTS = Path("docs/truth/confirm/attempts")
#: The jobs that upload the preflight's report and the results, as confirm.yml names them; a part's
#: job is named from its artifact (:func:`job_for`). tests/confirm_workflow pins both to the
#: workflow.
PLAN_JOB = "plan - the inputs, the clock, freeze C and the outside steps"
MERGE_JOB = "merge - both worlds, through the launcher"
#: The step whose success means a job uploaded its artifact. The workflow pins upload-artifact by
#: commit in an unnamed step, and GitHub names an unnamed ``uses:`` step "Run <action>".
UPLOAD_STEP = re.compile(r"Run actions/upload-artifact@[0-9a-f]{40}")
#: Reads of GitHub, as the run checker makes them (scripts/check_run/source.py): a failure that says
#: nothing about the run is tried again, up to TRIES times, with Full Jitter (ADR-016); a listing is
#: read in pages of FIRST_PAGE, each asked for again at half its size after such a failure. GitHub's
#: gateway ends a request that runs past about 11 s, and a page of a run's jobs can take that long
#: (measured 2026-12-03: 3 of 6 pages of 100 failed so; truth session 7, C2).
TRIES = 6
FIRST_PAGE = 32
TRANSIENT = re.compile(
    r"HTTP (?:5\d\d|429)\b|timeout|timed out|deadline exceeded|connection (?:reset|refused)"
    r"|forcibly closed|unexpected EOF|no such host",
    re.IGNORECASE,
)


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
    """Refuse if another run carrying this nonce started a part. ``runs`` maps each run of the
    workflow whose title names the nonce to its jobs, every attempt. Parts of ``this_run`` started
    in an earlier attempt of it are not counted: each part and the merge launch nothing when this
    run already holds their artifact (:func:`held`), so re-running this run, whichever of its jobs,
    reads the round again only in a job that never uploaded."""
    started = sorted(run for run, jobs in runs.items() if run != this_run and part_started(jobs))
    if started:
        raise RefusedError(
            f"attempt {nonce} started parts in run(s) {started}: it needs a new record"
        )


def _call(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=False)


def _full_jitter_delay(attempt: int, base: float = 2.0, cap: float = 60.0) -> float:
    """ADR-016's Full Jitter, ``random(0, min(cap, base * 2**attempt))``, the formula of
    ``synapse_common.retry.full_jitter_delay``, written out: this file runs with the standard
    library only."""
    return random.uniform(0, min(cap, base * 2**attempt))  # noqa: S311


def _gh(*args: str) -> str:
    """One read of GitHub's API, tried again after a transient failure (:data:`TRANSIENT`), up to
    :data:`TRIES` times; any other failure, or the last, raises ``CalledProcessError``."""
    for attempt in range(TRIES):
        done = _call(*args)
        if done.returncode == 0:
            return done.stdout
        if attempt == TRIES - 1 or not TRANSIENT.search(done.stderr):
            raise subprocess.CalledProcessError(
                done.returncode, ["gh", "api", *args], "", done.stderr
            )
        print(
            f"gh api {args[0]}: {done.stderr.strip()}; try {attempt + 2} of {TRIES}",
            file=sys.stderr,
        )
        time.sleep(_full_jitter_delay(attempt))
    raise AssertionError("unreachable")


def _listing(path: str, key: str) -> list[dict[str, Any]]:
    """Every item of the paged listing at ``path`` (its items under ``key``), page by page: pages of
    :data:`FIRST_PAGE`, a page asked for again at half its size after a transient failure (down to
    one item), up to :data:`TRIES` tries a page, with Full Jitter; any other failure, or the last,
    raises ``CalledProcessError``. Items are kept in order, each once, by ``id``."""
    items: list[dict[str, Any]] = []
    seen: set[Any] = set()
    size, offset, failures = FIRST_PAGE, 0, 0
    joiner = "&" if "?" in path else "?"
    while True:
        url = f"{path}{joiner}per_page={size}&page={offset // size + 1}"
        done = _call(url)
        if done.returncode != 0:
            failures += 1
            if failures >= TRIES or not TRANSIENT.search(done.stderr):
                raise subprocess.CalledProcessError(
                    done.returncode, ["gh", "api", url], "", done.stderr
                )
            smaller = max(size // 2, 1)
            said = f"{done.stderr.strip()}; try {failures + 1} of {TRIES}, in pages of {smaller}"
            print(f"gh api {url}: {said}", file=sys.stderr)
            size = smaller
            time.sleep(_full_jitter_delay(failures - 1))
            continue
        failures = 0
        page: list[dict[str, Any]] = json.loads(done.stdout)[key]
        for item in page:
            if item.get("id") not in seen:
                seen.add(item.get("id"))
                items.append(item)
        offset += len(page)
        if len(page) < size:
            return items


def runs_with_nonce(repo: str, nonce: str) -> dict[int, list[Job]]:
    """Every run of this workflow whose title names the nonce, with its jobs (every attempt)."""
    title = f"confirm attempt {nonce}"
    out: dict[int, list[Job]] = {}
    for run in _listing(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs", "workflow_runs"):
        if " ".join(str(run.get("display_title") or "").split()) != title:
            continue
        jobs = _listing(f"repos/{repo}/actions/runs/{run['id']}/jobs?filter=all", "jobs")
        out[int(run["id"])] = [
            Job(str(job["name"]), str(job["status"]), job.get("conclusion") or None) for job in jobs
        ]
    return out


def held_line(name: str, count: int) -> str:
    """The guard's ``$GITHUB_OUTPUT`` line for ``count`` artifacts of this run named ``name``, or
    :class:`RefusedError` for a name that is no artifact of this workflow."""
    if ARTIFACT.fullmatch(name) is None:
        raise RefusedError(f"{name!r} is not a part's, the results' or the preflight's artifact")
    if count < 0:
        raise RefusedError(f"{count} artifacts named {name}")
    return f"uploaded={'true' if count else 'false'}"


def artifacts_named(repo: str, run_id: str, name: str) -> int:
    """How many artifacts of this run carry ``name``, every attempt's."""
    path = f"repos/{repo}/actions/runs/{run_id}/artifacts?name={name}"
    return int(_gh(path, "--jq", ".total_count").strip())


def job_for(artifact: str) -> str:
    """The name of the job that uploads ``artifact``, as confirm.yml names it once its matrix is
    expanded, or :class:`RefusedError` for a name that is no artifact of this workflow."""
    if artifact == "rehearsal":
        return PLAN_JOB
    if artifact == "results":
        return MERGE_JOB
    part = PART_ARTIFACT.fullmatch(artifact)
    if part is None:
        raise RefusedError(
            f"{artifact!r} is not a part's, the results' or the preflight's artifact"
        )
    world, cell, slice_ = part.groups()
    return f"part {world} {cell} {slice_}/10"


def uploaded_before(job: str, attempt: int, jobs: list[dict[str, Any]]) -> str | None:
    """Which earlier execution of ``job`` uploaded its artifact, from the jobs of this run's
    attempts before ``attempt``: one whose :data:`UPLOAD_STEP` succeeded, described, or None when
    none did.
    :class:`RefusedError` when an earlier execution of the job that succeeded has no step that
    :data:`UPLOAD_STEP` names: the record no longer says what the guard reads from it."""
    found = None
    for record in jobs:
        if record.get("name") != job or int(record.get("run_attempt") or 0) >= attempt:
            continue
        steps = [
            step
            for step in record.get("steps") or []
            if UPLOAD_STEP.fullmatch(str(step.get("name")))
        ]
        if record.get("conclusion") == "success" and not steps:
            raise RefusedError(
                f"job {record.get('id')} of attempt {record.get('run_attempt')} succeeded with no "
                "upload-artifact step the guard recognises"
            )
        if any(step.get("conclusion") == "success" for step in steps) and found is None:
            found = f"attempt {record.get('run_attempt')}'s job {record.get('id')}"
    return found


def earlier_jobs(repo: str, run_id: str, attempt: int) -> list[dict[str, Any]]:
    """The jobs of every attempt of this run before ``attempt``, each attempt's listing whole."""
    jobs: list[dict[str, Any]] = []
    for earlier in range(1, attempt):
        jobs += _listing(f"repos/{repo}/actions/runs/{run_id}/attempts/{earlier}/jobs", "jobs")
    return jobs


def held(name: str) -> int:
    """The guard: prints ``uploaded=true`` when this run already holds the artifact ``name``, so
    the job's later steps do nothing, else ``uploaded=false``. It holds when the run's artifacts
    list the name, or, in a re-run, when an earlier execution of the job uploaded it
    (:func:`uploaded_before`).
    Exits 1, before anything is launched, when either record cannot be read."""
    try:
        repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
        attempt = int(os.environ.get("GITHUB_RUN_ATTEMPT") or "1")
        line = held_line(name, artifacts_named(repo, run_id, name))
        listed = line == "uploaded=true"
        earlier = None
        if not listed and attempt > 1:
            earlier = uploaded_before(job_for(name), attempt, earlier_jobs(repo, run_id, attempt))
            line = "uploaded=true" if earlier else line
    except RefusedError as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 1
    except (subprocess.CalledProcessError, KeyError, ValueError) as error:
        print(f"refused: this run's records could not be read ({error!r})", file=sys.stderr)
        return 1
    if listed:
        print(
            f"{name}: already uploaded in this run, as its artifacts list it; "
            "this job launches nothing",
            file=sys.stderr,
        )
    elif earlier:
        said = f"by {earlier}, though its artifacts do not list it now"
        print(f"{name}: already uploaded in this run, {said}; this job launches nothing",
              file=sys.stderr)  # fmt: skip
    elif attempt > 1:
        print(f"{name}: not yet uploaded in this run: not listed, and no earlier execution of "
              "its job uploaded it", file=sys.stderr)  # fmt: skip
    else:
        print(f"{name}: not yet uploaded in this run", file=sys.stderr)
    print(line)
    return 0


def main() -> int:
    if sys.argv[1:2] == ["held"]:
        if len(sys.argv) != 3:
            print("usage: plan.py held <artifact>", file=sys.stderr)
            return 2
        return held(sys.argv[2])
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
