"""The run's archive: what GitHub deletes after at most 90 days, kept in the repository instead.

Layout under the archive folder, every file written deterministically (canonical JSON, gzip with
no timestamp, LF):

- ``report.json``: every check's verdict;
- ``run.json``, ``jobs.json`` (every attempt, with its steps), ``artifacts.json``;
- ``workflow.yml``: the workflow file at the run's commit, as git stores it;
- ``logs/<job id>.txt.gz``: every job's log;
- ``parts/<part>.json.gz``: every part, as the run uploaded it;
- ``results/``: the results artifact's files; ``rehearsal.json``: the preflight's report;
- ``attestations/<subject>.jsonl``: each subject's Sigstore bundle, the one the checks verified;
  ``attestations.json``: each verification's result; ``trusted_root.jsonl``: the trusted root
  they were verified against.

So the run can be re-checked offline: each part's and results file's sha256 against the results,
each command against its log, and each attestation with ``gh attestation verify <file> --bundle
<bundle> --custom-trusted-root trusted_root.jsonl``.
"""

from __future__ import annotations

import gzip
import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.check_run.checks import Report

RUN_FIELDS = (
    "id", "name", "display_title", "path", "event", "head_branch", "head_sha", "status",
    "conclusion", "run_attempt", "run_number", "workflow_id", "created_at", "run_started_at",
    "updated_at", "html_url",
)  # fmt: skip
JOB_FIELDS = (
    "id", "name", "run_attempt", "status", "conclusion", "started_at", "completed_at",
    "runner_name", "runner_group_name", "labels", "head_sha", "workflow_name",
)  # fmt: skip
STEP_FIELDS = ("number", "name", "status", "conclusion", "started_at", "completed_at")
ARTIFACT_FIELDS = ("id", "name", "size_in_bytes", "digest", "created_at", "expires_at", "expired")


def canonical(document: Any) -> bytes:
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _pick(record: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: record.get(key) for key in keys}


def run_record(run: dict[str, Any]) -> dict[str, Any]:
    out = _pick(run, RUN_FIELDS)
    repository = run.get("repository") or {}
    out["repository"] = {"id": repository.get("id"), "full_name": repository.get("full_name")}
    # Who dispatched the run, as a fact about rights: whether it was the repository's owner. No
    # account's login is written as a person; the repository's own path is its identity.
    owner = (repository.get("owner") or {}).get("id")
    for role in ("actor", "triggering_actor"):
        person = (run.get(role) or {}).get("id")
        out[f"{role}_is_owner"] = person is not None and person == owner
    return out


def jobs_record(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for job in sorted(jobs, key=lambda j: (str(j.get("name")), int(j.get("run_attempt") or 1))):
        record = _pick(job, JOB_FIELDS)
        record["steps"] = [_pick(step, STEP_FIELDS) for step in job.get("steps") or []]
        out.append(record)
    return out


def write(report: Report, folder: Path) -> list[Path]:
    """Write the archive of ``report`` under ``folder``; return the files written. It reads
    nothing but the report, so every bundle it writes is the one the checks verified."""
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def put(rel: str, data: bytes) -> None:
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(path)

    put("report.json", canonical(report.summary()))
    put("run.json", canonical(run_record(report.run)))
    put("jobs.json", canonical(jobs_record(report.jobs)))
    put(
        "artifacts.json",
        canonical(
            sorted(
                (_pick(a, ARTIFACT_FIELDS) for a in report.artifacts), key=lambda a: str(a["name"])
            )
        ),
    )
    if report.workflow_text is not None:
        put("workflow.yml", report.workflow_text)
    for job_id, text in sorted(report.logs.items()):
        put(f"logs/{job_id}.txt.gz", gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0))
    for name, data in sorted(report.parts.items()):
        put(f"parts/{name}.gz", gzip.compress(data, compresslevel=9, mtime=0))
    for name, data in sorted(report.results.items()):
        put(f"results/{name}", data)
    if report.rehearsal is not None:
        put("rehearsal.json", report.rehearsal)
    if report.attestations:
        put("attestations.json", canonical(report.attestations))
    for name, bundle in sorted(report.bundles.items()):
        put(f"attestations/{name}.jsonl", bundle)
    if report.trusted_root is not None:
        put("trusted_root.jsonl", report.trusted_root)
    return written
