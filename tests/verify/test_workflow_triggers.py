"""A path-filtered workflow runs whenever a file its jobs run changes (truth session 8, F-93).

A workflow filtered by ``paths`` runs only when a change touches a file one of its patterns selects.
Its jobs run more than the folders it names: ``kernel.yml``'s comparison with the legacy harness
imported 48 files in ``orchestrator/`` and ``agents/`` that no pattern selected, so a change to the
legacy side never ran it (F-93), as eleven files the pages load had once missed ``web.yml``'s
trigger (F-91). So every path-filtered workflow is held here, or listed with the reason it is not.

What a held workflow runs is read from its run lines, in both directions: each test path given to
pytest and each program started with ``python -m <module>`` or ``python <file>`` is declared in
:data:`HELD`, and each declared entry is on a run line. The verdict's runner chooses more tests at
run time, read from the runner itself. Inline Python (``-c`` or a here-document) may import no
repository module, no run line may start a repository shell script, and Python runs from the
repository's root: none of those is followed.

From those entries the closure is every repository file the jobs can run, to a fixed point:

- every module a file imports, deferred imports included (the exactness guard's rule,
  ``tests/kernel/test_exactness_closure.py``), with every package initializer on the way. A
  package that a run line installs from a repository folder (``pip install -e packages/``
  serves ``synapse_common``) is read where the install serves it, unless the root holds the
  name, and the folder's ``pyproject.toml`` joins the closure;
- every ``conftest.py`` pytest loads above a test, and pytest's configuration, ``pyproject.toml``;
- what an import no literal settles can load (:data:`DYNAMIC`, read from the literal that drives
  it);
- what a child Python process can run (:data:`SPAWNERS`): in a file that starts one, every string
  that parses as Python is code the child may run (an f-string's fields read as names), every
  dotted name of a repository module and every repository ``.py`` path it holds counts as started,
  and what no literal settles is listed;
- every repository file a run line names, such as a requirements file or a fixture;
- the workflow's own file.

Every file of the closure must be selected by each filtered event, with two exact exceptions:

- a file named in a sums list the four sealed checkers verify: those checks run on every pull
  request (``seals.yml`` has no path filter), so a change to such a file fails them whatever else
  runs (a pull request that edits ``seals.yml`` itself is F-126's subject);
- a held workflow whose own file is blind-listed cannot change, so its misses are pinned in
  :data:`FROZEN`, each with its reason, and a new or vanished miss fails.

Only tracked files count, since a change can touch nothing else. Limits: data files a test
reads, and code that Node runs, are not followed.
"""

from __future__ import annotations

import ast
import fnmatch
import functools
import posixpath
import re
import shlex
import subprocess
import textwrap
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest
import yaml

from tests.kernel.test_exactness_closure import ENTRIES as EXACTNESS_ENTRIES
from tests.kernel.test_exactness_closure import (
    _module_files,
    _module_path,
    imported_but_unscanned,
)
from tests.web.test_groups import matches

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
WORKFLOWS: Final[str] = ".github/workflows"

#: The sums lists the four sealed checkers verify on every pull request and push to ``main``, each
#: with the folder its checker reads the names from: PREREG-1's checker reads them beside itself,
#: the later three from the repository's root. ``SHA256SUMS-BLIND`` is not one of them: two files
#: it lists change by design (E-TP-44).
CHECKED_EVERYWHERE: Final[dict[str, str]] = {
    "docs/truth/sealed/SHA256SUMS": "docs/truth/sealed",
    "docs/truth/sealed/SHA256SUMS-W": "",
    "docs/truth/sealed/SHA256SUMS-C": "",
    "docs/truth/sealed/SHA256SUMS-D1": "",
}
BLIND: Final[str] = "docs/truth/proof/SHA256SUMS-BLIND"
#: The file pytest reads its configuration from, for every test path under the root.
PYTEST_CONFIG: Final[str] = "pyproject.toml"


def _verdict_shards(root: Path) -> list[str]:
    """The test paths ``python -m scripts.verdict`` gives its two pytest shards."""
    from scripts.verdict.cli import safety_shards

    shards, _ = safety_shards(root)
    return sorted({arg for args in shards.values() for arg in args if not arg.startswith("-")})


@dataclass(frozen=True)
class Held:
    """What a workflow's jobs run, each spelled as one of its run lines spells it."""

    #: Test folders and files that a run line gives to pytest.
    tests: tuple[str, ...] = ()
    #: Programs a run line starts: a dotted module (``python -m``) or a file (``python <file>``).
    programs: tuple[str, ...] = ()
    #: Tests a program chooses at run time, read from that program.
    runner: Callable[[Path], list[str]] | None = None


HELD: Final[dict[str, Held]] = {
    "beacon.yml": Held(tests=("tests/beacon", "tests/confirm_seeds")),
    "frontend.yml": Held(programs=("frontend/spec/check_fe_invariants.py",)),
    "kernel.yml": Held(
        tests=("tests/kernel", "tests/contest", "tests/confirm"),
        programs=("scripts.kernel.bench", "scripts.kernel.export_legacy_world"),
    ),
    "policy.yml": Held(
        tests=("tests/oracle", "tests/compliance", "tests/security/test_audit_immutability.py")
    ),
    "proof.yml": Held(
        tests=("tests/confirm_workflow", "tests/attempt_ops", "tests/check_run", "tests/proof_map"),
        programs=("scripts.proof_map",),
    ),
    "verdict.yml": Held(
        tests=("tests/verdict",), programs=("scripts.verdict",), runner=_verdict_shards
    ),
    "web.yml": Held(
        tests=("tests/web", "tests/kernel/test_exactness_closure.py"),
        programs=(
            "synapse_web.parity",
            "synapse_contest/launch.py",
            "scripts/web/vendor.py",
            "scripts.web.assemble",
            "scripts.web.serve",
            "scripts.web.verify_served",
        ),
    ),
}

