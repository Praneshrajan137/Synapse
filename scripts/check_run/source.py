"""Where the run checker reads a run from: GitHub's API through ``gh``, and git for files.

:class:`Source` is the interface the checks use; :class:`GhSource` implements it with the GitHub
CLI and the local repository. ``tests/check_run`` gives the checks a fake one, so every check can
be shown failing on a planted mismatch without the network. A token is needed even to read a public
repository's logs; ``gh`` supplies the one it is signed in with, or ``GH_TOKEN``.

Every ``gh`` read is tried again after a failure that says nothing about the run (:func:`_gh`), so
one server error among a check's few hundred reads no longer ends the check.
"""

from __future__ import annotations

import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Final, Protocol

ROOT = Path(__file__).resolve().parents[2]

#: How many times in all a ``gh`` read is tried before its failure is reported.
TRIES: Final = 6
#: A failure that says nothing about the run: a server error or a rate limit from GitHub (HTTP 5xx
#: or 429), or a connection that failed. A read that fails so is tried again. Any other failure is
#: an answer and is returned at once: GitHub answers 404 for the log of a job that never started.
TRANSIENT: Final = re.compile(
    r"HTTP (?:5\d\d|429)\b|timeout|timed out|deadline exceeded|connection (?:reset|refused)"
    r"|forcibly closed|unexpected EOF|no such host",
    re.IGNORECASE,
)


class Source(Protocol):
    repo: str

    def run(self, run_id: int) -> dict[str, Any]: ...

    def jobs(self, run_id: int) -> list[dict[str, Any]]: ...

    def log(self, job_id: int) -> str: ...

    def artifacts(self, run_id: int) -> list[dict[str, Any]]: ...

    def artifact_zip(self, artifact_id: int) -> bytes: ...

    def workflow_runs(self, workflow: str) -> list[dict[str, Any]]: ...

    def file_at(self, sha: str, path: str) -> bytes | None: ...

    def on_main(self, sha: str) -> bool: ...

    def verify_attestation(
        self, path: Path, workflow: str, sha: str, bundle: Path, trusted_root: Path
    ) -> dict[str, Any] | None: ...

    def download_attestations(self, path: Path, into: Path) -> list[Path]: ...

    def trusted_root(self) -> bytes: ...


def _run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, capture_output=True, check=False, cwd=cwd)


def _full_jitter_delay(attempt: int, base: float = 2.0, cap: float = 60.0) -> float:
    """ADR-016's Full Jitter, ``random(0, min(cap, base * 2**attempt))``, the formula of
    ``synapse_common.retry.full_jitter_delay``. It is written out here because the run checker uses
    the standard library only, so that a stranger's checkout runs it with nothing installed."""
    return random.uniform(0, min(cap, base * 2**attempt))  # noqa: S311


