"""CodeRabbit's review configuration: valid for its version 3, alive, and not quietly weakened.

CodeRabbit reviews every pull request here with `.coderabbit.yaml` (configuration version 3) and
the documents in `.coderabbit/instructions/` and `.coderabbit/pre-merge-checks/`. Each can fail
without a sound:

- A key that version 3 does not have fails validation. The likeliest is version 2's
  `reviews.path_instructions`: version 3 keeps path guidance in instruction documents.
- A document whose `paths` match no tracked file guides nothing, so a move or a rename ends its
  guidance silently.
- A cited lesson (E-TP-nn and the like) that CLAUDE.md does not hold points a reviewer at nothing.
- A review that stopped on an error reads as passed unless `fail_on_error` is on, and a lowered
  profile or check mode weakens every later review without failing anything.

The keys and limits are those of CodeRabbit's version-3 reference and its documents page
(docs.coderabbit.ai/reference/configuration-v3 and /configuration/documents, read 2026-12-21).
The glob reading below covers the syntax these files use; a pattern with any other syntax is
refused, so the test never guesses at a meaning.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
# This module, for the plants that replace one of its readers.
THIS = sys.modules[__name__]
CONFIG = ".coderabbit.yaml"
INSTRUCTIONS = ".coderabbit/instructions"
CHECKS = ".coderabbit/pre-merge-checks"

# A leaf whose value this test does not inspect, and the open mapping of tool settings.
ANY = "any value"
TOOLS = "a mapping of tool settings per tool"

# The version-3 keys a configuration may use, nested as the file nests them.
KEYS: Mapping[str, object] = {
    "version": ANY,
    "language": ANY,
    "inheritance": ANY,
    "reviews": {
        "behavior": {
            "profile": ANY,
            "path_filters": ANY,
            "auto_approvals": ANY,
            "merge_risk_instructions": ANY,
            "security_risk_instructions": ANY,
            "code_guidelines": {"enabled": ANY, "filePatterns": ANY},
            "multi_repo_analysis": ANY,
            "status": {"progress_updates": ANY, "fail_on_error": ANY},
        },
        "auto_review": {
            "enabled": ANY,
            "description_keyword": ANY,
            "incremental_review": ANY,
            "pause_after_reviewed_commits": ANY,
            "labels": ANY,
            "drafts": ANY,
            "base_branches": ANY,
        },
        "output": {
            "review_info": ANY,
            "review_details": ANY,
            "agent_fixes": ANY,
            "summary": {"placement": ANY, "placeholder": ANY, "instructions": ANY},
            "walkthrough": {
                "collapse": ANY,
                "review_status": ANY,
                "changed_files_summary": ANY,
                "related_issues": ANY,
                "related_prs": ANY,
            },
            "chat": {"allow_non_org_members": ANY},
            "metadata": {"labels": ANY, "reviewers": ANY},
        },
        "tools": TOOLS,
    },
    "fun": {"tone_instructions": ANY, "in_progress_fortune": ANY, "art": ANY},
}

# The longest text each of these keys may hold, in characters.
LIMITS: Mapping[tuple[str, ...], int] = {
    ("fun", "tone_instructions"): 250,
    ("reviews", "behavior", "security_risk_instructions"): 3000,
    ("reviews", "behavior", "merge_risk_instructions"): 32000,
}

FIELDS: Mapping[str, frozenset[str]] = {
    INSTRUCTIONS: frozenset({"id", "name", "paths", "exclude", "enabled"}),
    CHECKS: frozenset({"id", "name", "paths", "exclude", "enabled", "mode", "report"}),
}
BODY_LIMIT: Mapping[str, int] = {INSTRUCTIONS: 20_000, CHECKS: 10_000}
MAX_DOCUMENTS = 100
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,49}\Z")
LESSON = re.compile(r"\bE-(?:TP|DQP|CLR|S\d+)-\d+\b")
LESSON_ENTRY = re.compile(r"^- (E-(?:TP|DQP|CLR|S\d+)-\d+):", re.MULTILINE)

# The areas that drew 61 of CodeRabbit's 64 inline comments on truth session 8's pull requests
# (#163 to #170: tests/web, scripts/web, web/, synapse_web/ and synapse_contest/), the files that
# configure review itself, a gate and the governance file. Each named file must stay under the
# named document, an instruction document that names its area by `paths`.
GUIDED: Mapping[str, str] = {
    "web/engine/worker.mjs": "browser-site",
    "web/index.html": "browser-site",
    "web/_headers": "browser-site",
    "scripts/web/verify_served.py": "site-build-and-check",
    "scripts/web/assemble.py": "site-build-and-check",
    "synapse_web/frozen.py": "site-build-and-check",
    "synapse_contest/run.py": "site-build-and-check",
    "tests/web/test_assemble.py": "tests",
    "web/tests/play.spec.mjs": "tests",
    ".coderabbit.yaml": "review-configuration",
    ".coderabbit/pre-merge-checks/nothing-private-published.md": "review-configuration",
    "scripts/audit/sealed_add_only.py": "gates-and-checks",
    "CLAUDE.md": "governance",
}


def _keys_twice(node: object) -> list[str]:
    """Every mapping key the YAML node tree gives twice, by its text. YAML's own loaders keep the
    last of two equal keys without a word (reported by CodeRabbit on #171)."""
    twice: list[str] = []
    if isinstance(node, yaml.MappingNode):
        seen: set[tuple[str, str]] = set()
        for key, value in node.value:
            if isinstance(key, yaml.ScalarNode):
                if (key.tag, key.value) in seen:
                    twice.append(str(key.value))
                seen.add((key.tag, key.value))
            twice += _keys_twice(value)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            twice += _keys_twice(item)
    return twice


def load_yaml(text: str, where: str) -> object:
    """YAML read safely, with a key given twice refused by name."""
    twice = _keys_twice(yaml.compose(text, Loader=yaml.SafeLoader))
    if twice:
        raise ValueError(f"{where} gives {twice[0]!r} twice")
    loaded: object = yaml.safe_load(text)
    return loaded


@dataclass(frozen=True)
class Document:
    """One instruction or check document: where it is, its kind, its front matter and body."""

    path: str
    kind: str
    front: Mapping[str, object]
    body: str


def read_text(path: str) -> str:
    """A file's text as git stores it here, with LF line endings (E-TP-38)."""
    return (ROOT / path).read_text(encoding="utf-8").replace("\r\n", "\n")


@cache
def tracked_files() -> tuple[str, ...]:
    """Every file git tracks in this checkout, by its repository path."""
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True
    ).stdout.decode("utf-8")
    return tuple(name for name in out.split("\0") if name)