#: Path-filtered workflows that are not held, and why.
NOT_HELD: Final[dict[str, str]] = {
    "ci.yml": (
        "only its push to main ignores paths (Markdown, docs, plans, notebooks); every pull "
        "request runs it whole"
    ),
    "cd-gcp.yml": "it builds and deploys; only its push to main ignores Markdown, docs, plans",
    "mutation.yml": (
        "its pull-request job mutates only the targets a change touches, by design; the weekly "
        "sweep mutates every target whatever changed"
    ),
    "publish-audit-anchor.yml": "it publishes the anchors its trigger names; it runs no tests",
    "security.yml": "it audits the dependency manifests its trigger names; no repository Python",
    "terraform-validate.yml": "it runs Terraform only",
}

_FROZEN_REASON: Final[str] = (
    "proof.yml is blind-listed, so its trigger cannot change: a change to pytest's root {what} "
    "alone does not run proof.yml's tests (a limit recorded by truth session 8's close)"
)

#: A held workflow whose own file is blind-listed: each file its jobs run that its trigger misses.
FROZEN: Final[dict[str, dict[str, str]]] = {
    "proof.yml": {
        "conftest.py": _FROZEN_REASON.format(what="conftest"),
        PYTEST_CONFIG: _FROZEN_REASON.format(what="configuration"),
    },
}


def _assigned(path: str, name: str, root: Path = ROOT) -> Any:
    """The literal value first assigned to ``name`` anywhere in ``path``."""
    tree = ast.parse((root / path).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
            and node.value is not None
        ):
            return ast.literal_eval(node.value)
    raise LookupError(f"{path} assigns no literal {name}")


def _lazy_models(agent: str) -> tuple[str, ...]:
    """The models an agent's ``models/__init__.py`` loads by name, read from its ``modmap``."""
    modmap = _assigned(f"agents/{agent}/models/__init__.py", "modmap")
    return tuple(f"agents.{agent}.models.{module}" for module in sorted(modmap.values()))


def _consensus_handlers() -> tuple[str, ...]:
    """The agents' handlers the consensus arm loads by name, read from its specs."""
    specs = _assigned("uplift/consensus_arm.py", "_AGENT_HANDLER_SPECS")
    return tuple(module for _, module, _ in specs)


@dataclass(frozen=True)
class Dynamic:
    """An import no literal settles: the line that makes it, and the modules it can load."""

    text: str
    targets: Callable[[], tuple[str, ...]]


DYNAMIC: Final[dict[str, Dynamic]] = {
    "agents/inventory_sentinel/models/__init__.py:27": Dynamic(
        'import_module(f"agents.inventory_sentinel.models.{modmap[name]}"),',
        lambda: _lazy_models("inventory_sentinel"),
    ),
    "agents/routing_navigator/models/__init__.py:26": Dynamic(
        'import_module(f"agents.routing_navigator.models.{modmap[name]}"),',
        lambda: _lazy_models("routing_navigator"),
    ),
    "uplift/consensus_arm.py:1104": Dynamic(
        "module = importlib.import_module(module_path)", _consensus_handlers
    ),
}


@dataclass(frozen=True)
class Spawner:
    """A file that starts a child Python process: how many times it names ``sys.executable``,
    what the child can run that no literal in the file names, and why; and each literal the file
    holds that names a module no child it starts runs, which the reason explains."""

    count: int
    targets: tuple[str, ...]
    reason: str
    unstarted: tuple[str, ...] = ()


SPAWNERS: Final[dict[str, Spawner]] = {
    "docs/truth/sealed/check_freeze_c.py": Spawner(
        1, (), "the earlier seals' checkers, by the names its EARLIER table holds, beside it"
    ),
    "scripts/confirm/run.py": Spawner(
        1, ("docs/truth/sealed/check_freeze_c.py",), "freeze C's checker, by a path built of parts"
    ),
    "scripts/verdict/cli.py": Spawner(1, (), "pytest on the verdict's shards, read in HELD"),
    "scripts/web/assemble.py": Spawner(
        2,
        (),
        "repack.py beside it, by its name; and the build rules of the commit under test, "
        "exported from git, which at that commit are these files",
    ),
    "scripts/web/verify_served.py": Spawner(
        1, (), "the verifier of the commit a site names, exported from git: at that commit, this"
    ),
    "tests/attempt_ops/test_after_run.py": Spawner(
        1,
        ("scripts/attempt_ops/after_run.sh",),
        "gives the interpreter to after_run.sh, which reads a report with the standard library",
    ),
    "tests/confirm/test_confirm.py": Spawner(
        1, (), "it compares a recorded call's arguments with sys.executable, and starts nothing"
    ),
    "tests/confirm/test_freeze_c.py": Spawner(
        1, ("docs/truth/sealed/check_freeze_c.py",), "freeze C's checker, by a path built of parts"
    ),
    "tests/confirm/test_launch.py": Spawner(
        1,
        (),
        "the launcher and the runner of a copy of the tree, by their literal names; it asks its "
        "own process's frozen finder for scripts.audit.doc_truth and expects a refusal",
        ("scripts.audit.doc_truth",),
    ),
    "tests/contest/test_sealed_outputs.py": Spawner(
        3, ("synapse_contest/launch.py",), "launch.py, by a path built of parts"
    ),
    "tests/kernel/challengers/test_isolation.py": Spawner(
        3, (), "its probes are f-strings in the file; one mention is inside a probe's text"
    ),
    "tests/kernel/release/test_deviation_1_freeze.py": Spawner(1, (), "a literal path"),
    "tests/kernel/test_closure.py": Spawner(
        1, ("synapse_kernel/",), "its probe imports every module of synapse_kernel, by pkgutil"
    ),
    "tests/kernel/test_exactness_closure.py": Spawner(
        1, EXACTNESS_ENTRIES, "its child imports the guard's entry points, given as arguments"
    ),
    "tests/kernel/test_legacy_parity.py": Spawner(1, (), "its child's code is a string here"),
    "tests/web/test_assemble.py": Spawner(
        1, ("scripts/web/repack.py",), "repack.py, by a path built of parts"
    ),
    "tests/web/test_frozen.py": Spawner(1, (), "its child's code is strings here"),
    "tests/web/test_proofmap.py": Spawner(1, (), "its child's code is a string here"),
    "tests/web/test_serve_and_verify.py": Spawner(
        1, (), "it compares a call's arguments with verify_served's own, and starts nothing"
    ),
}


