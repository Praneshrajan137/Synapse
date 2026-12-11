"""The run checker's checks: each a pure function of what :mod:`scripts.check_run.source` returned.

:func:`check_run` gathers a finished run (its metadata, every job and log, every artifact, the
workflow and sums at its commit, every attestation) and returns a :class:`Report` holding each
check's verdict and everything an archive keeps. Nothing here reads the network or the disk except
through the source, and the scratch folder where subjects are written for ``gh attestation``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from scripts.check_run import logs

if TYPE_CHECKING:
    from types import ModuleType

    from scripts.check_run.source import Source

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ".github/workflows/confirm.yml"
LOCK = ".github/confirm/requirements.txt"
SUMS = ("SHA256SUMS-C", "SHA256SUMS-W", "SHA256SUMS-D1")
#: The sha256 of SHA256SUMS-C as git stores it, anchored in Bitcoin block 978278 (session 7, A1).
ANCHORED_SUMS = "9a56c70c3f739cab6d8465fe8cb233481e64026a11f7f2f9c2a3b286f88ac6d6"
ROUND = 34714612
NUMPY = "2.4.4"
PYTHON = "3.11.18"
IMAGE = "ubuntu-26.04"
WORLDS = ("W", "W-d1")
CELLS = ("N", "L", "S1", "S2", "S3")
SLICES = 10
PART_JOB = re.compile(r"^part (W|W-d1) (N|L|S1|S2|S3) (\d)/10$")
PART_ARTIFACT = re.compile(r"part-(W|W-d1)-(N|L|S1|S2|S3)-(\d)")
PART_FILE = re.compile(r"part-(W|W-d1)-(N|L|S1|S2|S3)-(\d)of10\.json")
INTERPRETER = re.compile(r"(?:^|[\s;&|(`'\"])python[0-9.]*(?=[\s'\"]|$)")

#: The workflow's helpers and its lock, by the sha256 of the bytes git stores (LF): what the plan
#: job, every guard and every install ran, pinned beside the workflow (the second review's finding
#: 9a). A change to any of them changes this table in the same pull request; a test holds them
#: equal to the tree's files.
HELPER_SHA256 = {
    ".github/confirm/plan.py": "6e629dfee6f8e45c8c18fac18f23a4550d35c5a53e55ec6e4d18e7b11724d12f",
    ".github/confirm/relays.py": "036a69a831cdae5cce8c2bccaf5aef8daa91a699ccffd27d6bc9bc12d5c4cb04",
    ".github/confirm/requirements.txt": (
        "de9d0a09c215ebf41997aa40b8bda7209c4ee416c5876ba7687a0b9237be4e7e"
    ),
}

#: Each check's name, as the report and the tests read it.
IDENTITY = "run: the confirmatory workflow, dispatched by hand on main, complete"
WORKFLOW_CHECK = (
    "workflow: every invariant at the run's commit; its helpers pinned; freeze C's sums anchored"
)
JOBS = "jobs: every one complete; each artifact uploaded once, nothing launched after it"
COMMANDS = "commands: the fixed one in every job, after freeze C's checker"
ARTIFACTS = "artifacts: each zip as GitHub recorded it, holding what its name says"
PARTS = "parts: this attempt's, launched frozen, exactly the results' record of them"
ATTESTATIONS = "attestations: every subject, to this workflow, main and commit"
NONCE = "nonce: no other run carrying it started a part"
ARCHIVE_ONLY = "archive only: every zip as GitHub recorded it"


def _shape() -> ModuleType:
    path = ROOT / ".github" / "confirm" / "shape.py"
    spec = importlib.util.spec_from_file_location("confirm_shape", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


shape = _shape()


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class Expect:
    """What the run must be: its mode and nonce, and optionally the rehearsed workflow's digest and
    the committed results to compare the artifact's with."""

    mode: str
    nonce: str = ""
    workflow_sha256: str | None = None
    results_dir: Path | None = None

    @property
    def title(self) -> str:
        return " ".join(f"confirm {self.mode} {self.nonce}".split())

    @property
    def mode_args(self) -> str:
        return f"--attempt {self.nonce}" if self.mode == "attempt" else f"--{self.mode}"

    @property
    def label(self) -> str:
        return self.nonce if self.mode == "attempt" else "dry-run"