def unknown_keys(value: object, allowed: object, at: str = "") -> list[str]:
    """Every key in `value` that `allowed` does not name, by its dotted path."""
    if allowed == ANY:
        return []
    if allowed == TOOLS:
        if not isinstance(value, dict):
            return [f"{at} is not a mapping"]
        return [
            f"{at}.{name} is not a mapping" for name, v in value.items() if not isinstance(v, dict)
        ]
    if not isinstance(value, dict) or not isinstance(allowed, Mapping):
        return [f"{at or 'the file'} is not a mapping"]
    problems: list[str] = []
    for key, sub in value.items():
        where = f"{at}.{key}" if at else str(key)
        if key not in allowed:
            problems.append(f"{where} is not a version-3 key")
        else:
            problems.extend(unknown_keys(sub, allowed[key], where))
    return problems


def over_limit(config: Mapping[str, object]) -> list[str]:
    """Every limited text in the configuration that is longer than its limit."""
    problems: list[str] = []
    for keys, limit in LIMITS.items():
        value: object = config
        for key in keys:
            value = value.get(key) if isinstance(value, dict) else None
        if isinstance(value, str) and len(value) > limit:
            problems.append(f"{'.'.join(keys)} has {len(value)} characters; the limit is {limit}")
    return problems


def parse_document(path: str, text: str) -> Document:
    """A document's front matter and body; ValueError names what is wrong with its form. Its
    kind is its top folder's, a subfolder's document included."""
    kind = next((root for root in FIELDS if path.startswith(f"{root}/")), "")
    if kind not in FIELDS:
        raise ValueError(f"{path}: not in {INSTRUCTIONS} or {CHECKS}")
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(f"{path}: no front matter between two '---' lines")
    end = lines.index("---", 1)
    front = load_yaml("\n".join(lines[1:end]), f"{path}: front matter")
    if not isinstance(front, dict):
        raise ValueError(f"{path}: front matter is not a mapping")
    return Document(path=path, kind=kind, front=front, body="\n".join(lines[end + 1 :]))