# -- reading -------------------------------------------------------------------------------------


@functools.cache
def tracked(root: Path = ROOT) -> frozenset[str]:
    """Every tracked file, by its path."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return frozenset(path for path in listed.split("\0") if path)


def workflow(name: str, root: Path = ROOT) -> dict[str, Any]:
    loaded = yaml.safe_load((root / WORKFLOWS / name).read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"{name} is not a mapping")
    return loaded


def filters(doc: dict[str, Any]) -> dict[str, tuple[str, list[str]]]:
    """Each event's path filter, as ``(kind, patterns)``: kind is ``paths`` or ``paths-ignore``.

    YAML 1.1 reads the key ``on`` as ``True``, so both spellings are tried.
    """
    keyed: dict[Any, Any] = doc
    events = keyed.get(True, keyed.get("on"))
    if not isinstance(events, dict):
        return {}
    found: dict[str, tuple[str, list[str]]] = {}
    for event, config in events.items():
        if not isinstance(config, dict):
            continue
        for kind in ("paths", "paths-ignore"):
            if kind in config:
                patterns = config[kind]
                if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
                    raise ValueError(f"{event}'s {kind} is not a list of patterns")
                found[str(event)] = (kind, patterns)
    return found


def _workdir(defaults: object) -> str:
    if isinstance(defaults, dict) and isinstance(defaults.get("run"), dict):
        return str(defaults["run"].get("working-directory") or "")
    return ""


#: A here-document's opening (``<<PY``, ``<<'PY'``, ``<<-PY``), never a here-string (``<<<``).
_HEREDOC: Final[re.Pattern[str]] = re.compile(r"(?<!<)<<-?(?!<)\s*(['\"]?)([A-Za-z_]\w*)\1")


def run_lines(doc: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Each shell line of every ``run:`` step, as ``(working directory, line, here-document)``:
    continuation lines are joined, and a here-document's text goes with the line that opens it."""
    out: list[tuple[str, str, str]] = []
    top = _workdir(doc.get("defaults"))
    for job in (doc.get("jobs") or {}).values():
        if not isinstance(job, dict):
            continue
        job_dir = _workdir(job.get("defaults")) or top
        for step in job.get("steps") or []:
            if not isinstance(step, dict) or not isinstance(step.get("run"), str):
                continue
            workdir = str(step.get("working-directory") or job_dir)
            lines = step["run"].replace("\\\n", " ").splitlines()
            i = 0
            while i < len(lines):
                line, body = lines[i], []
                opened = _HEREDOC.search(line)
                if opened:
                    i += 1
                    while i < len(lines) and lines[i].strip() != opened.group(2):
                        body.append(lines[i])
                        i += 1
                out.append((workdir, line, "\n".join(body)))
                i += 1
    return out


def commands(line: str) -> list[list[str]]:
    """A shell line's simple commands, each as its words, split at ``;``, ``&``, ``|`` and
    parentheses; a comment ends the line."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = "#"
    try:
        tokens = list(lexer)
    except ValueError:
        tokens = line.split()
    out: list[list[str]] = [[]]
    for token in tokens:
        if token and set(token) <= set(";&|()"):
            out.append([])
        else:
            out[-1].append(token)
    return [command for command in out if command]


#: pytest's options whose value is the next word.
_VALUED: Final[frozenset[str]] = frozenset(
    {
        "-o", "-p", "-k", "-m", "-c", "-W", "-n", "-r", "--rootdir", "--ignore",
        "--ignore-glob", "--deselect", "--tb", "--maxfail", "--durations", "--junitxml",
        "--junit-xml", "--basetemp", "--confcutdir", "--log-level", "--timeout",
    }
)  # fmt: skip
_PYTHON: Final[re.Pattern[str]] = re.compile(r"python(?:3(?:\.\d+)?)?")


def _in_repo(workdir: str, word: str) -> str:
    """The repository path a word names from ``workdir``, or ``""`` if it can name none."""
    if not word or word.startswith(("-", "$", "/", "~")) or "${{" in workdir:
        return ""
    return posixpath.normpath(posixpath.join(workdir, word) if workdir else word)


def _python_in(path: str, files: frozenset[str]) -> bool:
    return (path in files and path.endswith(".py")) or any(
        p.startswith(f"{path}/") and p.endswith(".py") for p in files
    )


def code_imports(
    code: str, root: Path = ROOT, installed: Mapping[str, str] | None = None
) -> set[str]:
    """The repository files the imports of a piece of Python code can run, or none if it is not
    Python."""
    try:
        tree = ast.parse(textwrap.dedent(code))
    except SyntaxError:
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        for name in names:
            found.update(_module_files(name, root, installed))
    return found


#: pip's options whose value is the next word.
_PIP_VALUED: Final[frozenset[str]] = frozenset(
    {
        "-r", "--requirement", "-c", "--constraint", "-i", "--index-url", "--extra-index-url",
        "-f", "--find-links", "-t", "--target", "--prefix", "--root", "--platform",
        "--python-version", "--implementation", "--abi", "--only-binary", "--no-binary",
        "--upgrade-strategy", "--src", "--cache-dir", "--log", "--trusted-host", "--proxy",
        "--retries", "--timeout", "--exists-action", "--cert", "--client-cert",
        "--config-settings", "-C", "--progress-bar",
    }
)  # fmt: skip


def _bare(command: list[str]) -> list[str]:
    """A command's words without the variable assignments that lead it."""
    words = list(command)
    while words and re.fullmatch(r"[A-Za-z_]\w*=.*", words[0], re.DOTALL):
        words = words[1:]
    return words


