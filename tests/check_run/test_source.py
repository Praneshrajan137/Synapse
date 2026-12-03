"""The run checker's reads of GitHub: a failure that says nothing about the run is tried again, with
Full Jitter between tries (ADR-016), and any other failure is an answer, returned at once.

Measured on 2026-12-03: GitHub answered HTTP 503 for one of a dry run's 101 artifacts, nine minutes
into its check, and the whole check ended with no archive. ``gh`` is never run here: ``_run`` is
replaced by a stand-in that answers as ``gh`` does, and ``time.sleep`` records the delays.
"""

from __future__ import annotations

import contextlib
import json
import re
import subprocess
from typing import TYPE_CHECKING

import pytest

from scripts.check_run import source

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


class Gh:
    """A stand-in for ``gh``: each call takes the next answer; the last one repeats."""

    def __init__(self, *answers: tuple[int, str]) -> None:
        self.answers = list(answers)
        self.calls: list[list[str]] = []

    def __call__(
        self, args: list[str], cwd: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append(args)
        code, said = self.answers[min(len(self.calls), len(self.answers)) - 1]
        out = b"payload" if code == 0 else b""
        return subprocess.CompletedProcess(args, code, out, said.encode())


@pytest.fixture
def slept(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    delays: list[float] = []
    monkeypatch.setattr("scripts.check_run.source.time.sleep", delays.append)
    return delays


def test_a_server_error_is_tried_again_until_the_read_succeeds(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    gh = Gh((1, "gh: HTTP 503"), (1, "gh: Bad Gateway (HTTP 502)"), (0, ""))
    monkeypatch.setattr(source, "_run", gh)
    done = source._gh(["gh", "api", "repos/o/r/actions/artifacts/1/zip"])
    assert done.returncode == 0 and done.stdout == b"payload"
    assert len(gh.calls) == 3
    assert len(slept) == 2
    assert 0 <= slept[0] <= 2 and 0 <= slept[1] <= 4


@pytest.mark.parametrize(
    "said", ["gh: Not Found (HTTP 404)", "gh: HTTP 410", "gh: Forbidden (HTTP 403)", "no such run"]
)
def test_an_answer_is_returned_at_once(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], said: str
) -> None:
    gh = Gh((1, said), (0, ""))
    monkeypatch.setattr(source, "_run", gh)
    done = source._gh(["gh", "api", "repos/o/r/actions/jobs/1/logs"])
    assert done.returncode == 1
    assert len(gh.calls) == 1
    assert slept == []


def test_a_failure_that_lasts_is_reported_after_every_try(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    gh = Gh((1, "gh: HTTP 503"))
    monkeypatch.setattr(source, "_run", gh)
    with pytest.raises(RuntimeError, match="HTTP 503"):
        source.GhSource("o/r").artifact_zip(15716326837)
    assert len(gh.calls) == source.TRIES == 6
    assert len(slept) == source.TRIES - 1


@pytest.mark.parametrize(
    "said",
    [
        "gh: HTTP 500",
        "gh: HTTP 502",
        "gh: Service Unavailable (HTTP 503)",
        "gh: HTTP 504",
        "gh: API rate limit exceeded (HTTP 429)",
        'Get "https://api.github.com/x": net/http: TLS handshake timeout',
        "read tcp 10.0.0.2:1->140.82.112.6:443: read: connection reset by peer",
        "wsarecv: An existing connection was forcibly closed by the remote host.",
        "unexpected EOF",
        "dial tcp: lookup api.github.com: no such host",
        "context deadline exceeded",
    ],
)
def test_each_transient_failure_is_known(said: str) -> None:
    assert source.TRANSIENT.search(said)


@pytest.mark.parametrize(
    "said", ["gh: Not Found (HTTP 404)", "gh: HTTP 410", "gh: HTTP 5000", "HTTP 422", "no such run"]
)
def test_an_answer_is_not_transient(said: str) -> None:
    assert source.TRANSIENT.search(said) is None


def test_the_delay_is_full_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    """random(0, min(cap, base * 2**attempt)): from 0, the upper bound doubling to the cap."""
    bounds: list[tuple[float, float]] = []

    def uniform(low: float, high: float) -> float:
        bounds.append((low, high))
        return (low + high) / 2

    monkeypatch.setattr("scripts.check_run.source.random.uniform", uniform)
    delays = [source._full_jitter_delay(attempt) for attempt in range(7)]
    assert bounds == [(0, 2.0), (0, 4.0), (0, 8.0), (0, 16.0), (0, 32.0), (0, 60.0), (0, 60.0)]
    assert delays == [high / 2 for _, high in bounds]


def test_every_read_of_github_is_tried_again(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], tmp_path: Path
) -> None:
    """The run, its jobs, logs, artifacts, the workflow's runs, attestations and the trusted root.
    The stand-in's payload is not JSON, so a read that parses JSON fails after reading: only the
    number of reads is checked here."""
    github = source.GhSource("o/r")
    reads = {
        "run": lambda: github.run(1),
        "jobs": lambda: github.jobs(1),
        "log": lambda: github.log(1),
        "artifacts": lambda: github.artifacts(1),
        "artifact_zip": lambda: github.artifact_zip(1),
        "workflow_runs": lambda: github.workflow_runs("confirm.yml"),
        "download_attestations": lambda: github.download_attestations(tmp_path / "f", tmp_path),
        "trusted_root": github.trusted_root,
    }
    for name, read in reads.items():
        gh = Gh((1, "gh: HTTP 502"), (0, ""))
        monkeypatch.setattr(source, "_run", gh)
        with contextlib.suppress(ValueError):
            read()
        assert len(gh.calls) == 2, name


def test_verifying_an_attestation_reads_nothing_and_is_tried_once(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], tmp_path: Path
) -> None:
    """It verifies a downloaded bundle against the archived trusted root, offline; a failure means
    the subject does not verify."""
    gh = Gh((1, "gh: HTTP 502"), (0, ""))
    monkeypatch.setattr(source, "_run", gh)
    got = source.GhSource("o/r").verify_attestation(
        tmp_path / "f", "w.yml", "0" * 40, tmp_path / "b", tmp_path / "t"
    )
    assert got is None
    assert len(gh.calls) == 1


class Pages:
    """A stand-in for ``gh api`` over a paged listing of ``count`` items under ``key``. It answers
    ``per_page`` and ``page`` as GitHub does, and ``fails(per_page, page, call)`` may answer a
    request with ``gh``'s error instead, its text naming the HTTP status."""

    def __init__(
        self,
        count: int,
        key: str = "jobs",
        fails: Callable[[int, int, int], str | None] = lambda size, page, call: None,
    ) -> None:
        self.items = [{"id": 1000 + n, "n": n} for n in range(count)]
        self.key, self.fails = key, fails
        self.calls: list[list[str]] = []
        self.sizes: list[int] = []

    def __call__(
        self, args: list[str], cwd: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append(args)
        query = dict(part.split("=") for part in args[-1].split("?", 1)[1].split("&"))
        size, page = int(query["per_page"]), int(query["page"])
        self.sizes.append(size)
        said = self.fails(size, page, len(self.calls))
        if said is not None:
            return subprocess.CompletedProcess(args, 1, b"", said.encode())
        chunk = self.items[(page - 1) * size : page * size]
        body = json.dumps({"total_count": len(self.items), self.key: chunk}).encode()
        return subprocess.CompletedProcess(args, 0, body, b"")


def test_a_listing_is_read_in_small_pages_never_in_one_call(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """Measured on 2026-12-03: `gh api --paginate` at 100 a page lost a run's whole job listing to
    one page that ran past GitHub's gateway timeout, six tries in a row."""
    pages = Pages(102)
    monkeypatch.setattr(source, "_run", pages)
    got = source.GhSource("o/r").jobs(47099664734)
    assert [item["n"] for item in got] == list(range(102))
    assert all("--paginate" not in call for call in pages.calls)
    assert max(pages.sizes) == source.FIRST_PAGE <= 32
    assert len(pages.calls) == 4
    assert slept == []


def test_a_page_that_times_out_is_asked_for_again_at_half_its_size(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """Pages of 32 or more always run past the gateway; pages of 16 come back."""
    pages = Pages(
        70, fails=lambda size, page, call: "gh: Server Error (HTTP 502)" if size >= 32 else None
    )
    monkeypatch.setattr(source, "_run", pages)
    got = source.GhSource("o/r").jobs(1)
    assert [item["n"] for item in got] == list(range(70))
    assert pages.sizes[:2] == [32, 16]
    assert set(pages.sizes[1:]) == {16}
    assert len(slept) == 1


def test_a_halving_in_the_middle_keeps_every_item_once_and_in_order(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """The second page of 32 fails twice; the listing goes on from item 32 in pages of 8."""

    def fails(size: int, page: int, call: int) -> str | None:
        return "gh: HTTP 503" if call in (2, 3) else None

    pages = Pages(100, key="artifacts", fails=fails)
    monkeypatch.setattr(source, "_run", pages)
    got = source.GhSource("o/r").artifacts(1)
    assert [item["n"] for item in got] == list(range(100))
    assert pages.sizes[:4] == [32, 32, 16, 8]
    assert len(slept) == 2


def test_each_page_is_tried_again_and_a_lasting_failure_is_reported(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    pages = Pages(
        50,
        key="workflow_runs",
        fails=lambda size, page, call: "gh: HTTP 502" if call > 1 else None,
    )
    monkeypatch.setattr(source, "_run", pages)
    with pytest.raises(RuntimeError, match="HTTP 502"):
        source.GhSource("o/r").workflow_runs("confirm.yml")
    assert len(pages.calls) == 1 + source.TRIES
    assert pages.sizes == [32, 32, 16, 8, 4, 2, 1]
    assert len(slept) == source.TRIES - 1


@pytest.mark.parametrize("said", ["gh: Not Found (HTTP 404)", "gh: HTTP 410", "gh: HTTP 422"])
def test_an_answer_ends_a_listing_at_once(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], said: str
) -> None:
    pages = Pages(50, fails=lambda size, page, call: said)
    monkeypatch.setattr(source, "_run", pages)
    with pytest.raises(RuntimeError, match=re.escape(said)):
        source.GhSource("o/r").jobs(1)
    assert len(pages.calls) == 1
    assert slept == []


@pytest.mark.parametrize("count", [0, 1, 31, 32, 33, 64])
def test_a_listing_ends_at_its_last_item_whatever_its_length(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], count: int
) -> None:
    pages = Pages(count, key="artifacts")
    monkeypatch.setattr(source, "_run", pages)
    got = source.GhSource("o/r").artifacts(1)
    assert [item["n"] for item in got] == list(range(count))
    assert len(pages.calls) == count // 32 + 1