def document_problems(doc: Document) -> list[str]:
    """Everything about one document's form that CodeRabbit's documents page does not allow."""
    front, problems = doc.front, []
    problems += [
        f"{doc.path}: field {k!r} is not allowed" for k in front if k not in FIELDS[doc.kind]
    ]
    ident = front.get("id")
    if not isinstance(ident, str) or not ID.match(ident):
        problems.append(f"{doc.path}: id {ident!r} is missing or not 1 to 50 of [A-Za-z0-9._-]")
    name = front.get("name")
    if name is not None and not (isinstance(name, str) and 1 <= len(name) <= 50):
        problems.append(f"{doc.path}: name {name!r} is not 1 to 50 characters")
    for field in ("paths", "exclude"):
        value = front.get(field)
        if value is not None and not (
            isinstance(value, list) and value and all(isinstance(p, str) and p for p in value)
        ):
            problems.append(f"{doc.path}: {field} is not a non-empty list of patterns")
        for pattern in value if isinstance(value, list) else []:
            try:
                glob(str(pattern))
            except ValueError as unread:
                problems.append(f"{doc.path}: {field} {unread}")
    if "enabled" in front and not isinstance(front["enabled"], bool):
        problems.append(f"{doc.path}: enabled is not true or false")
    if front.get("mode", "warning") not in ("off", "warning", "error"):
        problems.append(f"{doc.path}: mode {front['mode']!r} is not off, warning or error")
    if front.get("report", "platform") not in ("platform", "coderabbit"):
        problems.append(f"{doc.path}: report {front['report']!r} is not platform or coderabbit")
    if front.get("enabled", True) and not doc.body.strip():
        problems.append(f"{doc.path}: the body is empty")
    if len(doc.body) > BODY_LIMIT[doc.kind]:
        problems.append(
            f"{doc.path}: the body has {len(doc.body)} characters;"
            f" the limit is {BODY_LIMIT[doc.kind]}"
        )
    return problems


def duplicate_ids(docs: Iterable[Document]) -> list[str]:
    """Every id that more than one document claims, across both folders. Stricter than
    CodeRabbit, which allows an instruction and a check one id (as it reported on #171): this
    test finds documents by id across both folders (GUIDED, the privacy check)."""
    seen: dict[object, str] = {}
    problems: list[str] = []
    for doc in docs:
        ident = doc.front.get("id")
        if ident in seen:
            problems.append(f"id {ident!r} is claimed by {seen[ident]} and {doc.path}")
        seen.setdefault(ident, doc.path)
    return problems


def glob(pattern: str) -> Glob:
    """A pattern as CodeRabbit reads a repository-relative glob: '**' is any number of folders.

    Brace sets, character classes, negation and escapes are refused, with absolute paths and
    '..': none of these files uses them, and the test reads no syntax it cannot vouch for.
    """
    parts = pattern.split("/")
    if (
        not pattern
        or pattern.startswith("/")
        or ".." in parts
        or any(c in pattern for c in "{}[]!\\")
    ):
        raise ValueError(f"{pattern!r} uses syntax this test does not read")
    return Glob(tuple(parts))