def pip_installs(words: list[str]) -> list[str]:
    """What a ``pip install`` command installs by path or name, or nothing for another command."""
    head, rest = words[0].rsplit("/", 1)[-1], words[1:]
    if _PYTHON.fullmatch(head):
        while rest and rest[0].startswith("-") and rest[0] != "-m":
            rest = rest[2:] if rest[0] in ("-X", "-W") else rest[1:]
        if rest[:2] != ["-m", "pip"]:
            return []
        rest = rest[2:]
    elif not re.fullmatch(r"pip3?(?:\.\d+)?", head):
        return []
    if rest[:1] != ["install"]:
        return []
    targets: list[str] = []
    skip = False
    for arg in rest[1:]:
        if skip:
            skip = False
        elif arg.startswith("--editable="):
            targets.append(arg.split("=", 1)[1])
        elif arg.startswith("-"):
            skip = arg in _PIP_VALUED
        else:
            targets.append(arg)
    return targets


def installed_packages(
    folders: Iterable[str], files: frozenset[str], root: Path = ROOT
) -> dict[str, str]:
    """The top-level packages an install of each repository folder provides, as the folder's
    ``pyproject.toml`` tells setuptools to find them, each with its folder."""
    provided: dict[str, str] = {}
    for folder in sorted(folders):
        config = tomllib.loads((root / folder / "pyproject.toml").read_text(encoding="utf-8"))
        find = config.get("tool", {}).get("setuptools", {}).get("packages", {})
        include = find.get("find", {}).get("include") if isinstance(find, dict) else None
        if not isinstance(include, list) or not include:
            raise ValueError(f"{folder}/pyproject.toml: an install this check cannot read")
        depth = folder.count("/") + 2
        for path in files:
            parts = path.split("/")
            if (
                path.startswith(f"{folder}/")
                and len(parts) == depth + 1
                and parts[-1] == "__init__.py"
                and any(fnmatch.fnmatchcase(parts[-2], str(pattern)) for pattern in include)
            ):
                provided[parts[-2]] = folder
    return provided


@dataclass(frozen=True)
class Started:
    """What a workflow's run lines start: test paths, programs as spelled, repository files they
    name, repository folders they install, and what this check refuses to leave unfollowed."""

    tests: frozenset[str]
    programs: frozenset[str]
    named: frozenset[str]
    refused: tuple[str, ...]
    installed: frozenset[str] = frozenset()


def started(doc: dict[str, Any], files: frozenset[str], root: Path = ROOT) -> Started:
    """What the run lines of a workflow start, read as the shell reads them."""
    tests: set[str] = set()
    programs: set[str] = set()
    named: set[str] = set()
    refused: list[str] = []
    installed: set[str] = set()
    for workdir, line, _ in run_lines(doc):
        for command in commands(line):
            words = _bare(command)
            for target in pip_installs(words) if words else []:
                folder = _in_repo(workdir, target)
                if folder not in ("", ".") and f"{folder}/pyproject.toml" in files:
                    installed.add(folder)
    provided = installed_packages(installed, files, root)
    for workdir, line, heredoc in run_lines(doc):
        for command in commands(line):
            for word in command:
                for part in sorted({word, word.split("=", 1)[-1]}):
                    path = _in_repo(workdir, part)
                    if path in files:
                        named.add(path)
                        if path.endswith(".sh"):
                            refused.append(f"a run line starts {path}, which is not followed")
            words = _bare(command)
            if not words:
                continue
            head = words[0].rsplit("/", 1)[-1]
            if head != "pytest" and not _PYTHON.fullmatch(head):
                continue
            if workdir and posixpath.normpath(workdir) != ".":
                refused.append(f"Python runs in {workdir}, and is read from the root only")
                continue
            rest = words[1:]
            if head != "pytest":
                while rest and rest[0].startswith("-") and rest[0] not in ("-m", "-c", "-"):
                    rest = rest[2:] if rest[0] in ("-X", "-W") else rest[1:]
                if not rest:
                    continue
                if rest[0] in ("-c", "-"):
                    code = rest[1] if rest[0] == "-c" and len(rest) > 1 else heredoc
                    refused.extend(
                        f"inline Python imports {path}, which is not followed"
                        for path in sorted(code_imports(code, root, provided))
                    )
                    continue
                if rest[0] != "-m":
                    if rest[0] in files:
                        programs.add(rest[0])
                    continue
                if len(rest) < 2 or rest[1] != "pytest":
                    if len(rest) > 1 and _module_path(rest[1], root, provided) is not None:
                        programs.add(rest[1])
                    continue
                rest = rest[2:]
            skip = False
            for arg in rest:
                if skip:
                    skip = False
                elif arg.startswith("-"):
                    skip = arg in _VALUED
                elif (path := _in_repo("", arg.split("::", 1)[0])) and _python_in(path, files):
                    tests.add(path)
    return Started(
        frozenset(tests),
        frozenset(programs),
        frozenset(named),
        tuple(refused),
        frozenset(installed),
    )


