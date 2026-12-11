"""The run checker (truth session 7, gate A3), each check failing on a planted mismatch of its kind.

A fake source builds a complete, correct run of the confirmatory workflow:
- the real workflow, lock and freeze C sums;
- 100 parts and both results files, cross-referenced by sha256;
- every job's log in GitHub's own format;
- every artifact's digest, and an attestation for every subject.

That run must pass. Then each test plants one mismatch, of the kinds the gate names (a command, the
workflow or commit, an artifact's digest, an attestation, a launch record) and the rest the checker
covers. Each plant must fail the check that names it, and only through that check's verdict.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

from scripts.check_run import archive, checks

ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40
RUN = 4242
REPO = "owner/name"
REPO_ID = 42
NONCE = "0123456789abcdef0123456789abcdef"
SIGNATURE = "ab" * 48
UPLOAD = "Run actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive_file:
        for name, data in files.items():
            archive_file.writestr(name, data)
    return buffer.getvalue()


def _log(commands: list[str], image: str = "ubuntu-26.04") -> str:
    stamp = "2026-12-11T04:31:00.0000000Z "
    lines = [
        "﻿" + stamp + "Current runner version: '2.338.2'",
        "##[group]Runner Image",
        f"Image: {image}",
        "Version: 20261129.15.1",
        "##[endgroup]",
    ]
    for command in commands:
        lines += [
            f"##[group]Run {command}",
            f"\x1b[36;1m{command}\x1b[0m",
            "shell: /usr/bin/bash",
            "##[endgroup]",
        ]
    return "\n".join(stamp + line if not line.startswith("﻿") else line for line in lines) + "\n"


def _sums() -> dict[str, bytes]:
    return {
        name: (ROOT / "docs" / "truth" / "sealed" / name).read_bytes().replace(b"\r\n", b"\n")
        for name in checks.SUMS
    }


class FakeRun:
    """A complete, correct run, every piece of which a test may plant a fault in."""

    def __init__(self, mode: str = "dry-run", nonce: str = "") -> None:
        self.repo = REPO
        self.expect = checks.Expect(mode, nonce)
        self.on_main_value = True
        self.unattested: set[str] = set()
        self.forged: set[str] = set()
        self.split: set[str] = set()
        self.root = ROOT_BYTES
        self.repo_ids: dict[str, str] = {}
        self.other_runs: list[dict[str, Any]] = []
        self.other_jobs: dict[int, list[dict[str, Any]]] = {}
        self.files: dict[str, bytes] = {
            checks.WORKFLOW: (ROOT / checks.WORKFLOW).read_bytes().replace(b"\r\n", b"\n"),
            checks.LOCK: (ROOT / checks.LOCK).read_bytes().replace(b"\r\n", b"\n"),
            **{
                path: (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
                for path in checks.HELPER_SHA256
            },
            **{f"docs/truth/sealed/{name}": data for name, data in _sums().items()},
        }
        imports = checks.expected_imports(_sums())
        attempt = mode == "attempt"
        head = {
            "attempt": self.expect.label,
            "round": checks.ROUND if attempt else None,
            "signature": SIGNATURE if attempt else None,
        }

        def env(job: str) -> dict[str, Any]:
            return {
                "launched_frozen": True,
                "imports": imports,
                "numpy": checks.NUMPY,
                "python": checks.PYTHON,
                "github": {
                    "GITHUB_RUN_ID": str(RUN),
                    "GITHUB_SHA": SHA,
                    "GITHUB_REPOSITORY": REPO,
                    "GITHUB_JOB": job,
                    "RUNNER_OS": "Linux",
                },
            }

        self.run_meta: dict[str, Any] = {
            "id": RUN,
            "path": checks.WORKFLOW,
            "event": "workflow_dispatch",
            "head_branch": "main",
            "head_sha": SHA,
            "status": "completed",
            "conclusion": "success",
            "display_title": self.expect.title + " ",
            "repository": {"id": REPO_ID, "full_name": REPO, "owner": {"login": "o", "id": 5}},
            "actor": {"login": "o", "id": 5},
            "triggering_actor": {"login": "someone-else", "id": 6},
        }
        self.jobs_list: list[dict[str, Any]] = []
        self.logs: dict[int, str] = {}
        self.parts: dict[str, bytes] = {}
        next_id = 100

        def add_job(name: str, commands: list[str]) -> None:
            nonlocal next_id
            next_id += 1
            steps = [{"name": UPLOAD, "conclusion": "success"}]
            self.jobs_list.append(
                {
                    "id": next_id,
                    "name": name,
                    "run_attempt": 1,
                    "status": "completed",
                    "conclusion": "success",
                    "started_at": _moment(next_id),
                    "steps": steps,
                }
            )
            self.logs[next_id] = _log(commands)

        install = checks.shape.INSTALL
        add_job(
            "plan - the inputs, the clock, freeze C and the outside steps",
            [
                'python -I .github/confirm/plan.py >> "$GITHUB_OUTPUT"',
                install,
                checks.shape.CHECKER,
                checks.shape.COMMANDS["plan"],
                'python -I .github/confirm/relays.py "$RUNNER_TEMP/rehearsal.json" "x"',
                checks.guard_line("plan", "", "", ""),
            ],
        )
        self.artifacts_list: list[dict[str, Any]] = []
        self.zips: dict[int, bytes] = {}

        def add_artifact(name: str, files: dict[str, bytes]) -> None:
            data = _zip(files)
            artifact_id = 9000 + len(self.artifacts_list)
            self.zips[artifact_id] = data
            self.artifacts_list.append(
                {
                    "id": artifact_id,
                    "name": name,
                    "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                }
            )

        add_artifact("rehearsal", {"rehearsal.json": b'{"round":34052212}\n'})
        if mode == "rehearse":
            # As GitHub lists a rehearsal's skipped jobs: the part matrix once, unexpanded.
            for job_id, skipped in (
                (98, "part ${{ matrix.world }} ${{ matrix.cell }} ${{ matrix.slice }}/10"),
                (99, "merge - both worlds, through the launcher"),
            ):
                self.jobs_list.append(
                    {
                        "id": job_id,
                        "name": skipped,
                        "run_attempt": 1,
                        "status": "completed",
                        "conclusion": "skipped",
                        "steps": [],
                    }
                )
            return
        digests: dict[str, list[str]] = {w: [] for w in checks.WORLDS}
        for world in checks.WORLDS:
            for cell in checks.CELLS:
                for index in range(checks.SLICES):
                    name = f"part-{world}-{cell}-{index}of10.json"
                    part = {
                        **head,
                        "world": world,
                        "rows": {cell: [{"j": index, "seed": 1}]},
                        "environment": env("part"),
                    }
                    data = (json.dumps(part, sort_keys=True, separators=(",", ":")) + "\n").encode()
                    self.parts[name] = data
                    digests[world].append(hashlib.sha256(data).hexdigest())
                    command = (
                        f"{checks.shape.LAUNCH} {self.expect.mode_args} --worlds {world} "
                        f"--cells {cell} --chunk {index}/10 --workers 4 "
                        "--raw-out /home/runner/work/_temp/parts"
                    )
                    guard = checks.guard_line("part", world, cell, str(index))
                    add_job(
                        f"part {world} {cell} {index}/10",
                        [install, checks.shape.CHECKER, guard, command],
                    )
                    add_artifact(f"part-{world}-{cell}-{index}", {name: data})
        results = {}
        for world in checks.WORLDS:
            document = {
                **head,
                "world": world,
                "commit": SHA,
                "freeze_c_sums_sha256": checks.ANCHORED_SUMS,
                "parts": [{"sha256": d} for d in sorted(digests[world])],
                "merge_environment": env("merge"),
            }
            results[f"{self.expect.label}-{world}.json"] = (
                json.dumps(document, sort_keys=True) + "\n"
            ).encode()
        add_job(
            "merge - both worlds, through the launcher",
            [
                install,
                checks.shape.CHECKER,
                checks.guard_line("merge", "", "", ""),
                f"{checks.shape.LAUNCH} {self.expect.mode_args} "
                "--merge /home/runner/work/_temp/parts",
            ],
        )
        add_artifact("results", results)

    # The Source interface.
    def run(self, run_id: int) -> dict[str, Any]:
        return self.run_meta

    def jobs(self, run_id: int) -> list[dict[str, Any]]:
        return self.jobs_list if run_id == RUN else self.other_jobs.get(run_id, [])

    def log(self, job_id: int) -> str:
        return self.logs[job_id]

    def artifacts(self, run_id: int) -> list[dict[str, Any]]:
        return self.artifacts_list

    def artifact_zip(self, artifact_id: int) -> bytes:
        return self.zips[artifact_id]

    def workflow_runs(self, workflow: str) -> list[dict[str, Any]]:
        return [{"id": RUN, "display_title": self.run_meta["display_title"]}, *self.other_runs]

    def file_at(self, sha: str, path: str) -> bytes | None:
        return self.files.get(path)

    def on_main(self, sha: str) -> bool:
        return self.on_main_value

    def verify_attestation(
        self, path: Path, workflow: str, sha: str, bundle: Path, trusted_root: Path
    ) -> dict[str, Any] | None:
        # A bundle verifies only as its own subject's, and only under the root it was signed in.
        own = bundle.read_bytes() == _bundle(path.name)
        if not own or trusted_root.read_bytes() != ROOT_BYTES:
            return None
        rid = self.repo_ids.get(path.name, str(REPO_ID))
        return {
            "verificationResult": {
                "signature": {"certificate": {"sourceRepositoryIdentifier": rid}}
            }
        }

    def download_attestations(self, path: Path, into: Path) -> list[Path]:
        if path.name in self.unattested:
            raise RuntimeError("no attestations found")
        into.mkdir(parents=True, exist_ok=True)
        bundle = into / "bundle.jsonl"
        bundle.write_bytes(b"forged\n" if path.name in self.forged else _bundle(path.name))
        if path.name in self.split:
            (into / "second.jsonl").write_bytes(_bundle(path.name))
            return [bundle, into / "second.jsonl"]
        return [bundle]

    def trusted_root(self) -> bytes:
        return self.root


ROOT_BYTES = b'{"trusted":"root"}\n'


def _bundle(name: str) -> bytes:
    return ('{"bundle":"' + name + '"}\n').encode()


def _check(fake: FakeRun, tmp_path: Path) -> checks.Report:
    return checks.check_run(fake, RUN, fake.expect, tmp_path)


def _failed(report: checks.Report) -> list[str]:
    return [c.name for c in report.checks if not c.ok]


@pytest.mark.parametrize(("mode", "nonce"), [("dry-run", ""), ("attempt", NONCE), ("rehearse", "")])
def test_a_correct_run_passes_every_check(mode: str, nonce: str, tmp_path: Path) -> None:
    report = _check(FakeRun(mode, nonce), tmp_path)
    assert report.ok, [(c.name, c.detail) for c in report.checks if not c.ok]


def _part_job(fake: FakeRun, name: str = "part W N 3/10") -> dict[str, Any]:
    return next(j for j in fake.jobs_list if j["name"] == name)


def _replace_in_log(fake: FakeRun, job: dict[str, Any], old: str, new: str) -> None:
    assert old in fake.logs[job["id"]]
    fake.logs[job["id"]] = fake.logs[job["id"]].replace(old, new)


def _artifact_of(fake: FakeRun, name: str) -> dict[str, Any]:
    base = name.removesuffix("of10.json")
    return next(a for a in fake.artifacts_list if a["name"] == base)


COMMAND = checks.COMMANDS
JOBS = checks.JOBS
IDENTITY = checks.IDENTITY
WORKFLOW = checks.WORKFLOW_CHECK
ARTIFACTS = checks.ARTIFACTS
PARTS = checks.PARTS
ATTEST = checks.ATTESTATIONS
NONCE_CHECK = checks.NONCE


def test_a_command_without_isolation_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    _replace_in_log(
        fake, _part_job(fake), "python -I -u scripts/confirm", "python -u scripts/confirm"
    )
    assert _failed(_check(fake, tmp_path)) == [COMMAND]


def test_another_entry_script_fails(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    _replace_in_log(
        fake, _part_job(fake, "part W-d1 S1 7/10"), "scripts/confirm/launch.py", "start.py"
    )
    report = _check(fake, tmp_path)
    # The command check names the script; the jobs check, that the launcher never ran.
    assert _failed(report) == [JOBS, COMMAND]
    details = {c.name: c.detail for c in report.checks}
    assert "unexpected Python command" in details[COMMAND]
    assert "no execution launched it" in details[JOBS]


def test_the_launcher_before_freeze_c_s_checker_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    job = next(j for j in fake.jobs_list if j["name"].startswith("merge"))
    merge = f"{checks.shape.LAUNCH} --dry-run --merge /home/runner/work/_temp/parts"
    fake.logs[job["id"]] = _log([checks.shape.INSTALL, merge, checks.shape.CHECKER])
    assert _failed(_check(fake, tmp_path)) == [COMMAND]


def test_another_runner_image_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    _replace_in_log(fake, _part_job(fake), "Image: ubuntu-26.04", "Image: ubuntu-24.04")
    assert _failed(_check(fake, tmp_path)) == [COMMAND]


def test_another_workflow_or_a_commit_off_main_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    fake.run_meta["path"] = ".github/workflows/other.yml"
    assert _failed(_check(fake, tmp_path)) == [IDENTITY]
    fake = FakeRun()
    fake.on_main_value = False
    assert _failed(_check(fake, tmp_path)) == [IDENTITY]
    fake = FakeRun()
    fake.run_meta["display_title"] = "confirm attempt " + NONCE
    assert _failed(_check(fake, tmp_path)) == [IDENTITY]


def test_a_workflow_other_than_the_rehearsed_one_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    report = checks.check_run(
        fake, RUN, checks.Expect("dry-run", workflow_sha256="0" * 64), tmp_path
    )
    assert _failed(report) == [WORKFLOW]
    fake = FakeRun()
    fake.files[checks.WORKFLOW] = fake.files[checks.WORKFLOW].replace(
        b"ubuntu-26.04", b"ubuntu-latest", 1
    )
    assert _failed(_check(fake, tmp_path)) == [WORKFLOW]


def test_freeze_c_sums_other_than_the_anchored_ones_fail(tmp_path: Path) -> None:
    fake = FakeRun()
    fake.files["docs/truth/sealed/SHA256SUMS-C"] += b"0" * 64 + b"  extra.py\n"
    assert WORKFLOW in _failed(_check(fake, tmp_path))


def test_a_part_whose_bytes_are_not_in_the_results_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    name = "part-W-L-4of10.json"
    artifact = _artifact_of(fake, name)
    altered = fake.parts[name].replace(b'"seed":1', b'"seed":2')
    fake.zips[artifact["id"]] = _zip({name: altered})
    artifact["digest"] = "sha256:" + hashlib.sha256(fake.zips[artifact["id"]]).hexdigest()
    assert _failed(_check(fake, tmp_path)) == [PARTS]


def test_a_zip_other_than_github_s_record_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    artifact = _artifact_of(fake, "part-W-d1-S3-9of10.json")
    artifact["digest"] = "sha256:" + "0" * 64
    failed = _failed(_check(fake, tmp_path))
    assert ARTIFACTS in failed


def test_a_part_without_a_verifying_attestation_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    fake.unattested.add("part-W-S2-0of10.json")
    assert _failed(_check(fake, tmp_path)) == [ATTEST]


@pytest.mark.parametrize("plant", ["forged", "split"])
def test_a_bundle_that_is_not_the_subject_s_own_one_fails(plant: str, tmp_path: Path) -> None:
    fake = FakeRun()
    getattr(fake, plant).add("part-W-d1-L-5of10.json")
    report = _check(fake, tmp_path)
    assert _failed(report) == [ATTEST]
    assert "part-W-d1-L-5of10.json" in next(c.detail for c in report.checks if not c.ok)


def test_a_trusted_root_other_than_the_signing_one_fails_every_subject(tmp_path: Path) -> None:
    fake = FakeRun()
    fake.root = b'{"trusted":"elsewhere"}\n'
    report = _check(fake, tmp_path)
    assert _failed(report) == [ATTEST]
    assert all(result is None for result in report.attestations.values())


def test_an_attestation_naming_another_repository_fails(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    fake.repo_ids[f"{NONCE}-W.json"] = "999"
    assert _failed(_check(fake, tmp_path)) == [ATTEST]


@pytest.mark.parametrize(
    "change",
    [
        {"environment.launched_frozen": False},
        {"environment.imports": "0" * 64},
        {"environment.numpy": "2.4.6"},
        {"environment.python": "3.11.17"},
        {"environment.github.GITHUB_RUN_ID": "1"},
    ],
)
def test_a_part_with_another_launch_record_fails(change: dict[str, Any], tmp_path: Path) -> None:
    fake = FakeRun()
    name = "part-W-S1-2of10.json"
    part = json.loads(fake.parts[name])
    for key, value in change.items():
        target = part
        *path, last = key.split(".")
        for step in path:
            target = target[step]
        target[last] = value
    data = (json.dumps(part, sort_keys=True, separators=(",", ":")) + "\n").encode()
    artifact = _artifact_of(fake, name)
    fake.zips[artifact["id"]] = _zip({name: data})
    artifact["digest"] = "sha256:" + hashlib.sha256(fake.zips[artifact["id"]]).hexdigest()
    # Its digest is no longer the results' either; the launch record must be named on its own.
    report = _check(fake, tmp_path)
    detail = next(c.detail for c in report.checks if c.name == PARTS)
    assert PARTS in _failed(report)
    assert next(iter(change)).rsplit(".", 1)[-1].replace("GITHUB_RUN_ID", "run") in detail


def test_a_re_run_after_an_upload_fails_and_one_before_it_passes(tmp_path: Path) -> None:
    fake = FakeRun()
    job = _part_job(fake)
    earlier = copy.deepcopy(job) | {
        "id": 7,
        "run_attempt": 1,
        "conclusion": "failure",
        "started_at": EARLY,
    }
    fake.logs[7] = fake.logs[job["id"]]
    job["run_attempt"] = 2
    fake.run_meta["run_attempt"] = 2
    fake.jobs_list.append(earlier)
    assert _failed(_check(fake, tmp_path)) == [JOBS]  # its upload step had succeeded
    earlier["steps"] = [{"name": UPLOAD, "conclusion": "skipped"}]
    assert _check(fake, tmp_path).ok


def _moment(job_id: int) -> str:
    """A start time unique to a job, after T; an earlier attempt starts before it (EARLY)."""
    return f"2026-12-11T05:{job_id // 60 % 60:02d}:{job_id % 60:02d}Z"


EARLY = "2026-12-11T04:31:00Z"


def _skipped(job_id: int, name: str, attempt: int) -> dict[str, Any]:
    return {
        "id": job_id,
        "name": name,
        "run_attempt": attempt,
        "status": "completed",
        "conclusion": "skipped",
        "steps": [],
    }


MERGE = "merge - both worlds, through the launcher"
UNEXPANDED = "part ${{ matrix.world }} ${{ matrix.cell }} ${{ matrix.slice }}/10"


def _later(fake: FakeRun, job: dict[str, Any]) -> None:
    job["run_attempt"] = 2
    fake.run_meta["run_attempt"] = 2


def test_a_faithful_re_run_of_a_failed_part_passes(tmp_path: Path) -> None:
    # Attempt 1: one part failed before its upload, so the merge was skipped. Attempt 2 re-ran
    # the failed jobs (gh run rerun <id> --failed): the part and the merge.
    fake = FakeRun("attempt", NONCE)
    part = _part_job(fake)
    failed = copy.deepcopy(part) | {
        "id": 7,
        "run_attempt": 1,
        "conclusion": "failure",
        "started_at": EARLY,
    }
    failed["steps"] = [{"name": UPLOAD, "conclusion": "skipped"}]
    fake.logs[7] = fake.logs[part["id"]]
    fake.jobs_list += [failed, _skipped(8, MERGE, 1)]
    _later(fake, part)
    _later(fake, next(j for j in fake.jobs_list if j["name"] == MERGE and j["steps"]))
    report = _check(fake, tmp_path)
    assert report.ok, _failed(report)


def test_a_faithful_re_run_of_a_failed_plan_job_passes(tmp_path: Path) -> None:
    # Attempt 1: the plan job failed before the round (a relay was down), so the part matrix,
    # never expanded, and the merge were skipped. Attempt 2 re-ran the failed jobs.
    fake = FakeRun("attempt", NONCE)
    plan_job = fake.jobs_list[0]
    failed = copy.deepcopy(plan_job) | {
        "id": 7,
        "run_attempt": 1,
        "conclusion": "failure",
        "started_at": EARLY,
    }
    failed["steps"] = [
        {"name": "Run python -I -u scripts/confirm/launch.py", "conclusion": "failure"}
    ]
    fake.logs[7] = fake.logs[plan_job["id"]]
    fake.jobs_list += [failed, _skipped(8, UNEXPANDED, 1), _skipped(9, MERGE, 1)]
    for job in fake.jobs_list:
        if job["id"] not in (7, 8, 9):
            _later(fake, job)
    report = _check(fake, tmp_path)
    assert report.ok, _failed(report)


def test_a_cancelled_run_re_run_passes_and_a_queued_job_left_cancelled_fails(
    tmp_path: Path,
) -> None:
    # Attempt 1 was cancelled: one part was killed mid-run (before its upload), another was
    # still queued, and so was the merge. Attempt 2 re-ran the failed jobs.
    fake = FakeRun("attempt", NONCE)
    killed, queued = _part_job(fake), _part_job(fake, "part W-d1 N 1/10")
    first = copy.deepcopy(killed) | {
        "id": 7,
        "run_attempt": 1,
        "conclusion": "cancelled",
        "started_at": EARLY,
    }
    first["steps"] = [{"name": UPLOAD, "conclusion": "skipped"}]
    fake.logs[7] = fake.logs[killed["id"]]
    never = {**_skipped(8, queued["name"], 1), "conclusion": "cancelled"}
    fake.jobs_list += [first, never, {**_skipped(9, MERGE, 1), "conclusion": "cancelled"}]
    for job in (killed, queued, next(j for j in fake.jobs_list if j["name"] == MERGE)):
        _later(fake, job)
    report = _check(fake, tmp_path)
    assert report.ok, _failed(report)
    # The same queued part never re-run: the run is incomplete.
    fake.jobs_list.remove(queued)
    never["run_attempt"] = 2
    assert JOBS in _failed(_check(fake, tmp_path))


def test_github_s_copies_of_carried_jobs_are_one_execution(tmp_path: Path) -> None:
    # As GitHub lists a re-run (measured on run 47030019669): attempt 2 lists every job that
    # had succeeded again, with a new id but the same start time and the same log.
    fake = FakeRun("attempt", NONCE)
    part = _part_job(fake)
    merge = next(j for j in fake.jobs_list if j["name"] == MERGE)
    failed = copy.deepcopy(part) | {
        "id": 7,
        "run_attempt": 1,
        "conclusion": "failure",
        "started_at": EARLY,
    }
    failed["steps"] = [{"name": UPLOAD, "conclusion": "skipped"}]
    fake.logs[7] = fake.logs[part["id"]]
    copies = []
    for job in fake.jobs_list:
        if job is part or job is merge:
            continue
        twin = copy.deepcopy(job) | {"id": job["id"] + 50000, "run_attempt": 2}
        fake.logs[twin["id"]] = fake.logs[job["id"]]
        copies.append(twin)
    fake.jobs_list += [failed, _skipped(8, MERGE, 1), *copies]
    _later(fake, part)
    _later(fake, merge)
    report = _check(fake, tmp_path)
    assert report.ok, _failed(report)
    launches = next(c.detail for c in report.checks if c.name == COMMAND)
    assert launches.startswith("103 launcher commands")  # each execution once
    # A second execution of a part that had succeeded starts later: it still fails.
    copies[5]["started_at"] = "2026-12-11T06:00:00Z"
    assert JOBS in _failed(_check(fake, tmp_path))


def test_github_s_ghost_records_beside_the_one_that_ran_pass_and_alone_fail(
    tmp_path: Path,
) -> None:
    # As GitHub listed run 47030019669: beside the re-run part that succeeded, two records of
    # the same job, still "queued" in the completed run, with steps listed and no log.
    fake = FakeRun("attempt", NONCE)
    part = _part_job(fake)
    ghosts = [
        copy.deepcopy(part) | {"id": 70 + i, "status": "queued", "conclusion": None}
        for i in range(2)
    ]
    fake.jobs_list += ghosts  # no log for them, as GitHub has none
    report = _check(fake, tmp_path)
    assert report.ok, _failed(report)
    # Without the record that ran, the ghosts alone are an incomplete run.
    fake.jobs_list.remove(part)
    assert JOBS in _failed(_check(fake, tmp_path))


def test_a_job_skipped_in_the_run_s_last_attempt_fails(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    merge = next(j for j in fake.jobs_list if j["name"] == MERGE)
    merge.update(conclusion="skipped", steps=[])
    assert JOBS in _failed(_check(fake, tmp_path))


@pytest.mark.parametrize("job_name", ["part W-d1 S2 6/10", MERGE])
def test_a_launch_without_its_guard_before_it_fails(job_name: str, tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    job = next(j for j in fake.jobs_list if j["name"] == job_name)
    _replace_in_log(fake, job, "plan.py held", "plan.py held-not")
    report = _check(fake, tmp_path)
    assert _failed(report) == [COMMAND]
    assert "guard against a second read" in next(c.detail for c in report.checks if not c.ok)


def _no_op(fake: FakeRun, job: dict[str, Any], job_id: int, attempt: int) -> dict[str, Any]:
    """An execution of ``job`` that found its artifact held: its guard ran and nothing after it,
    as the log and the steps GitHub lists show."""
    kind, world, cell, index = checks.job_kind(job["name"])
    commands = [checks.shape.INSTALL, checks.shape.CHECKER]
    if kind == "plan":
        commands += [
            'python -I .github/confirm/plan.py >> "$GITHUB_OUTPUT"',
            checks.shape.COMMANDS["plan"],
        ]
    commands.append(checks.guard_line(kind, world, cell, index))
    fake.logs[job_id] = _log(commands)
    return copy.deepcopy(job) | {
        "id": job_id,
        "run_attempt": attempt,
        "started_at": f"2026-12-11T07:{job_id // 60 % 60:02d}:{job_id % 60:02d}Z",
        "steps": [{"name": UPLOAD, "conclusion": "skipped"}],
    }


def test_a_whole_run_re_run_after_it_completed_launches_nothing_and_passes(
    tmp_path: Path,
) -> None:
    # `gh run rerun <id>` on a complete run: every job runs again and finds its artifact held.
    fake = FakeRun("attempt", NONCE)
    first = list(fake.jobs_list)
    fake.jobs_list += [_no_op(fake, job, job["id"] + 50000, 2) for job in first]
    fake.run_meta["run_attempt"] = 2
    report = _check(fake, tmp_path)
    assert report.ok, [(c.name, c.detail) for c in report.checks if not c.ok]
    detail = next(c.detail for c in report.checks if c.name == JOBS)
    assert detail.endswith("102 re-run execution(s), 101 of them launching nothing")
    # A part that launched again in the re-run read the round a second time.
    again = next(j for j in fake.jobs_list if j["name"] == "part W-d1 L 8/10" and j["id"] > 50000)
    fake.logs[again["id"]] = fake.logs[_part_job(fake, "part W-d1 L 8/10")["id"]]
    assert _failed(_check(fake, tmp_path)) == [JOBS]


def test_a_job_that_failed_after_its_upload_is_re_run_as_a_no_op(tmp_path: Path) -> None:
    # Attempt 1: a part uploaded, then its job failed (a post step), so the merge was skipped.
    # Attempt 2, `--failed`: the part finds its artifact held and launches nothing; the merge runs.
    fake = FakeRun("attempt", NONCE)
    part = _part_job(fake)
    merge = next(j for j in fake.jobs_list if j["name"] == MERGE)
    part["conclusion"] = "failure"
    fake.jobs_list += [_no_op(fake, part, 7, 2) | {"conclusion": "success"}, _skipped(8, MERGE, 1)]
    _later(fake, merge)
    report = _check(fake, tmp_path)
    assert report.ok, [(c.name, c.detail) for c in report.checks if not c.ok]
    # Had it launched again, it would have read the round twice.
    fake.logs[7] = fake.logs[part["id"]]
    assert _failed(_check(fake, tmp_path)) == [JOBS]


def test_a_part_no_execution_launched_fails(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    part = _part_job(fake)
    fake.jobs_list[fake.jobs_list.index(part)] = _no_op(fake, part, part["id"], 1)
    report = _check(fake, tmp_path)
    assert _failed(report) == [JOBS]
    assert "no execution launched it" in next(c.detail for c in report.checks if not c.ok)


def test_an_execution_that_launched_succeeded_and_did_not_upload_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    _part_job(fake, "part W S3 2/10")["steps"] = [{"name": UPLOAD, "conclusion": "skipped"}]
    assert _failed(_check(fake, tmp_path)) == [JOBS]


def test_a_succeeded_execution_without_its_guard_fails(tmp_path: Path) -> None:
    # Every execution that succeeded ran its guard; here the plan job's, in the whole run's re-run.
    fake = FakeRun("attempt", NONCE)
    first = list(fake.jobs_list)
    fake.jobs_list += [_no_op(fake, job, job["id"] + 50000, 2) for job in first]
    fake.run_meta["run_attempt"] = 2
    plan_again = next(j for j in fake.jobs_list if j["id"] == first[0]["id"] + 50000)
    _replace_in_log(fake, plan_again, "plan.py held", "plan.py hold")
    report = _check(fake, tmp_path)
    assert _failed(report) == [COMMAND]
    assert "shows no guard" in next(c.detail for c in report.checks if not c.ok)


def test_an_execution_that_launched_nothing_may_run_on_another_image(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    first = list(fake.jobs_list)
    fake.jobs_list += [_no_op(fake, job, job["id"] + 50000, 2) for job in first]
    fake.run_meta["run_attempt"] = 2
    idle = next(j for j in fake.jobs_list if j["name"] == "part W N 0/10" and j["id"] > 50000)
    _replace_in_log(fake, idle, "Image: ubuntu-26.04", "Image: ubuntu-28.04")
    assert _check(fake, tmp_path).ok
    plan_again = next(j for j in fake.jobs_list if j["id"] == first[0]["id"] + 50000)
    _replace_in_log(fake, plan_again, "Image: ubuntu-26.04", "Image: ubuntu-28.04")
    assert _failed(_check(fake, tmp_path)) == [COMMAND]  # the preflight ran there


@pytest.mark.parametrize("path", sorted(checks.HELPER_SHA256))
def test_a_helper_other_than_the_pinned_one_fails(path: str, tmp_path: Path) -> None:
    fake = FakeRun()
    fake.files[path] += b"# changed\n"
    report = _check(fake, tmp_path)
    assert _failed(report) == [WORKFLOW]
    assert path in next(c.detail for c in report.checks if not c.ok)


def test_the_pinned_helpers_are_the_tree_s() -> None:
    for path, digest in checks.HELPER_SHA256.items():
        assert checks.lf_sha256((ROOT / path).read_bytes()) == digest, path


def test_an_artifact_listed_twice_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    fake.artifacts_list.append(dict(_artifact_of(fake, "part-W-L-4of10.json")))
    report = _check(fake, tmp_path)
    assert ARTIFACTS in _failed(report)
    assert "more than once" in next(c.detail for c in report.checks if c.name == ARTIFACTS)


@pytest.mark.parametrize(
    "extra",
    [[], ["--workflow-sha256", "0" * 64], ["--archive", "somewhere"]],
)
def test_an_attempt_is_checked_only_against_the_rehearsed_workflow_and_archived(
    extra: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.check_run import __main__ as cli

    argv = ["check_run", "--run", "1", "--mode", "attempt", "--nonce", NONCE, "--repo", "o/r"]
    monkeypatch.setattr(sys, "argv", argv + extra)
    with pytest.raises(SystemExit, match="rehearsed workflow"):
        cli.main()


def test_a_second_run_of_the_nonce_that_started_parts_fails(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    fake.other_runs.append({"id": 77, "display_title": f"confirm attempt {NONCE}"})
    fake.other_jobs[77] = [
        {"name": "part W N 0/10", "status": "completed", "conclusion": "skipped"}
    ]
    assert _check(fake, tmp_path).ok  # refused before the round: it blocks nothing
    fake.other_jobs[77] = [
        {"name": "part W N 0/10", "status": "completed", "conclusion": "failure"}
    ]
    assert _failed(_check(fake, tmp_path)) == [NONCE_CHECK]


def test_archive_only_gathers_a_run_whose_jobs_did_not_all_start(tmp_path: Path) -> None:
    # As GitHub lists a cancelled run: a job cancelled while queued has no steps, and its log
    # answers 404 (measured on run 46932691411). The fake has no log for it either.
    fake = FakeRun()
    fake.jobs_list.append({**_skipped(9999, "part W N 0/10", 1), "conclusion": "cancelled"})
    report = checks.gather_only(fake, RUN)
    assert report.ok, [c.detail for c in report.checks]
    assert 9999 not in report.logs
    written = archive.write(report, tmp_path / "archive")
    assert any(p.name == "jobs.json" for p in written)


def test_the_archive_keeps_what_github_deletes(tmp_path: Path) -> None:
    fake = FakeRun("attempt", NONCE)
    report = _check(fake, tmp_path / "scratch")
    folder = tmp_path / "archive"
    written = {p.relative_to(folder).as_posix() for p in archive.write(report, folder)}
    assert {
        "report.json",
        "run.json",
        "jobs.json",
        "artifacts.json",
        "workflow.yml",
        "trusted_root.jsonl",
        "attestations.json",
    } <= written
    assert sum(1 for p in written if p.startswith("logs/")) == len(fake.jobs_list)
    assert sum(1 for p in written if p.startswith("parts/")) == 100
    assert (
        sum(1 for p in written if p.startswith("attestations/")) == 103
    )  # 100 parts, 2 results, the rehearsal
    # Who dispatched is kept as a fact about rights; no account's login is written as a person.
    run = json.loads((folder / "run.json").read_bytes())
    assert (run["actor_is_owner"], run["triggering_actor_is_owner"]) == (True, False)
    assert not {"actor", "triggering_actor"} & set(run)
    assert b"someone-else" not in b"".join((folder / rel).read_bytes() for rel in written)
    # The archive keeps the very bundles and root the checks verified, and nothing else.
    for name, data in report.bundles.items():
        assert (folder / "attestations" / f"{name}.jsonl").read_bytes() == data == _bundle(name)
    assert (folder / "trusted_root.jsonl").read_bytes() == ROOT_BYTES
    again = tmp_path / "again"
    archive.write(report, again)
    for rel in written:
        assert (folder / rel).read_bytes() == (again / rel).read_bytes(), rel


def test_a_skipped_part_outside_a_rehearsal_fails(tmp_path: Path) -> None:
    fake = FakeRun()
    _part_job(fake)["conclusion"] = "skipped"
    assert JOBS in _failed(_check(fake, tmp_path))


# One record GitHub cannot serve (truth session 7, F-67). On 2026-12-07 one artifact of run
# 47155482777 answered HTTP 500 ("Failed to generate URL to download artifact") to every download,
# and the whole check, its archive included, ended on it.

UNSERVED = "gh api x: gh: Failed to generate URL to download artifact (HTTP 500)"


def _unserved(fake: FakeRun, method: str, bad: int) -> None:
    """Make ``fake`` answer one record as GitHub did: an error, after the source's retries."""
    original = getattr(fake, method)

    def answer(key: int) -> Any:
        if key == bad:
            raise RuntimeError(UNSERVED)
        return original(key)

    setattr(fake, method, answer)