def _name_matches(pattern: str, name: str) -> bool:
    """Whether one name matches one part of '*', '?' and literal characters, in time bounded
    by the product of their lengths: on a miss it moves back only to the last star."""
    p = n = 0
    star, after = -1, 0
    while n < len(name):
        if p < len(pattern) and pattern[p] == "*":
            star, after, p = p, n, p + 1
        elif p < len(pattern) and pattern[p] in ("?", name[n]):
            p, n = p + 1, n + 1
        elif star >= 0:
            after += 1
            p, n = star + 1, after
        else:
            return False
    return all(c == "*" for c in pattern[p:])


@dataclass(frozen=True)
class Glob:
    """A pattern as this test reads it. A regular-expression reading backtracked exponentially
    on a pattern such as '*a' repeated (32.9 s in CodeRabbit's probe on #171); this one matches
    names one by one, each in polynomial time."""

    parts: tuple[str, ...]

    def match(self, path: str) -> bool:
        """Whether `path` matches: '**' is zero or more whole folders, or as the last part one
        or more names; '*' and '?' stay inside one name."""
        names = path.split("/")
        # reach[j]: the parts read so far match the first j names.
        reach = [True] + [False] * len(names)
        for i, part in enumerate(self.parts):
            if part != "**":
                reach = [False] + [
                    reach[j] and _name_matches(part, names[j]) for j in range(len(names))
                ]
                continue
            # '**' takes zero or more names; as the last part, one or more.
            last = i == len(self.parts) - 1
            reached, spread = False, []
            for j in range(len(names) + 1):
                spread.append(reached if last else reached or reach[j])
                reached = reached or reach[j]
            reach = spread
        return reach[-1]


def dead_patterns(where: str, patterns: Iterable[str], files: Iterable[str]) -> list[str]:
    """Every pattern that matches none of `files`, named with the place that holds it."""
    names = list(files)
    return [
        f"{where}: {p!r} matches no tracked file"
        for p in patterns
        if not any(glob(p).match(n) for n in names)
    ]


def guideline_patterns(config: Mapping[str, object]) -> list[str]:
    """Every pattern in reviews.behavior.code_guidelines.filePatterns, files and applyTo alike."""
    reviews = config.get("reviews")
    behavior = reviews.get("behavior") if isinstance(reviews, dict) else None
    guidelines = behavior.get("code_guidelines") if isinstance(behavior, dict) else None
    entries = guidelines.get("filePatterns", []) if isinstance(guidelines, dict) else []
    patterns: list[str] = []
    for entry in entries if isinstance(entries, list) else []:
        fields = (
            [entry]
            if isinstance(entry, str)
            else [entry.get("files", ""), entry.get("applyTo", "")]
        )
        patterns += [p.strip() for field in fields for p in str(field).split(",") if p.strip()]
    return patterns


def missing_lessons(texts: Mapping[str, str], claude: str) -> list[str]:
    """Every cited lesson that CLAUDE.md's Accumulated Error Patterns does not hold."""
    held = set(LESSON_ENTRY.findall(claude))
    return sorted(
        f"{path}: cites {lesson}, which CLAUDE.md does not hold"
        for path, text in texts.items()
        for lesson in set(LESSON.findall(text)) - held
    )


def applies(doc: Document, path: str) -> bool:
    """Whether a document with `paths` covers `path`; a document without `paths` covers all."""
    paths = doc.front.get("paths")
    exclude = doc.front.get("exclude") or []
    if not isinstance(paths, list) or not isinstance(exclude, list):
        return False
    return any(glob(p).match(path) for p in paths) and not any(glob(p).match(path) for p in exclude)


def load_config() -> dict[str, object]:
    config = load_yaml(read_text(CONFIG), CONFIG)
    assert isinstance(config, dict), f"{CONFIG} is not a mapping"
    return config