def undeclared(held: Held, run: Started) -> list[str]:
    """Each difference between what a held workflow declares and what its run lines start."""
    out: list[str] = [
        f"pytest runs {test}, which HELD does not declare"
        for test in sorted(run.tests)
        if not any(test == e or test.startswith(f"{e}/") for e in held.tests)
    ]
    out.extend(
        f"a run line starts {program}, which HELD does not declare"
        for program in sorted(run.programs - set(held.programs))
    )
    out.extend(
        f"HELD declares {entry}, which no run line gives pytest"
        for entry in held.tests
        if entry not in run.tests
    )
    out.extend(
        f"HELD declares {entry}, which no run line starts"
        for entry in held.programs
        if entry not in run.programs
    )
    out.extend(run.refused)
    return out


# -- the closure ---------------------------------------------------------------------------------


def _parents(path: str, name: str, files: frozenset[str]) -> set[str]:
    """``name`` in each folder from the root down to ``path``'s own, where it is tracked."""
    parts = path.split("/")[:-1]
    return {
        candidate
        for depth in range(len(parts) + 1)
        if (candidate := "/".join([*parts[:depth], name])) in files
    }


def resolve(
    entry: str,
    files: frozenset[str],
    root: Path = ROOT,
    installed: Mapping[str, str] | None = None,
) -> set[str]:
    """The repository files an entry names: a file; every Python file under a folder (a path that
    is not a file, or ends with ``/``); or a dotted module, with each package initializer Python
    runs before it, and a package's ``__main__``."""
    if "/" in entry or entry.endswith((".py", ".sh")):
        path = entry.rstrip("/")
        if path in files and not entry.endswith("/"):
            return {path}
        inside = {p for p in files if p.startswith(f"{path}/") and p.endswith(".py")}
        if not inside:
            raise ValueError(f"{entry} names no tracked file")
        return inside
    if _module_path(entry, root, installed) is None:
        raise ValueError(f"{entry} names no tracked module")
    found = set(_module_files(entry, root, installed))
    main = f"{entry.replace('.', '/')}/__main__.py"
    if main in files:
        found.add(main)
    return found


def entry_files(held: Held, files: frozenset[str], root: Path = ROOT) -> set[str]:
    """The files a held workflow's entries start from, with what pytest loads around a test."""
    found: set[str] = set()
    tests = [*held.tests, *(held.runner(root) if held.runner else [])]
    for entry in tests:
        for path in resolve(entry, files, root):
            found |= {path} | _parents(path, "conftest.py", files)
            found |= _parents(path, "__init__.py", files)
    if tests and PYTEST_CONFIG in files:
        found.add(PYTEST_CONFIG)
    for entry in held.programs:
        found |= resolve(entry, files, root)
    return found


def literals_started(
    path: str,
    source: str,
    files: frozenset[str],
    root: Path = ROOT,
    unstarted: tuple[str, ...] = (),
    installed: Mapping[str, str] | None = None,
) -> set[str]:
    """What a child process started from the file at ``path`` can run, by the literals it holds:
    the imports of each string that parses as Python (an f-string's fields read as names), each
    dotted name of a repository module but those listed as ``unstarted``, and each ``.py`` name of
    a repository file, from the root or beside the file."""
    found: set[str] = set()
    beside = posixpath.dirname(path)
    for node in ast.walk(ast.parse(source)):
        text: str | None = None
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        elif isinstance(node, ast.JoinedStr):
            text = "".join(
                part.value
                if isinstance(part, ast.Constant) and isinstance(part.value, str)
                else "_"
                for part in node.values
            )
        if text is None:
            continue
        if text.endswith(".py"):
            found |= {text, posixpath.normpath(posixpath.join(beside, text))} & files
        elif re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", text):
            if text not in unstarted and _module_path(text, root, installed) is not None:
                found.update(_module_files(text, root, installed))
        elif "import" in text:
            found |= code_imports(text, root, installed)
    return found


def dynamic_targets() -> dict[str, tuple[str, ...]]:
    return {site: listed.targets() for site, listed in DYNAMIC.items()}


def closure(
    start: Iterable[str],
    files: frozenset[str],
    root: Path = ROOT,
    dynamic: Mapping[str, tuple[str, ...]] | None = None,
    spawners: Mapping[str, Spawner] = SPAWNERS,
    installed: Mapping[str, str] | None = None,
) -> tuple[set[str], list[str]]:
    """Every file ``start`` can run, to a fixed point, and each import no literal settles, or file
    that starts Python, that the tables do not list as it is."""
    targets = dynamic_targets() if dynamic is None else dynamic
    found = set(start)
    problems: set[str] = set()
    while True:
        python = sorted(path for path in found if path.endswith(".py"))
        new: set[str] = set()
        for edge in imported_but_unscanned(python, root, installed):
            source, target = edge.split(" -> ", 1)
            if "literals do not settle" not in target:
                new.add(target)
            elif source in targets:
                for name in targets[source]:
                    new |= resolve(name, files, root, installed)
            else:
                problems.add(f"{source}: an import no literal settles, not in DYNAMIC")
        for path in python:
            text = (root / path).read_text(encoding="utf-8")
            count = text.count("sys.executable")
            if not count:
                continue
            listed = spawners.get(path)
            if listed is None or listed.count != count:
                said = "nothing" if listed is None else f"{listed.count}"
                problems.add(f"{path}: names sys.executable {count} times; SPAWNERS says {said}")
                continue
            new |= literals_started(path, text, files, root, listed.unstarted, installed)
            for entry in listed.targets:
                new |= resolve(entry, files, root, installed)
        new -= found
        if not new:
            return found, sorted(problems)
        found |= new


def sums_named(sums: str, base: str = "", root: Path = ROOT) -> set[str]:
    """Every file a sums list names, read from ``base`` as its checker reads it."""
    named: set[str] = set()
    for line in (root / sums).read_text(encoding="utf-8").splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            name = parts[1].strip().lstrip("*")
            named.add(posixpath.join(base, name) if base else name)
    return named


