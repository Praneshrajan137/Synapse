"""Every ``_headers`` rule reads the same on the deployed site as in the tests (truth session 8's
close, census C8-f).

Cloudflare Pages matches a rule against the address a visitor loads (``/parity/``), and reads a
``*`` anywhere in a pattern as a splat and ``:name`` as a placeholder. The test server
(``scripts/web/serve.py``) matches a rule against the file it serves (``/parity/index.html``),
and reads a ``*`` only at a pattern's end. The two readings agree only while every pattern is a
plain path, or a path ending in ``*``, and while each page's file and its folder's address get the
same headers. A rule written for ``/parity/index.html`` would hold in every test and never on the
deployed site, where no visitor loads that address. So the rules are held to both conditions, for
every page the site serves. ``web/_headers`` and the pages are read from git's blobs (E-TP-38).
"""

from __future__ import annotations

import pytest

from scripts.web import assemble, serve, verify_served

Rules = list[tuple[str, list[tuple[str, str]]]]


def committed() -> tuple[Rules, list[str]]:
    """The committed ``_headers`` rules, and the served path of every page."""
    names = assemble.ls_files("HEAD", "web")
    pages = sorted(
        name.removeprefix("web/")
        for name in names
        if name.endswith("index.html") and not name.startswith("web/tests/")
    )
    text = assemble.read_blobs("HEAD", ["web/_headers"])["web/_headers"].decode("utf-8")
    return serve.parse_headers(text), pages


def rule_problems(rules: Rules, pages: list[str]) -> list[str]:
    """Every rule the two readings would read differently, for these pages."""
    problems: list[str] = []
    for pattern, _ in rules:
        if not pattern.startswith("/"):
            problems.append(f"{pattern!r}: not a path on the site (a host, or no leading /)")
        elif "*" in pattern[:-1]:
            problems.append(f"{pattern!r}: a * before the end, which only Cloudflare reads as one")
        elif "/:" in pattern:
            problems.append(f"{pattern!r}: a placeholder, which only Cloudflare reads as one")
    for page in pages:
        address = verify_served.visited(page)
        if serve.headers_for(rules, "/" + page) != serve.headers_for(rules, "/" + address):
            problems.append(
                f"{address or './'}: its file and its address get different headers, so the"
                " tests would see headers no visitor gets"
            )
    return problems


def test_every_rule_reads_the_same_for_a_page_s_file_and_its_address() -> None:
    rules, pages = committed()
    assert len(pages) >= 6 and "index.html" in pages, pages
    assert rules, "web/_headers holds no rule"
    assert rule_problems(rules, pages) == []


@pytest.mark.parametrize(
    ("rule", "refusal"),
    [
        ("/parity/index.html\n  X-Planted: 1\n", "parity/: its file and its address"),
        ("/index.html\n  X-Planted: 1\n", "./: its file and its address"),
        ("/*.html\n  X-Planted: 1\n", "a * before the end"),
        ("/:page/\n  X-Planted: 1\n", "a placeholder"),
        ("https://example.com/*\n  X-Planted: 1\n", "not a path on the site"),
        ("/budget/\n  X-Planted: 1\n", "budget/: its file and its address"),
    ],
)
def test_a_rule_the_two_readings_disagree_on_is_refused(rule: str, refusal: str) -> None:
    rules, pages = committed()
    found = rule_problems(rules + serve.parse_headers(rule), pages)
    assert len(found) == 1 and refusal in found[0], found


def test_a_rule_both_readings_agree_on_passes() -> None:
    """The positive control: ``/parity/*`` covers the page's file and its address alike."""
    rules, pages = committed()
    assert rule_problems(rules + serve.parse_headers("/parity/*\n  X-Planted: 1\n"), pages) == []