def load_documents() -> list[Document]:
    """Every document on disk, so a run before a commit reads what CodeRabbit will read after it."""
    paths = [
        p.relative_to(ROOT).as_posix()
        for kind in FIELDS
        for p in sorted((ROOT / kind).rglob("*.md"))
    ]
    return [parse_document(p, read_text(p)) for p in paths]


# -- The repository's own configuration -------------------------------------------------------


def test_the_configuration_uses_only_version_3_keys() -> None:
    config = load_config()
    assert config.get("version") == 3, f"{CONFIG} is not configuration version 3"
    assert unknown_keys(config, KEYS) == []


def test_the_configuration_keeps_within_its_limits() -> None:
    assert over_limit(load_config()) == []


def test_every_document_is_well_formed() -> None:
    docs = load_documents()
    assert 0 < len(docs) <= MAX_DOCUMENTS
    assert [p for doc in docs for p in document_problems(doc)] == []
    assert duplicate_ids(docs) == []


def test_every_pattern_still_matches_a_file() -> None:
    files = tracked_files()
    problems = dead_patterns(f"{CONFIG} code_guidelines", guideline_patterns(load_config()), files)
    for doc in load_documents():
        paths = doc.front.get("paths") or []
        problems += dead_patterns(doc.path, paths if isinstance(paths, list) else [], files)
    assert problems == []


def test_every_cited_lesson_is_in_claude_md() -> None:
    texts = {CONFIG: read_text(CONFIG)} | {d.path: d.body for d in load_documents()}
    assert missing_lessons(texts, read_text("CLAUDE.md")) == []


def test_the_areas_that_drew_findings_keep_their_guidance() -> None:
    docs = {doc.front.get("id"): doc for doc in load_documents() if doc.kind == INSTRUCTIONS}
    problems = []
    for path, ident in GUIDED.items():
        doc = docs.get(ident)
        if path not in tracked_files():
            problems.append(f"{path} is no longer tracked: move its entry in GUIDED")
        elif doc is None or doc.front.get("enabled") is False:
            problems.append(f"{path}: instruction document {ident!r} is missing or disabled")
        elif not applies(doc, path):
            problems.append(f"{path}: instruction document {ident!r} does not cover it")
    assert problems == []


def test_the_review_stays_assertive_and_fails_closed() -> None:
    reviews = load_config()["reviews"]
    assert isinstance(reviews, dict)
    behavior = reviews["behavior"]
    assert behavior["profile"] == "assertive", "a lowered profile weakens every later review"
    assert behavior["status"]["fail_on_error"] is True, (
        "a review stopped by an error must not read as passed"
    )


def test_publishing_something_private_fails_the_check() -> None:
    docs = {doc.front.get("id"): doc for doc in load_documents()}
    check = docs["nothing-private-published"]
    assert check.kind == CHECKS
    assert check.front.get("mode") == "error", "a published secret or name cannot be unpublished"
    assert check.front.get("enabled", True) is True, "the privacy check is disabled"


# -- Each refusal, planted --------------------------------------------------------------------


def test_a_version_2_key_is_refused_by_name() -> None:
    planted = {"version": 3, "reviews": {"path_instructions": [], "behavior": {"profil": "chill"}}}
    assert unknown_keys(planted, KEYS) == [
        "reviews.path_instructions is not a version-3 key",
        "reviews.behavior.profil is not a version-3 key",
    ]


def test_a_tool_setting_that_is_not_a_mapping_is_refused() -> None:
    assert unknown_keys({"reviews": {"tools": {"ruff": True}}}, KEYS) == [
        "reviews.tools.ruff is not a mapping"
    ]


def test_an_overlong_tone_is_refused() -> None:
    assert over_limit({"fun": {"tone_instructions": "x" * 250}}) == []
    assert over_limit({"fun": {"tone_instructions": "x" * 251}}) == [
        "fun.tone_instructions has 251 characters; the limit is 250"
    ]