def checked_everywhere(root: Path = ROOT) -> set[str]:
    """Every file a sums list in :data:`CHECKED_EVERYWHERE` names."""
    return set().union(*(sums_named(sums, base, root) for sums, base in CHECKED_EVERYWHERE.items()))


# -- the filter ----------------------------------------------------------------------------------

#: The pattern syntax read here: a leading ``!``, ``**`` and ``*``. Anything else is refused,
#: so a pattern this reader would misread cannot pass.
_UNREAD: Final[re.Pattern[str]] = re.compile(r"[?\[\]{}+@()]|.!")


def selected(path: str, kind: str, patterns: Iterable[str]) -> bool:
    """Whether a change to ``path`` runs the event, by GitHub's rule: the last pattern that
    matches decides, and a ``!`` pattern excludes. Under ``paths-ignore`` a selected path is
    ignored."""
    chosen = False
    for pattern in patterns:
        if _UNREAD.search(pattern):
            raise ValueError(f"a path pattern this check cannot read: {pattern!r}")
        if pattern.startswith("!"):
            if matches(path, pattern[1:]):
                chosen = False
        elif matches(path, pattern):
            chosen = True
    return chosen if kind == "paths" else not chosen


def missed(name: str, doc: dict[str, Any], files: Iterable[str], exempt: set[str]) -> list[str]:
    """Each file a filtered event of the workflow does not run on, with the event."""
    out: list[str] = []
    own = f"{WORKFLOWS}/{name}"
    for event, (kind, patterns) in sorted(filters(doc).items()):
        for path in sorted({own, *files} - exempt):
            if not selected(path, kind, patterns):
                out.append(f"{name} {event}: {path}")
    return out


# -- the gate ------------------------------------------------------------------------------------


def path_filtered(root: Path = ROOT) -> set[str]:
    return {
        path.name
        for path in (root / WORKFLOWS).iterdir()
        if path.suffix in (".yml", ".yaml") and filters(workflow(path.name, root))
    }


@functools.cache
def held_closure(name: str) -> tuple[frozenset[str], tuple[str, ...]]:
    """A held workflow's closure, the files its run lines name and the configuration of each
    folder they install included, and its problems."""
    files = tracked()
    run = started(workflow(name), files)
    provided = installed_packages(run.installed, files)
    found, problems = closure(entry_files(HELD[name], files), files, installed=provided)
    found |= run.named | {f"{folder}/pyproject.toml" for folder in run.installed}
    return frozenset(found & files), tuple(problems)


def test_every_path_filtered_workflow_is_held_or_listed() -> None:
    filtered = path_filtered()
    assert len(filtered) >= 10, f"only {len(filtered)} path-filtered workflows read"
    assert not set(HELD) & set(NOT_HELD)
    assert filtered == set(HELD) | set(NOT_HELD), (
        f"neither held nor listed: {sorted(filtered - set(HELD) - set(NOT_HELD))}; "
        f"listed but not path-filtered: {sorted((set(HELD) | set(NOT_HELD)) - filtered)}"
    )


@pytest.mark.parametrize("name", sorted(HELD))
def test_each_held_workflow_declares_exactly_what_its_run_lines_start(name: str) -> None:
    differences = undeclared(HELD[name], started(workflow(name), tracked()))
    assert not differences, f"{name}: {differences}"


@pytest.mark.parametrize("name", sorted(HELD))
def test_each_held_workflow_runs_on_every_file_its_jobs_run(name: str) -> None:
    found, problems = held_closure(name)
    assert not problems, f"{name}: {list(problems)}"
    doc = workflow(name)
    lost = missed(name, doc, found, checked_everywhere())
    pinned = sorted(
        f"{name} {event}: {path}" for event in filters(doc) for path in FROZEN.get(name, {})
    )
    assert lost == pinned, (
        f"{name}'s trigger misses {len(lost)} files its jobs run (F-93); {len(pinned)} pinned:\n"
        + "\n".join(sorted(set(lost) ^ set(pinned)))
    )


def test_each_listed_site_is_still_as_read() -> None:
    stale: list[str] = []
    for site, listed in sorted(DYNAMIC.items()):
        path, line = site.rsplit(":", 1)
        lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
        if int(line) > len(lines) or lines[int(line) - 1].strip() != listed.text:
            stale.append(f"{site}: the line is no longer {listed.text!r}")
        stale.extend(
            f"{site}: {target} is no module"
            for target in listed.targets()
            if _module_path(target) is None
        )
    files = tracked()
    reached = set().union(*(held_closure(name)[0] for name in HELD))
    for path, spawner in sorted(SPAWNERS.items()):
        if path not in reached:
            stale.append(f"{path}: in SPAWNERS, and in no held workflow's closure")
            continue
        count = (ROOT / path).read_text(encoding="utf-8").count("sys.executable")
        if count != spawner.count:
            stale.append(f"{path}: names sys.executable {count} times, not {spawner.count}")
        for entry in spawner.targets:
            try:
                resolve(entry, files)
            except ValueError as refused:
                stale.append(f"{path}: {refused}")
    blind = sums_named(BLIND)
    stale.extend(
        f"{name} is in FROZEN but not blind-listed"
        for name in FROZEN
        if f"{WORKFLOWS}/{name}" not in blind
    )
    # A name read from the wrong folder would exempt nothing, silently: every name must be a file.
    for sums, base in {**CHECKED_EVERYWHERE, BLIND: ""}.items():
        named = sums_named(sums, base)
        if len(named) < 3:
            stale.append(f"{sums}: only {len(named)} names read")
        stale.extend(f"{sums} names {name}, which is not tracked" for name in sorted(named - files))
    if "[tool.pytest.ini_options]" not in (ROOT / PYTEST_CONFIG).read_text(encoding="utf-8"):
        stale.append(f"{PYTEST_CONFIG} holds no pytest configuration")
    stale.extend(
        f"{other} is tracked, and pytest may read it first"
        for other in ("pytest.ini", "tox.ini", "setup.cfg")
        if other in files
    )
    assert not stale, f"tables that no longer hold: {stale}"