def test_an_artifact_github_cannot_serve_fails_its_check_and_the_rest_is_kept(
    tmp_path: Path,
) -> None:
    fake = FakeRun("attempt", NONCE)
    _unserved(fake, "artifact_zip", int(_artifact_of(fake, "part-W-d1-N-9of10.json")["id"]))
    report = _check(fake, tmp_path / "scratch")
    failed = {c.name: c.detail for c in report.checks if not c.ok}
    assert ARTIFACTS in failed
    assert "part-W-d1-N-9: its zip could not be downloaded" in failed[ARTIFACTS]
    assert set(failed) <= {ARTIFACTS, PARTS}
    assert len(report.zips) == 101
    written = {p.name for p in archive.write(report, tmp_path / "archive")}
    assert {"report.json", "jobs.json", "artifacts.json"} <= written


def test_a_log_github_cannot_serve_is_named_never_read_as_launching_nothing(
    tmp_path: Path,
) -> None:
    fake = FakeRun("attempt", NONCE)
    job = _part_job(fake)
    _unserved(fake, "log", int(job["id"]))
    report = _check(fake, tmp_path / "scratch")
    assert int(job["id"]) in report.unread_logs
    failed = {c.name: c.detail for c in report.checks if not c.ok}
    assert set(failed) == {JOBS, COMMAND}
    assert "whether it launched is unknown" in failed[JOBS]
    # Unknown is not "not launched": the job's only execution must not also read as unlaunched.
    assert "no execution launched it" not in failed[JOBS]
    assert "its log could not be read" in failed[COMMAND]
    written = {p.name for p in archive.write(report, tmp_path / "archive")}
    assert "report.json" in written


def test_archive_only_names_what_github_cannot_serve_and_keeps_the_rest(tmp_path: Path) -> None:
    fake = FakeRun()
    _unserved(fake, "artifact_zip", int(fake.artifacts_list[0]["id"]))
    _unserved(fake, "log", int(_part_job(fake)["id"]))
    report = checks.gather_only(fake, RUN)
    assert not report.ok
    detail = report.checks[0].detail
    assert "could not be downloaded" in detail and "could not be read" in detail
    assert len(report.zips) == len(fake.artifacts_list) - 1
    written = {p.name for p in archive.write(report, tmp_path / "archive")}
    assert "report.json" in written