@dataclass
class Report:
    run_id: int
    expect: Expect
    run: dict[str, Any] = field(default_factory=dict)
    jobs: list[dict[str, Any]] = field(default_factory=list)
    logs: dict[int, str] = field(default_factory=dict)
    #: Started jobs whose log GitHub did not serve, after the source's retries: job id -> why.
    unread_logs: dict[int, str] = field(default_factory=dict)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    zips: dict[str, bytes] = field(default_factory=dict)
    parts: dict[str, bytes] = field(default_factory=dict)
    results: dict[str, bytes] = field(default_factory=dict)
    rehearsal: bytes | None = None
    workflow_text: bytes | None = None
    attestations: dict[str, dict[str, Any] | None] = field(default_factory=dict)
    bundles: dict[str, bytes] = field(default_factory=dict)
    trusted_root: bytes | None = None
    images: dict[str, int] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.checks.append(Check(name, ok, detail))

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(check.ok for check in self.checks)

    def summary(self) -> dict[str, Any]:
        return {
            "run": self.run_id,
            "mode": self.expect.mode,
            "nonce": self.expect.nonce,
            "ok": self.ok,
            "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in self.checks],
        }


def lf_sha256(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def frozen_digests(texts: dict[str, bytes]) -> dict[str, str]:
    """Every file the three sums list, by path, with its sha256: the launcher's own reading
    (``scripts.confirm.launch.frozen_digests``), from the sums' bytes at a commit."""
    digests: dict[str, str] = {}
    for name in SUMS:
        for line in texts[name].decode("utf-8").splitlines():
            if line.strip():
                digest, rel = line.split(maxsplit=1)
                digests[rel.lstrip("*").strip()] = digest
    return digests


def expected_imports(texts: dict[str, bytes]) -> str:
    """The digest every part and merge must record as ``imports``, from the sums at the commit."""
    from scripts.confirm.launch import imports_digest

    return imports_digest(frozen_digests(texts))


def unzip_one(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}


def _python_lines(step: logs.Step) -> list[str]:
    return [
        line.strip()
        for line in step.script
        if INTERPRETER.search(line) or "scripts/confirm" in line or "scripts.confirm" in line
    ]


def command_pattern(
    kind: str, expect: Expect, world: str = "", cell: str = "", index: str = ""
) -> re.Pattern[str]:
    """The fixed command a job of this kind must start the launcher with, as its log shows it."""
    launch = re.escape(shape.LAUNCH)
    if kind == "plan":
        return re.compile(re.escape(shape.COMMANDS["plan"]))
    args = re.escape(expect.mode_args)
    if kind == "merge":
        return re.compile(rf"{launch} {args} --merge /\S+/parts")
    tail = re.escape(f" --worlds {world} --cells {cell} --chunk {index}/10 --workers 4 --raw-out ")
    return re.compile(rf"{launch} {args}{tail}/\S+/parts")


def job_kind(name: str) -> tuple[str, str, str, str]:
    found = PART_JOB.match(name)
    if found:
        return "part", found.group(1), found.group(2), found.group(3)
    if name.startswith("plan"):
        return "plan", "", "", ""
    if name.startswith("merge"):
        return "merge", "", "", ""
    return "other", "", "", ""


def started(job: dict[str, Any]) -> bool:
    """Whether a job record ran anything. GitHub lists a skipped job, and one cancelled while
    still queued, with no steps; and after a re-run it can list ghost records of a job, still
    "queued" in a completed run, beside the record that ran (measured on run 47030019669).
    None of these has a log or a command."""
    return (
        job.get("status") == "completed"
        and job.get("conclusion") != "skipped"
        and bool(job.get("steps"))
    )


def ran(report: Report) -> list[dict[str, Any]]:
    """The job attempts that ran. A job that never started (:func:`started`) ran nothing. GitHub
    lists such jobs in two faithful cases, and both are dropped here:

    - a rehearsal skips its part and merge jobs by design, listing the part matrix once, under
      its unexpanded name;
    - a later attempt of the run superseded it. Re-running failed parts lists the earlier
      attempt's skipped merge, and re-running a failed plan job lists the part matrix it
      skipped, unexpanded; a cancelled run lists its queued jobs cancelled, with no steps.

    A record that never started is also dropped when the same job has a record that started in
    the same or a later attempt: GitHub's ghost records beside the one that ran. Outside a
    rehearsal, a job with no record that started in the run's last attempt is kept: the run is
    incomplete, and the checks fail."""
    last = int(report.run.get("run_attempt") or 1)
    latest_start: dict[str, int] = {}
    for job in report.jobs:
        if started(job):
            name, attempt = str(job.get("name")), int(job.get("run_attempt") or 1)
            latest_start[name] = max(latest_start.get(name, 0), attempt)
    kept = []
    for job in report.jobs:
        attempt = int(job.get("run_attempt") or 1)
        superseded = (
            report.expect.mode == "rehearse"
            or attempt < last
            or latest_start.get(str(job.get("name")), 0) >= attempt
        )
        if started(job) or not superseded:
            kept.append(job)
    return kept


def executions(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each job's distinct executions. A re-run attempt lists every job that had succeeded as a
    new record, with a new id but the start time, steps and log of the execution it copies
    (measured on run 47030019669). Such a copy is collapsed into the earliest record of that
    execution, so a faithful re-run is not read as a second run of every part; a genuine
    re-run starts later, and stays."""
    kept: dict[tuple[str, str, str], dict[str, Any]] = {}
    for job in sorted(jobs, key=lambda j: int(j.get("run_attempt") or 1)):
        moment = str(job.get("started_at")) if started(job) else f"never {job.get('id')}"
        kept.setdefault((str(job.get("name")), moment, str(job.get("conclusion"))), job)
    return list(kept.values())


def guard_line(kind: str, world: str, cell: str, index: str) -> str:
    """The guard a job runs before its attestation and upload, and a part or the merge before its
    launcher, as its log shows it (``.github/confirm/plan.py held``)."""
    name = {"plan": "rehearsal", "merge": "results"}.get(kind, f"part-{world}-{cell}-{index}")
    return f'python -I .github/confirm/plan.py held {name} >> "$GITHUB_OUTPUT"'


def uploaded(job: dict[str, Any]) -> bool:
    """Whether the job's upload step succeeded, as GitHub lists the job's steps."""
    return any(
        "upload-artifact" in str(step.get("name")) and step.get("conclusion") == "success"
        for step in job.get("steps") or []
    )


def launches(report: Report, job: dict[str, Any]) -> list[str]:
    """Each start of the launcher the job's log shows. A job that never started has none."""
    if not started(job):
        return []
    log = logs.parse(report.logs.get(int(job["id"]), ""))
    return [
        line
        for step in log.steps
        for line in _python_lines(step)
        if "scripts/confirm" in line or "scripts.confirm" in line
    ]


def check_commands(report: Report) -> None:  # noqa: C901 - one rule per branch
    """Every execution of every job: the launcher at most once, exactly as fixed, after freeze C's
    checker and, in a part or the merge, after the guard; the guard in every execution that
    succeeded, so one that launched nothing did so because the run already held its artifact; the
    run's image wherever the launcher ran; and no other Python but the hash-locked install and the
    workflow's helpers."""
    problems: list[str] = []
    launched = 0
    jobs = executions(ran(report))
    for job in jobs:
        if not started(job):
            continue  # it ran nothing; check_jobs names one left in the last attempt
        kind, world, cell, index = job_kind(str(job.get("name")))
        if kind == "other":
            problems.append(f"an unexpected job {job.get('name')!r}")
            continue
        if int(job["id"]) in report.unread_logs:
            reason = report.unread_logs[int(job["id"])]
            problems.append(
                f"{job.get('name')} (job {job['id']}): its log could not be read ({reason})"
            )
            continue
        log = logs.parse(report.logs.get(int(job["id"]), ""))
        image = f"{log.image or '?'} {log.image_version or '?'}"
        report.images[image] = report.images.get(image, 0) + 1
        checker_at, guard_at, starts = -1, -1, []
        guard = guard_line(kind, world, cell, index)
        for at, step in enumerate(log.steps):
            for line in _python_lines(step):
                if line == shape.CHECKER:
                    checker_at = at if checker_at < 0 else checker_at
                elif line == guard:
                    guard_at = at if guard_at < 0 else guard_at
                elif "scripts/confirm" in line or "scripts.confirm" in line:
                    starts.append((at, line))
                elif line != shape.INSTALL and not line.startswith(shape.HELPERS):
                    problems.append(f"{job['name']}: an unexpected Python command {line!r}")
        succeeded = job.get("conclusion") == "success"
        if len(starts) > 1:
            problems.append(f"{job['name']}: {len(starts)} launcher commands, not one")
        if succeeded and kind == "plan" and not starts:
            problems.append(f"{job['name']}: the preflight did not run")
        if succeeded and guard_at < 0:
            problems.append(f"{job['name']}: its log shows no guard ({guard})")
        # An execution that launched nothing ran nothing of the run's, wherever it ran.
        if starts and log.image != IMAGE:
            problems.append(f"{job['name']} (attempt {job.get('run_attempt')}): image {log.image}")
        pattern = command_pattern(kind, report.expect, world, cell, index)
        for at, line in starts:
            launched += 1
            if pattern.fullmatch(line) is None:
                problems.append(
                    f"{job['name']}: the launcher ran as {line!r}, not the fixed command"
                )
            if checker_at < 0 or checker_at > at:
                problems.append(
                    f"{job['name']}: freeze C's checker did not run before the launcher"
                )
            # The plan job's launcher reads only the past round of the preflight: no guard.
            if kind in ("part", "merge") and (guard_at < 0 or guard_at > at):
                problems.append(
                    f"{job['name']}: the guard against a second read did not run before "
                    "the launcher"
                )
    report.add(
        COMMANDS,
        not problems,
        "; ".join(problems[:8])
        or f"{launched} launcher commands in {len(jobs)} job attempts; images {report.images}",
    )


def check_jobs(report: Report) -> None:
    """Each job's last execution succeeded, and no job uploaded in two executions. A part or the
    merge launched, and launched in no execution after the one that uploaded it: a re-run before
    the upload starts the launcher again (freeze C: a part whose job fails before its upload may be
    re-run), and a re-run after it launches nothing, as its guard decides (``plan.py held``). An
    execution that launched and succeeded uploaded."""
    by_name: dict[str, list[dict[str, Any]]] = {}
    for job in executions(ran(report)):
        by_name.setdefault(str(job["name"]), []).append(job)
    expected = {"plan"} if report.expect.mode == "rehearse" else {"plan", "merge", "part"}
    kinds = {job_kind(name)[0] for name in by_name}
    problems = [] if kinds == expected else [f"job kinds {sorted(kinds)}, not {sorted(expected)}"]
    parts = [name for name in by_name if job_kind(name)[0] == "part"]
    if report.expect.mode != "rehearse" and len(parts) != len(WORLDS) * len(CELLS) * SLICES:
        problems.append(f"{len(parts)} part jobs, not {len(WORLDS) * len(CELLS) * SLICES}")
    reruns = idle = 0
    for name, runs in sorted(by_name.items()):
        runs.sort(key=lambda job: int(job.get("run_attempt") or 1))
        if runs[-1].get("conclusion") != "success":
            problems.append(f"{name}: its last execution is {runs[-1].get('conclusion')}")
        reruns += len(runs) - 1
        uploads = [at for at, job in enumerate(runs) if uploaded(job)]
        if len(uploads) > 1:
            problems.append(f"{name}: uploaded in {len(uploads)} executions")
        if job_kind(name)[0] not in ("part", "merge"):
            continue  # the plan job's launcher reads only the preflight's past round
        unread = [job for job in runs if int(job["id"]) in report.unread_logs]
        if unread:
            ids = ", ".join(str(job["id"]) for job in unread)
            problems.append(
                f"{name}: the log of job {ids} could not be read, so whether it launched is unknown"
            )
        # An unread execution is neither launched nor idle: its launch status is unknown, and says
        # nothing for or against "no execution launched it" (CodeRabbit's review of #140).
        launched = [
            at
            for at, job in enumerate(runs)
            if int(job["id"]) not in report.unread_logs and launches(report, job)
        ]
        idle += len(runs) - len(launched) - len(unread)
        if not launched and not unread:
            problems.append(f"{name}: no execution launched it")
        if uploads and any(at > uploads[0] for at in launched):
            problems.append(f"{name}: launched again after its upload")
        if any(runs[at].get("conclusion") == "success" and at not in uploads for at in launched):
            problems.append(f"{name}: an execution launched and succeeded without uploading")
    report.add(
        JOBS,
        not problems,
        "; ".join(problems[:8])
        or f"{len(by_name)} jobs; {reruns} re-run execution(s), {idle} of them launching nothing",
    )


def check_identity(report: Report, source: Source) -> None:
    run = report.run
    problems = []
    if run.get("path") != WORKFLOW:
        problems.append(f"workflow {run.get('path')}")
    if run.get("event") != "workflow_dispatch":
        problems.append(f"event {run.get('event')}")
    if run.get("head_branch") != "main":
        problems.append(f"branch {run.get('head_branch')}")
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        problems.append(f"status {run.get('status')} {run.get('conclusion')}")
    title = " ".join(str(run.get("display_title", "")).split())
    if title != report.expect.title:
        problems.append(f"title {title!r}, not {report.expect.title!r}")
    sha = str(run.get("head_sha"))
    if not source.on_main(sha):
        problems.append(f"commit {sha} is not on origin/main")
    report.add(
        IDENTITY,
        not problems,
        "; ".join(problems) or f"{title}, commit {sha}",
    )


def check_workflow(report: Report, source: Source) -> dict[str, bytes]:
    """The workflow and freeze C's sums at the run's commit; returns the sums' bytes."""
    sha = str(report.run.get("head_sha"))
    text = source.file_at(sha, WORKFLOW)
    lock = source.file_at(sha, LOCK)
    report.workflow_text = text
    problems = []
    if text is None or lock is None:
        problems.append("the workflow or its lock is missing at the run's commit")
    else:
        digest = lf_sha256(text)
        if report.expect.workflow_sha256 and digest != report.expect.workflow_sha256:
            problems.append(
                f"workflow sha256 {digest}, not the rehearsed {report.expect.workflow_sha256}"
            )
        problems += [
            f"shape: {p}" for p in shape.problems(yaml.safe_load(text), lock.decode("utf-8"))
        ]
    for path, digest in sorted(HELPER_SHA256.items()):
        helper = source.file_at(sha, path)
        if helper is None or lf_sha256(helper) != digest:
            problems.append(f"{path} at the run's commit is not the pinned one")
    sums = {name: source.file_at(sha, f"docs/truth/sealed/{name}") for name in SUMS}
    if any(value is None for value in sums.values()):
        problems.append("freeze C's chained sums are missing at the run's commit")
    elif lf_sha256(sums["SHA256SUMS-C"] or b"") != ANCHORED_SUMS:
        problems.append("SHA256SUMS-C at the run's commit is not the one anchored in Bitcoin")
    report.add(
        WORKFLOW_CHECK,
        not problems,
        "; ".join(problems[:6]) or f"workflow sha256 {lf_sha256(text or b'')}",
    )
    return {name: value for name, value in sums.items() if value is not None}


def check_artifacts(report: Report, source: Source) -> None:
    """Every artifact's zip equal to GitHub's digest of it; the parts and results extracted."""
    expect = report.expect
    names = {"rehearsal"}
    if expect.mode != "rehearse":
        names |= {"results"} | {
            f"part-{w}-{c}-{i}" for w in WORLDS for c in CELLS for i in range(SLICES)
        }
    found = {str(a["name"]): a for a in report.artifacts}
    problems = []
    doubled = sorted(
        name for name, n in Counter(str(a["name"]) for a in report.artifacts).items() if n > 1
    )
    if doubled:
        problems.append(f"artifacts named more than once: {doubled[:4]}")
    if set(found) != names:
        missing, extra = sorted(names - set(found)), sorted(set(found) - names)
        problems.append(f"artifacts missing {missing[:4]} extra {extra[:4]}")
    for name in sorted(set(found) & names):
        artifact = found[name]
        try:
            data = source.artifact_zip(int(artifact["id"]))
        except RuntimeError as error:
            problems.append(f"{name}: its zip could not be downloaded ({error})")
            continue
        report.zips[name] = data
        recorded = str(artifact.get("digest") or "")
        if recorded != "sha256:" + hashlib.sha256(data).hexdigest():
            problems.append(f"{name}: the zip's sha256 is not GitHub's digest {recorded}")
            continue
        files = unzip_one(data)
        if name == "rehearsal":
            report.rehearsal = files.get("rehearsal.json")
        elif name == "results":
            report.results.update(files)
        else:
            matched = PART_ARTIFACT.fullmatch(name)
            if matched is None:
                problems.append(f"{name}: not a part's name")
                continue
            world, cell, index = matched.groups()
            expected_file = f"part-{world}-{cell}-{index}of10.json"
            if list(files) != [expected_file]:
                problems.append(f"{name}: holds {sorted(files)}, not {expected_file}")
                continue
            report.parts[expected_file] = files[expected_file]
    report.add(
        ARTIFACTS,
        not problems,
        "; ".join(problems[:6]) or f"{len(report.zips)} artifacts",
    )


def _environment_problems(
    env: dict[str, Any], who: str, report: Report, imports: str, job: str
) -> list[str]:
    github = env.get("github") or {}
    problems = []
    checks = {
        "launched_frozen": (env.get("launched_frozen"), True),
        "imports": (env.get("imports"), imports),
        "numpy": (env.get("numpy"), NUMPY),
        "python": (env.get("python"), PYTHON),
        "run": (github.get("GITHUB_RUN_ID"), str(report.run_id)),
        "commit": (github.get("GITHUB_SHA"), report.run.get("head_sha")),
        "repository": (
            github.get("GITHUB_REPOSITORY"),
            (report.run.get("repository") or {}).get("full_name"),
        ),
        "job": (github.get("GITHUB_JOB"), job),
        "os": (github.get("RUNNER_OS"), "Linux"),
    }
    for key, (got, want) in checks.items():
        if got != want:
            problems.append(f"{who}: {key} {got!r}, not {want!r}")
    return problems


def check_parts(report: Report, imports: str) -> None:
    """Each part and each results file: this attempt's, launched frozen, on the run's environment,
    and every part's sha256 among the results' record of its parts, exactly."""
    expect = report.expect
    if expect.mode == "rehearse":
        return
    problems: list[str] = []
    signatures: set[Any] = set()
    digests: dict[str, set[str]] = {world: set() for world in WORLDS}
    for name, data in sorted(report.parts.items()):
        part = json.loads(data.decode("utf-8"))
        world = str(part.get("world"))
        named = PART_FILE.fullmatch(name)
        if (
            named is not None
            and named.group(1) == world
            and sorted(part.get("rows") or {}) == [named.group(2)]
        ):
            digests[world].add(lf_sha256(data))
        else:
            problems.append(
                f"{name}: holds world {world!r}, cells {sorted(part.get('rows') or {})}"
            )
        if part.get("attempt") != expect.label:
            problems.append(f"{name}: attempt {part.get('attempt')!r}")
        want_round = ROUND if expect.mode == "attempt" else None
        if part.get("round") != want_round:
            problems.append(f"{name}: round {part.get('round')!r}")
        signatures.add(part.get("signature"))
        problems += _environment_problems(
            part.get("environment") or {}, name, report, imports, "part"
        )
    for world in WORLDS:
        file = f"{expect.label}-{world}.json"
        if file not in report.results:
            problems.append(f"the results artifact lacks {file}")
            continue
        result = json.loads(report.results[file].decode("utf-8"))
        recorded = {str(p["sha256"]) for p in result.get("parts") or []}
        if recorded != digests[world] or len(recorded) != len(CELLS) * SLICES:
            problems.append(
                f"{file}: its parts' sha256 are not the artifacts' ({len(recorded)} recorded)"
            )
        if result.get("commit") != report.run.get("head_sha"):
            problems.append(f"{file}: commit {result.get('commit')}")
        if result.get("freeze_c_sums_sha256") != ANCHORED_SUMS:
            problems.append(f"{file}: freeze C sums {result.get('freeze_c_sums_sha256')}")
        if result.get("attempt") != expect.label or result.get("round") != (
            ROUND if expect.mode == "attempt" else None
        ):
            problems.append(f"{file}: attempt or round differ")
        signatures.add(result.get("signature"))
        problems += _environment_problems(
            result.get("merge_environment") or {}, file, report, imports, "merge"
        )
        if expect.results_dir is not None:
            committed = expect.results_dir / file
            if not committed.is_file() or lf_sha256(committed.read_bytes()) != lf_sha256(
                report.results[file]
            ):
                problems.append(f"{file}: the committed copy differs from the run's")
    if len(signatures) != 1 or (expect.mode == "attempt" and None in signatures):
        problems.append(f"the parts and results name {len(signatures)} signatures")
    report.add(
        PARTS,
        not problems,
        "; ".join(problems[:8])
        or f"{len(report.parts)} parts, {len(report.results)} results files",
    )


def _find(tree: Any, key: str) -> list[Any]:
    found: list[Any] = []
    if isinstance(tree, dict):
        for k, v in tree.items():
            if k == key:
                found.append(v)
            found += _find(v, key)
    elif isinstance(tree, list):
        for item in tree:
            found += _find(item, key)
    return found


def check_attestations(report: Report, source: Source, scratch: Path) -> None:
    """Every part, results file and the rehearsal report attested to this workflow, ``main``, the
    run's commit and GitHub's runners, its certificate naming this repository by its numeric id.
    Each subject's bundle is downloaded once and verified offline against one trusted root,
    fetched once, so the bundles and root the archive keeps are the ones verified."""
    subjects = dict(report.parts) | dict(report.results)
    if report.rehearsal is not None:
        subjects["rehearsal.json"] = report.rehearsal
    folder = scratch / "subjects"
    folder.mkdir(parents=True, exist_ok=True)
    report.trusted_root = source.trusted_root()
    root = scratch / "trusted_root.jsonl"
    root.write_bytes(report.trusted_root)
    repo_id = str((report.run.get("repository") or {}).get("id"))
    sha = str(report.run.get("head_sha"))
    problems = []
    for name, data in sorted(subjects.items()):
        path = folder / name
        path.write_bytes(data)
        into = scratch / "bundles" / name
        shutil.rmtree(into, ignore_errors=True)
        try:
            got = source.download_attestations(path, into)
        except RuntimeError as error:
            report.attestations[name] = None
            problems.append(f"{name}: no attestation found ({error})")
            continue
        if len(got) != 1:
            report.attestations[name] = None
            problems.append(f"{name}: {len(got)} bundle files, not one")
            continue
        report.bundles[name] = got[0].read_bytes()
        result = source.verify_attestation(path, WORKFLOW, sha, got[0], root)
        report.attestations[name] = result
        if result is None:
            problems.append(f"{name}: no attestation verifies")
            continue
        ids = {str(v) for v in _find(result, "sourceRepositoryIdentifier")}
        if ids != {repo_id}:
            problems.append(
                f"{name}: the certificate names repository {sorted(ids)}, not {repo_id}"
            )
    report.add(
        ATTESTATIONS,
        not problems,
        "; ".join(problems[:6]) or f"{len(subjects)} subjects verified",
    )


def check_nonce_unique(report: Report, source: Source) -> None:
    if report.expect.mode != "attempt":
        return
    others = [
        run
        for run in source.workflow_runs("confirm.yml")
        if " ".join(str(run.get("display_title", "")).split()) == report.expect.title
        and int(run["id"]) != report.run_id
    ]
    started = []
    for run in others:
        for job in source.jobs(int(run["id"])):
            ran = job.get("status") == "in_progress" or (
                job.get("status") == "completed" and job.get("conclusion") not in (None, "skipped")
            )
            if job_kind(str(job.get("name")))[0] == "part" and ran:
                started.append(int(run["id"]))
                break
    report.add(
        NONCE,
        not started,
        f"other runs with the nonce: {sorted(int(r['id']) for r in others)}; "
        f"started parts: {started}",
    )


def read_logs(report: Report, source: Source) -> None:
    """Every started job's log (GitHub answers 404 for the log of a job that never started). A log
    GitHub does not serve, after the source's retries, goes in ``report.unread_logs`` and is named
    by every check that needs it, and the rest of the run is still read, checked and archived. One
    record GitHub cannot serve must not cost the archive of all the others: on 2026-12-07 one
    artifact of run 47155482777 answered HTTP 500 to every download, and the whole check, archive
    included, ended on it (truth session 7, F-67)."""
    for job in report.jobs:
        if started(job):
            try:
                report.logs[int(job["id"])] = source.log(int(job["id"]))
            except RuntimeError as error:
                report.unread_logs[int(job["id"])] = str(error)


def gather_only(source: Source, run_id: int) -> Report:
    """Archive-only: a run of another workflow (session 6's dry run), gathered without the
    confirmatory workflow's checks. Every zip is still checked against GitHub's digest of it, and
    every ``part-*.json`` and other JSON file it holds is kept."""
    report = Report(run_id, Expect(mode="archive-only"))
    report.run = source.run(run_id)
    report.jobs = source.jobs(run_id)
    read_logs(report, source)
    report.artifacts = source.artifacts(run_id)
    report.workflow_text = source.file_at(
        str(report.run.get("head_sha")), str(report.run.get("path"))
    )
    problems = [
        f"the log of job {job_id} could not be read ({why})"
        for job_id, why in sorted(report.unread_logs.items())
    ]
    for artifact in sorted(report.artifacts, key=lambda a: str(a["name"])):
        try:
            data = source.artifact_zip(int(artifact["id"]))
        except RuntimeError as error:
            problems.append(f"{artifact['name']}: its zip could not be downloaded ({error})")
            continue
        report.zips[str(artifact["name"])] = data
        if str(artifact.get("digest") or "") != "sha256:" + hashlib.sha256(data).hexdigest():
            problems.append(f"{artifact['name']}: the zip's sha256 is not GitHub's digest")
            continue
        for name, content in unzip_one(data).items():
            base = Path(name).name
            if base.startswith("part-") and base.endswith(".json"):
                report.parts[base] = content
            elif base.endswith(".json"):
                report.results[base] = content
    report.add(
        ARCHIVE_ONLY,
        not problems,
        "; ".join(problems[:6]) or f"{len(report.zips)} artifacts, {len(report.parts)} parts",
    )
    return report


def check_run(source: Source, run_id: int, expect: Expect, scratch: Path) -> Report:
    """Gather the run through ``source`` and apply every check."""
    report = Report(run_id, expect)
    report.run = source.run(run_id)
    report.jobs = source.jobs(run_id)
    read_logs(report, source)
    report.artifacts = source.artifacts(run_id)
    check_identity(report, source)
    sums = check_workflow(report, source)
    check_jobs(report)
    check_commands(report)
    check_artifacts(report, source)
    imports = expected_imports(sums) if len(sums) == len(SUMS) else ""
    check_parts(report, imports)
    check_attestations(report, source, scratch)
    check_nonce_unique(report, source)
    return report