# -- planted faults ------------------------------------------------------------------------------


def _plant(root: Path, files: dict[str, str]) -> frozenset[str]:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8", newline="\n")
    return frozenset(files)


def _flow(*patterns: str, run: str = "python -m pytest tests/a -q \\\n  -p x\n") -> dict[str, Any]:
    steps = "".join(f"          {line}\n" for line in run.splitlines())
    text = (
        "on:\n  pull_request:\n    paths:\n"
        + "".join(f'      - "{p}"\n' for p in patterns)
        + "jobs:\n  t:\n    steps:\n      - run: |\n"
        + steps
    )
    loaded = yaml.safe_load(text)
    assert isinstance(loaded, dict)
    return loaded


def test_a_file_the_tests_import_outside_the_trigger_is_named(tmp_path: Path) -> None:
    files = _plant(
        tmp_path,
        {
            "conftest.py": "",
            PYTEST_CONFIG: "[tool.pytest.ini_options]\n",
            "tests/a/test_x.py": "from lib.core import y\n",
            "lib/__init__.py": "",
            "lib/core.py": "import lib.extra\n",
            "lib/extra.py": "",
        },
    )
    start = entry_files(Held(tests=("tests/a",)), files, tmp_path)
    assert start == {"conftest.py", PYTEST_CONFIG, "tests/a/test_x.py"}
    found, problems = closure(start, files, tmp_path, {}, {})
    assert problems == []
    assert found == {*start, "lib/__init__.py", "lib/core.py", "lib/extra.py"}
    doc = _flow("tests/**", "lib/core.py", ".github/workflows/x.yml")
    assert missed("x.yml", doc, found, set()) == [
        "x.yml pull_request: conftest.py",
        "x.yml pull_request: lib/__init__.py",
        "x.yml pull_request: lib/extra.py",
        f"x.yml pull_request: {PYTEST_CONFIG}",
    ]
    whole = _flow("tests/**", "lib/**", "conftest.py", PYTEST_CONFIG, ".github/workflows/x.yml")
    assert missed("x.yml", whole, found, set()) == []
    # A file the seal checks hold on every pull request needs no trigger.
    assert missed("x.yml", _flow("tests/**", ".github/workflows/x.yml"), found, found) == []


def test_a_negated_pattern_and_an_ignore_list_are_read_as_github_reads_them() -> None:
    assert selected("lib/a.py", "paths", ["lib/**"])
    assert not selected("lib/a.py", "paths", ["lib/**", "!lib/a.py"])
    assert selected("lib/a.py", "paths", ["lib/**", "!lib/a.py", "lib/*.py"])
    assert not selected("lib/a.py", "paths-ignore", ["lib/**"])
    assert selected("lib/a.py", "paths-ignore", ["docs/**"])
    assert not selected("lib/sub/a.py", "paths", ["lib/*"])
    for unread in ("lib/?.py", "lib/[ab].py", "lib/{a,b}.py", "lib/a!.py"):
        with pytest.raises(ValueError, match="cannot read"):
            selected("lib/a.py", "paths", [unread])


def test_a_workflow_that_does_not_run_on_its_own_file_is_named() -> None:
    assert missed("x.yml", _flow("tests/**"), [], set()) == [
        "x.yml pull_request: .github/workflows/x.yml"
    ]


def test_an_import_no_literal_settles_must_be_listed(tmp_path: Path) -> None:
    files = _plant(
        tmp_path,
        {
            "tests/a/test_x.py": "import importlib\nimportlib.import_module(NAME)\n",
            "lib/__init__.py": "",
            "lib/b.py": "",
        },
    )
    start = entry_files(Held(tests=("tests/a",)), files, tmp_path)
    assert closure(start, files, tmp_path, {}, {}) == (
        start,
        ["tests/a/test_x.py:2: an import no literal settles, not in DYNAMIC"],
    )
    found, problems = closure(start, files, tmp_path, {"tests/a/test_x.py:2": ("lib.b",)}, {})
    assert problems == []
    assert found == {*start, "lib/__init__.py", "lib/b.py"}


def test_a_child_python_must_be_listed_and_what_it_can_run_is_followed(tmp_path: Path) -> None:
    files = _plant(
        tmp_path,
        {
            "tests/a/test_x.py": (
                "import subprocess, sys\n"
                "CODE = 'import lib.coded'\n"
                "def test() -> None:\n"
                "    subprocess.run([sys.executable, '-m', 'lib.moduled'])\n"
                "    subprocess.run([sys.executable, 'lib/pathed.py'])\n"
                "    subprocess.run([sys.executable, '-c', f'import lib.formatted; {CODE}'])\n"
                "    subprocess.run(\n"
                "        [sys.executable, HERE / 'beside.py', ROOT / 'lib' / 'parts.py']\n"
                "    )\n"
            ),
            "tests/a/beside.py": "",
            "lib/__init__.py": "",
            "lib/coded.py": "",
            "lib/moduled.py": "",
            "lib/pathed.py": "",
            "lib/formatted.py": "",
            "lib/parts.py": "",
        },
    )
    start = entry_files(Held(tests=("tests/a/test_x.py",)), files, tmp_path)
    assert start == {"tests/a/test_x.py"}
    found, problems = closure(start, files, tmp_path, {}, {})
    assert problems == ["tests/a/test_x.py: names sys.executable 4 times; SPAWNERS says nothing"]
    assert found == start
    stale = {"tests/a/test_x.py": Spawner(3, (), "a stale count")}
    assert closure(start, files, tmp_path, {}, stale)[1] == [
        "tests/a/test_x.py: names sys.executable 4 times; SPAWNERS says 3"
    ]
    by_literals = {"tests/a/test_x.py": Spawner(4, (), "literals only")}
    found, problems = closure(start, files, tmp_path, {}, by_literals)
    assert problems == []
    assert found - start == {
        "lib/__init__.py", "lib/coded.py", "lib/moduled.py", "lib/pathed.py", "lib/formatted.py",
        "tests/a/beside.py",
    }  # fmt: skip
    listed = {"tests/a/test_x.py": Spawner(4, ("lib/parts.py",), "a path of parts")}
    assert "lib/parts.py" in closure(start, files, tmp_path, {}, listed)[0]