def _gh(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[bytes]:
    """``gh`` with ``args``, tried again after a transient failure (:data:`TRANSIENT`), up to
    :data:`TRIES` times in all, with Full Jitter between tries; the last try's result is returned.
    Without this, one server error ended a whole check: GitHub answered HTTP 503 for one of a dry
    run's 101 artifacts on 2026-12-03, nine minutes into its check."""
    done = _run(args, cwd)
    for attempt in range(TRIES - 1):
        reason = done.stderr.decode(errors="replace").strip()
        if done.returncode == 0 or not TRANSIENT.search(reason):
            break
        print(f"{' '.join(args)}: {reason}; try {attempt + 2} of {TRIES}", file=sys.stderr)
        time.sleep(_full_jitter_delay(attempt))
        done = _run(args, cwd)
    return done


class GhSource:
    """GitHub's API through the GitHub CLI, and the local repository through git."""

    def __init__(self, repo: str, root: Path = ROOT) -> None:
        self.repo = repo
        self.root = root

    def _api(self, path: str) -> bytes:
        done = _gh(["gh", "api", "-H", "X-GitHub-Api-Version: 2022-11-28", path])
        if done.returncode != 0:
            raise RuntimeError(f"gh api {path}: {done.stderr.decode(errors='replace').strip()}")
        return done.stdout

    def _paged(self, path: str, key: str) -> list[dict[str, Any]]:
        done = _gh(["gh", "api", "--paginate", path, "--jq", f".{key}[]"])
        if done.returncode != 0:
            raise RuntimeError(f"gh api {path}: {done.stderr.decode(errors='replace').strip()}")
        return [json.loads(line) for line in done.stdout.decode("utf-8").splitlines() if line]

    def run(self, run_id: int) -> dict[str, Any]:
        out: dict[str, Any] = json.loads(self._api(f"repos/{self.repo}/actions/runs/{run_id}"))
        return out

    def jobs(self, run_id: int) -> list[dict[str, Any]]:
        return self._paged(
            f"repos/{self.repo}/actions/runs/{run_id}/jobs?filter=all&per_page=100", "jobs"
        )

    def log(self, job_id: int) -> str:
        return self._api(f"repos/{self.repo}/actions/jobs/{job_id}/logs").decode(
            "utf-8", errors="replace"
        )

    def artifacts(self, run_id: int) -> list[dict[str, Any]]:
        return self._paged(
            f"repos/{self.repo}/actions/runs/{run_id}/artifacts?per_page=100", "artifacts"
        )

    def artifact_zip(self, artifact_id: int) -> bytes:
        return self._api(f"repos/{self.repo}/actions/artifacts/{artifact_id}/zip")

    def workflow_runs(self, workflow: str) -> list[dict[str, Any]]:
        return self._paged(
            f"repos/{self.repo}/actions/workflows/{workflow}/runs?per_page=100", "workflow_runs"
        )

    def file_at(self, sha: str, path: str) -> bytes | None:
        done = _run(["git", "show", f"{sha}:{path}"], cwd=self.root)
        return done.stdout.replace(b"\r\n", b"\n") if done.returncode == 0 else None

    def on_main(self, sha: str) -> bool:
        _run(["git", "fetch", "--quiet", "origin", "main"], cwd=self.root)
        return (
            _run(
                ["git", "merge-base", "--is-ancestor", sha, "origin/main"], cwd=self.root
            ).returncode
            == 0
        )

    def verify_attestation(
        self, path: Path, workflow: str, sha: str, bundle: Path, trusted_root: Path
    ) -> dict[str, Any] | None:
        """``gh attestation verify``'s first result for ``path``, from ``bundle`` against
        ``trusted_root`` alone, with no network, or None when it does not verify. What is
        verified is then exactly what is archived, and anyone can repeat it from the archive."""
        done = _run(
            [
                "gh", "attestation", "verify", str(path), "-R", self.repo,
                "--bundle", str(bundle), "--custom-trusted-root", str(trusted_root),
                "--signer-workflow", f"{self.repo}/{workflow}",
                "--source-ref", "refs/heads/main", "--source-digest", sha,
                "--deny-self-hosted-runners", "--format", "json",
            ]
        )  # fmt: skip
        if done.returncode != 0:
            return None
        results = json.loads(done.stdout.decode("utf-8"))
        return dict(results[0]) if results else None

    def download_attestations(self, path: Path, into: Path) -> list[Path]:
        into.mkdir(parents=True, exist_ok=True)
        before = set(into.iterdir())
        done = _gh(["gh", "attestation", "download", str(path), "-R", self.repo], cwd=into)
        if done.returncode != 0:
            reason = done.stderr.decode(errors="replace").strip()
            raise RuntimeError(f"gh attestation download {path.name}: {reason}")
        return sorted(set(into.iterdir()) - before)

    def trusted_root(self) -> bytes:
        done = _gh(["gh", "attestation", "trusted-root"])
        if done.returncode != 0:
            raise RuntimeError(
                f"gh attestation trusted-root: {done.stderr.decode(errors='replace').strip()}"
            )
        return done.stdout