@pytest.mark.parametrize(
    ("text", "refusal"),
    [
        ("---\nid: a\ncolour: red\n---\nbody\n", "field 'colour' is not allowed"),
        ("---\nname: no id\n---\nbody\n", "id None is missing"),
        ("---\nid: -a\n---\nbody\n", "id '-a' is missing"),
        ("---\nid: a\nname: " + "n" * 51 + "\n---\nbody\n", "is not 1 to 50 characters"),
        ("---\nid: a\npaths: []\n---\nbody\n", "paths is not a non-empty list"),
        ("---\nid: a\nmode: block\n---\nbody\n", "mode 'block' is not off, warning or error"),
        ("---\nid: a\n---\n\n", "the body is empty"),
        ("---\nid: a\n---\n" + "x" * 10_001, "the body has 10001 characters; the limit is 10000"),
    ],
)
def test_a_malformed_check_is_refused_by_name(text: str, refusal: str) -> None:
    problems = document_problems(parse_document(f"{CHECKS}/planted.md", text))
    assert any(refusal in p for p in problems), problems


def test_a_document_without_front_matter_is_refused() -> None:
    with pytest.raises(ValueError, match="no front matter"):
        parse_document(f"{INSTRUCTIONS}/planted.md", "id: a\nbody\n")


def test_two_documents_with_one_id_are_refused() -> None:
    docs = [
        parse_document(f"{INSTRUCTIONS}/{n}.md", "---\nid: same\n---\nbody\n") for n in ("a", "b")
    ]
    assert duplicate_ids(docs) == [
        f"id 'same' is claimed by {INSTRUCTIONS}/a.md and {INSTRUCTIONS}/b.md"
    ]


def test_a_dead_pattern_is_refused_by_name() -> None:
    files = ["web/index.html", "tests/web/test_a.py"]
    assert dead_patterns("doc", ["web/**", "**/tests/**", "**/*.html"], files) == []
    assert dead_patterns("doc", ["webs/**", "tests/*.py"], files) == [
        "doc: 'webs/**' matches no tracked file",
        "doc: 'tests/*.py' matches no tracked file",
    ]


@pytest.mark.parametrize(
    "pattern", ["{a,b}/**", "[ab]/x", "!web/**", "/web/**", "web/../x", "a\\*"]
)
def test_a_pattern_this_test_cannot_read_is_refused(pattern: str) -> None:
    with pytest.raises(ValueError, match="syntax this test does not read"):
        glob(pattern)


def test_a_lesson_missing_from_claude_md_is_refused() -> None:
    claude = "- E-TP-01: a lesson\n- E-S5-12: another\n"
    texts = {"doc": "see E-TP-01 and E-S5-12, and E-TP-99"}
    assert missing_lessons(texts, claude) == ["doc: cites E-TP-99, which CLAUDE.md does not hold"]


def test_a_document_that_no_longer_covers_its_area_is_refused() -> None:
    doc = parse_document(
        f"{INSTRUCTIONS}/site.md", "---\nid: site\npaths:\n  - web/engine/**\n---\nbody\n"
    )
    assert applies(doc, "web/engine/worker.mjs")
    assert not applies(doc, "web/index.html")
    narrowed = parse_document(
        f"{INSTRUCTIONS}/site.md",
        "---\nid: site\npaths:\n  - web/**\nexclude:\n  - web/*.html\n---\nbody\n",
    )
    assert not applies(narrowed, "web/index.html")


def test_a_key_given_twice_is_refused_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """YAML keeps the last of two equal keys without a word, so a check whose front matter says
    `mode: warning` and then `mode: error` read as `error` (reported by CodeRabbit on #171). The
    front matter and the configuration file both refuse a key given twice."""
    twice = "---\nid: twice\nmode: warning\nmode: error\n---\nbody\n"
    with pytest.raises(ValueError, match="'mode' twice"):
        parse_document(f"{CHECKS}/twice.md", twice)
    monkeypatch.setattr(THIS, "read_text", lambda path: "version: 3\nreviews: {}\nreviews: {}\n")
    with pytest.raises(ValueError, match="'reviews' twice"):
        load_config()