def test_the_run_lines_are_read_as_the_shell_reads_them(tmp_path: Path) -> None:
    files = _plant(
        tmp_path,
        {
            "tests/a/test_x.py": "",
            "tests/b/test_y.py": "",
            "tools/run.py": "",
            "tools/pkg/__init__.py": "",
            "tools/pkg/__main__.py": "",
            "tools/go.sh": "",
            "reqs.txt": "",
            "lib/__init__.py": "",
        },
    )
    run = (
        "pip install -r reqs.txt && PYTHONPATH=. python -I -X utf8 -m pytest tests/a/ \\\n"
        "  tests/b/test_y.py::test_one -k 'not slow' -o addopts=-q -p no:cacheprovider\n"
        "python -m tools.pkg --out x.json & python tools/run.py; python -m pip install pytest\n"
        "bash tools/go.sh  # a shell script\n"
        "python - <<'PY'\n"
        "import lib\n"
        "PY\n"
        "python -c 'import json'\n"
    )
    seen = started(_flow("**", run=run), files, tmp_path)
    assert seen.tests == {"tests/a", "tests/b/test_y.py"}
    assert seen.programs == {"tools.pkg", "tools/run.py"}
    assert seen.named == {"reqs.txt", "tools/run.py", "tools/go.sh"}
    assert seen.refused == (
        "a run line starts tools/go.sh, which is not followed",
        "inline Python imports lib/__init__.py, which is not followed",
    )
    elsewhere = yaml.safe_load(
        "on: push\njobs:\n  t:\n    defaults:\n      run:\n        working-directory: web\n"
        "    steps:\n      - run: python -m pytest tests\n"
    )
    assert started(elsewhere, files, tmp_path).refused == (
        "Python runs in web, and is read from the root only",
    )


def test_a_package_installed_from_the_tree_is_followed_where_the_install_puts_it(
    tmp_path: Path,
) -> None:
    files = _plant(
        tmp_path,
        {
            "tests/a/test_x.py": "import shared.core\n",
            "pkgs/pyproject.toml": '[tool.setuptools.packages.find]\ninclude = ["shared*"]\n',
            "pkgs/shared/__init__.py": "",
            "pkgs/shared/core.py": "from shared import extra\nfrom . import near\n",
            "pkgs/shared/extra.py": "",
            "pkgs/shared/near.py": "",
            "pkgs/tests/__init__.py": "",
        },
    )
    run = "python -m pip install -r pkgs/requirements.txt -e pkgs/\npython -m pytest tests/a\n"
    seen = started(_flow("**", run=run), files, tmp_path)
    assert seen.installed == {"pkgs"}
    installed = installed_packages(seen.installed, files, tmp_path)
    assert installed == {"shared": "pkgs"}
    start = entry_files(Held(tests=("tests/a",)), files, tmp_path)
    assert closure(start, files, tmp_path, {}, {})[0] == start
    found, problems = closure(start, files, tmp_path, {}, {}, installed)
    assert problems == []
    assert found - start == {
        "pkgs/shared/__init__.py", "pkgs/shared/core.py", "pkgs/shared/extra.py",
        "pkgs/shared/near.py",
    }  # fmt: skip
    # Python searches the root first: a package of the same name there wins.
    _plant(tmp_path, {"shared/__init__.py": "", "shared/core.py": ""})
    assert _module_path("shared.core", tmp_path, installed) == "shared/core.py"
    unread = _plant(tmp_path, {"other/pyproject.toml": "[project]\n"})
    with pytest.raises(ValueError, match="cannot read"):
        installed_packages({"other"}, unread, tmp_path)


def test_a_declared_entry_and_a_started_one_must_agree() -> None:
    run = Started(
        frozenset({"tests/a", "tests/c/test_z.py"}), frozenset({"tools.pkg"}), frozenset(), ()
    )
    assert undeclared(Held(tests=("tests/a", "tests/c"), programs=("tools.pkg",)), run) == [
        "HELD declares tests/c, which no run line gives pytest"
    ]
    assert undeclared(Held(tests=("tests/a",), programs=("tools.other",)), run) == [
        "pytest runs tests/c/test_z.py, which HELD does not declare",
        "a run line starts tools.pkg, which HELD does not declare",
        "HELD declares tools.other, which no run line starts",
    ]
    exact = Held(tests=("tests/a", "tests/c/test_z.py"), programs=("tools.pkg",))
    assert undeclared(exact, run) == []


def test_an_entry_that_names_nothing_is_refused(tmp_path: Path) -> None:
    files = _plant(tmp_path, {"tests/a/test_x.py": "", "scripts/run.py": ""})
    with pytest.raises(ValueError, match="names no tracked file"):
        entry_files(Held(tests=("tests/b",)), files, tmp_path)
    with pytest.raises(ValueError, match="names no tracked module"):
        entry_files(Held(programs=("scripts.walk",)), files, tmp_path)
    assert entry_files(Held(programs=("scripts.run",)), files, tmp_path) == {"scripts/run.py"}
    assert resolve("tests/", files, tmp_path) == {"tests/a/test_x.py"}