def test_a_document_in_a_subfolder_is_read_and_held_to_the_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CodeRabbit reads the documents in each folder's subfolders too, and this test read only the
    top level, so a malformed `instructions/sub/bad.md` passed (reported by CodeRabbit on #171).
    A document's kind is its top folder's."""
    nested = tmp_path / INSTRUCTIONS / "sub"
    nested.mkdir(parents=True)
    (tmp_path / CHECKS).mkdir(parents=True)
    (nested / "bad.md").write_bytes(b"---\nid: nested\nmode: error\n---\nGuidance.\n")
    monkeypatch.setattr(THIS, "ROOT", tmp_path)
    docs = load_documents()
    assert [(doc.path, doc.kind) for doc in docs] == [(f"{INSTRUCTIONS}/sub/bad.md", INSTRUCTIONS)]
    assert document_problems(docs[0]) == [f"{INSTRUCTIONS}/sub/bad.md: field 'mode' is not allowed"]


def test_every_pattern_of_every_document_is_read() -> None:
    """`exclude` was read only where a document was applied to a path, and this test applies
    `attack-pass` to none, so `../web/**` passed there (reported by CodeRabbit on #171). Every
    pattern of every document is read when the document is checked."""
    doc = parse_document(
        f"{INSTRUCTIONS}/attack-pass.md",
        "---\nid: attack-pass\npaths:\n  - '**/*.py'\nexclude:\n  - ../web/**\n---\nGuidance.\n",
    )
    assert document_problems(doc) == [
        f"{INSTRUCTIONS}/attack-pass.md: exclude '../web/**' uses syntax this test does not read"
    ]


def test_a_disabled_privacy_check_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """`enabled: false` left the check's mode at `error`, so the gate passed with the check off
    (reported by CodeRabbit on #171)."""
    docs = [
        replace(doc, front={**doc.front, "enabled": False})
        if doc.front.get("id") == "nothing-private-published"
        else doc
        for doc in load_documents()
    ]
    monkeypatch.setattr(THIS, "load_documents", lambda: docs)
    with pytest.raises(AssertionError, match="disabled"):
        test_publishing_something_private_fails_the_check()


def test_a_pattern_is_read_in_polynomial_time() -> None:
    """A regular-expression reading of `*a` sixteen times and then `b` tries every way to share 32
    a's among its stars: 32.9 s in CodeRabbit's probe on #171. Each star must be matched in
    polynomial time, so the answer comes at once."""
    started = time.perf_counter()
    assert not glob("*a" * 16 + "b").match("a" * 32)
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    ("pattern", "path", "matches"),
    [
        ("**/*.py", "a.py", True),
        ("**/*.py", "x/y/a.py", True),
        ("web/**", "web/a/b.js", True),
        ("web/**", "web", False),
        ("web/*", "web/a/b.js", False),
        ("**/tests/**", "web/tests/x.mjs", True),
        ("**/tests/**", "tests/web/x.py", True),
        ("*.md", "a/b.md", False),
        ("a?c", "abc", True),
        ("a?c", "ac", False),
        ("*a*b*", "xaybz", True),
        ("*a*b*", "xbya", False),
    ],
)
def test_the_reading_of_a_pattern_is_fixed(pattern: str, path: str, matches: bool) -> None:
    """The reading this test gives the patterns it accepts: '**' is any number of whole folders,
    and '*' or '?' stays inside one name. It held before the matcher was rewritten and after."""
    assert bool(glob(pattern).match(path)) is matches


def test_one_id_in_both_folders_is_refused_too() -> None:
    """Deliberately stricter than CodeRabbit (see duplicate_ids)."""
    docs = [
        parse_document(f"{kind}/same.md", "---\nid: same\n---\nbody\n")
        for kind in (INSTRUCTIONS, CHECKS)
    ]
    assert duplicate_ids(docs) == [
        f"id 'same' is claimed by {INSTRUCTIONS}/same.md and {CHECKS}/same.md"
    ]
