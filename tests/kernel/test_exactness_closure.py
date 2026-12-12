"""Everything the browser runs gives the same bits on every platform (truth session 8, F-71).

The release world's guard (``tests/kernel/release/test_exactness.py``, F-36) scans one directory,
``synapse_kernel/release/``. The browser runs more than that: the composition, the analysis, the
bench, and session 8's new modules. Finding F-71 showed why a directory is the wrong unit: the
composition reaches ``math.log`` through ``synapse_kernel/policies/sentinel.py``, a legacy module
outside every challenger directory. So this guard scans the **import closure** of the browser's
entry points, computed by importing them in a fresh interpreter, plus the two challenger and proof
trees whole, plus every module of the new code.

What it refuses, anywhere in that set:

* a function whose bits may differ between platforms or library builds: libm's transcendental
  functions through ``math``, ``cmath`` or numpy (``exp``, ``log``, ``sin``, ...; ``sqrt``,
  ``floor``, ``ceil``, ``ldexp``, ``frexp`` and ``fsum`` are exact and allowed), the built-in
  ``pow`` with two arguments, and ``**`` unless both operands are integer literals or the left one
  is an exact ``Decimal`` or ``Fraction``;
* a random generator: ``numpy.random``, the ``random`` module, ``secrets``, and the
  ``statistics`` module (its normal distribution differs across platforms, F-54);
* the built-in ``sum()``, whose float result changed in Python 3.12 (Neumaier summation, checked
  in the 3.12 What's New): the native run is CPython 3.11 and Pyodide is 3.14. New code uses
  ``math.fsum`` or exact types.

A frozen line cannot change, so a frozen site stays only if :data:`ALLOWED` names it by path,
line and exact text, with the reason it is safe. An entry whose line no longer holds its text, or
whose site no longer offends, fails too: the allowlist cannot rot. New code
(:data:`NEW_CODE`) gets no allowlist at all.

What an AST guard cannot see: numpy's float reductions (``np.sum`` and its relatives), whose
summation order is an implementation detail. The browser parity checks compare those results bit
for bit instead (truth session 8, stage A).
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

ROOT: Final[Path] = Path(__file__).resolve().parents[2]

#: What the browser imports to compute (truth session 8): the bench's digests, the release world,
#: freeze W's run-time check, the composition with every decider, and the analysis.
ENTRIES: Final[tuple[str, ...]] = (
    "scripts.kernel.bench",
    "synapse_kernel.release.harness",
    "synapse_kernel.release.integrity",
    "synapse_kernel.challengers.registry",
    # The registry imports the composition inside ``build`` (a deferred import), so it is named.
    "synapse_kernel.challengers.composition",
    "synapse_kernel.proof.analysis",
)
#: Trees scanned whole, whether or not an entry imports every module in them.
TREES: Final[tuple[str, ...]] = ("synapse_kernel/challengers", "synapse_kernel/proof")
#: Session 8's new code: scanned whole once it exists, with no allowlist.
NEW_CODE: Final[tuple[str, ...]] = ("synapse_web", "synapse_contest", "scripts/web")

#: Functions whose results libm, the C runtime or numpy may round differently by platform.
TRANSCENDENTAL: Final[frozenset[str]] = frozenset(
    {
        "exp",
        "exp2",
        "expm1",
        "log",
        "log1p",
        "log2",
        "log10",
        "logaddexp",
        "logaddexp2",
        "pow",
        "power",
        "float_power",
        "cbrt",
        "hypot",
        "lgamma",
        "gamma",
        "erf",
        "erfc",
        "sin",
        "cos",
        "tan",
        "asin",
        "acos",
        "atan",
        "atan2",
        "arcsin",
        "arccos",
        "arctan",
        "arctan2",
        "sinh",
        "cosh",
        "tanh",
        "asinh",
        "acosh",
        "atanh",
        "arcsinh",
        "arccosh",
        "arctanh",
    }
)
NUMERIC_MODULES: Final[frozenset[str]] = frozenset({"math", "cmath", "np", "numpy"})
FORBIDDEN_MODULES: Final[frozenset[str]] = frozenset(
    {"random", "secrets", "statistics", "numpy.random"}
)
EXACT_TYPES: Final[frozenset[str]] = frozenset({"Decimal", "Fraction"})

#: Frozen sites that offend in form but not in fact: ``(path, line) -> (exact text, reason)``.
#: Measured on ``main`` at ``2bae2aa`` (truth session 8): these seven are every offence in the
#: scanned set, and every one is frozen (freeze W or freeze C).
ALLOWED: Final[dict[tuple[str, int], tuple[str, str]]] = {
    ("synapse_kernel/challengers/surge.py", 98): (
        "ITEM_CAP: Final[float] = 2.0**256",
        "an exact power of two, folded when compiled; equals math.ldexp(1.0, 256), asserted below",
    ),
    ("synapse_kernel/policies/sentinel.py", 118): (
        "q = math.sqrt(-2 * math.log(p))",
        "inverse_normal's lower tail (p < 0.02425); the composition's only inputs, 8/9 and 0.38, "
        "are central, where it uses + - * / alone, asserted below (F-71)",
    ),
    ("synapse_kernel/policies/sentinel.py", 123): (
        "q = math.sqrt(-2 * math.log(1 - p))",
        "inverse_normal's upper tail (p > 0.97575); never reached, as line 118 (F-71)",
    ),
    ("synapse_kernel/proof/analysis.py", 270): (
        "rng = np.random.Generator(np.random.PCG64(seed))",
        "the bootstrap's generator draws integers() only, in NEP 19's stable set, and "
        "assert_stream_pinned refuses any stream but GOLDEN_DIGEST's before the analysis runs",
    ),
    ("synapse_kernel/release/harness.py", 139): (
        "replicates = sum(len(group) for group in groups)",
        "a sum of integers: exact",
    ),
    ("synapse_kernel/release/rng.py", 44): (
        "_TWO_POW_MINUS_53: Final[float] = 2.0**-53",
        "an exact power of two, folded when compiled; equals math.ldexp(1.0, -53), asserted below",
    ),
    ("synapse_kernel/release/world.py", 71): (
        "return sum((Fraction(str(v)) for v in values), Fraction(0)) / len(values)",
        "a sum of Fractions: exact",
    ),
}


@dataclass(frozen=True)
class Offence:
    """One forbidden construct: where, what kind, and the source line as written."""

    path: str
    line: int
    kind: str
    text: str


def _base_name(node: ast.expr) -> str:
    """The leftmost name of an attribute chain (``np`` for ``np.random.default_rng``)."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else ""


def _chain(node: ast.expr) -> list[str]:
    """Every name of an attribute chain, leftmost first."""
    names: list[str] = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        names.append(node.id)
    return names[::-1]


def _is_int_literal(node: ast.expr) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        node = node.operand
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, int)
        and not isinstance(node.value, bool)
    )


def _exact_type(node: ast.expr) -> str | None:
    """``Decimal`` or ``Fraction`` when ``node`` is a call constructing one, else ``None``."""
    if isinstance(node, ast.Call):
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        return name if name in EXACT_TYPES else None
    return None


def _exact_power(node: ast.BinOp) -> bool:
    """Whether ``a ** b`` stays exact: integers both, a ``Decimal`` (libmpdec, the same bits
    everywhere), or a ``Fraction`` to an integer power. ``Fraction(2) ** 0.3`` is computed as
    ``float(a) ** b`` (CPython's ``Fraction.__pow__``), a libm power, so it is not exempt."""
    if _is_int_literal(node.left) and _is_int_literal(node.right):
        return True
    kind = _exact_type(node.left)
    return kind == "Decimal" or (kind == "Fraction" and _is_int_literal(node.right))


def _numeric_names(tree: ast.Module) -> frozenset[str]:
    """The names a module binds to ``math``, ``cmath`` or ``numpy``, aliases included
    (``import math as m``), beside the usual ``np``."""
    names = set(NUMERIC_MODULES)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in {"math", "cmath", "numpy"}:
                    names.add(alias.asname or alias.name)
    return frozenset(names)


def _pow_is_two_argument(call: ast.Call) -> bool:
    """Whether a built-in ``pow`` call is ``pow(base, exp)``: arguments resolved positionally and
    by keyword. ``pow(3, 5, mod=7)`` is modular integer arithmetic and exact; an unresolvable
    ``**kwargs`` is treated as a two-argument power."""
    keywords = {k.arg for k in call.keywords}
    if None in keywords:
        return True
    has_mod = len(call.args) >= 3 or "mod" in keywords
    return not has_mod and len(call.args) + len(keywords) >= 2


def scan(source: str, path: str) -> list[Offence]:
    """Every forbidden construct in one module's source."""
    tree = ast.parse(source, filename=path)
    lines = source.splitlines()
    found: list[Offence] = []
    numeric = _numeric_names(tree)

    def add(node: ast.AST, kind: str) -> None:
        line = getattr(node, "lineno", 0)
        text = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        found.append(Offence(path, line, kind, text))

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            chain = _chain(node)
            if node.attr in TRANSCENDENTAL and _base_name(node) in numeric:
                add(node, f"libm {'.'.join(chain)}")
            elif len(chain) == 2 and chain[0] in numeric and chain[1] == "random":
                # The ``np.random`` node itself: every ``np.random.<anything>`` contains it.
                add(node, "numpy.random")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in FORBIDDEN_MODULES:
                    add(node, f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module in FORBIDDEN_MODULES:
                add(node, f"from {module}")
            elif module in {"math", "cmath", "numpy"}:
                if any(a.name == "*" for a in node.names):
                    add(node, f"from {module} import * (hides which functions are called)")
                bad = [a.name for a in node.names if a.name in TRANSCENDENTAL | {"random"}]
                if bad:
                    add(node, f"from {module} import {', '.join(bad)}")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if not _exact_power(node):
                add(node, "** (libm pow on a float)")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "sum":
                add(node, "built-in sum()")
            elif node.func.id == "pow" and _pow_is_two_argument(node):
                add(node, "built-in pow() (libm on floats)")
    return found


def closure() -> list[str]:
    """The repository modules the entry points import, as ``/`` paths relative to the root.

    Computed in a fresh, isolated interpreter (``-I``, so no environment variable or current
    folder changes the answer), with only the repository root added to its path.
    """
    code = (
        "import importlib, json, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "for name in sys.argv[2:]:\n"
        "    importlib.import_module(name)\n"
        "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values())"
        " if getattr(m, '__file__', None)})))\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, str(ROOT), *ENTRIES],
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    out: list[str] = []
    for name in json.loads(done.stdout):
        path = Path(name).resolve()
        try:
            rel = path.relative_to(ROOT)
        except ValueError:
            continue
        parts = rel.parts
        if path.suffix != ".py" or "site-packages" in parts or parts[0].startswith((".", "venv")):
            continue
        out.append(rel.as_posix())
    return sorted(out)


def scanned_paths() -> list[str]:
    """The closure, the two trees whole, and every module of the new code that exists."""
    paths = set(closure())
    for folder in (*TREES, *NEW_CODE):
        base = ROOT / folder
        if base.is_dir():
            paths.update(p.relative_to(ROOT).as_posix() for p in base.rglob("*.py"))
    return sorted(paths)


def offences(paths: Iterable[str]) -> list[Offence]:
    """Every offence in the given modules, read as git stores them (CRLF read as LF)."""
    found: list[Offence] = []
    for rel in paths:
        source = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        found.extend(scan(source, rel))
    return found


Allowlist = dict[tuple[str, int], tuple[str, str]]


def unallowed(found: Iterable[Offence], allowed: Allowlist = ALLOWED) -> list[Offence]:
    """Offences no allowlist entry covers; new code is never covered."""
    return [
        o
        for o in found
        if (o.path, o.line) not in allowed
        or allowed[(o.path, o.line)][0] != o.text
        or o.path.startswith(tuple(f"{folder}/" for folder in NEW_CODE))
    ]


def stale(
    found: Iterable[Offence],
    read_line: Callable[[str, int], str],
    allowed: Allowlist = ALLOWED,
) -> list[str]:
    """Allowlist entries whose line no longer holds their text, or no longer offends."""
    sites = {(o.path, o.line) for o in found}
    problems: list[str] = []
    for (path, line), (text, _reason) in sorted(allowed.items()):
        if read_line(path, line) != text:
            problems.append(f"{path}:{line} no longer reads {text!r}")
        elif (path, line) not in sites:
            problems.append(f"{path}:{line} no longer offends; remove its entry")
    return problems


def _read_line(path: str, line: int) -> str:
    lines = (ROOT / path).read_bytes().replace(b"\r\n", b"\n").decode("utf-8").splitlines()
    return lines[line - 1].strip() if 0 < line <= len(lines) else ""


def _is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _runtime_imports(tree: ast.Module) -> list[ast.Import | ast.ImportFrom]:
    """Every import a module can execute: deferred ones included, ``TYPE_CHECKING`` ones not."""
    found: list[ast.Import | ast.ImportFrom] = []

    def visit(nodes: Sequence[ast.AST]) -> None:
        for node in nodes:
            if isinstance(node, ast.Import | ast.ImportFrom):
                found.append(node)
                continue
            if isinstance(node, ast.If) and _is_type_checking(node.test):
                visit(node.orelse)
                continue
            for field in ("body", "orelse", "finalbody", "handlers", "cases"):
                children = getattr(node, field, None)
                if isinstance(children, list):
                    visit(children)

    visit(tree.body)
    return found


def _module_path(name: str, root: Path = ROOT) -> str | None:
    """The repository file a dotted module name loads, or ``None`` outside the repository."""
    if not name or any(not part.isidentifier() for part in name.split(".")):
        return None
    base = root.joinpath(*name.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate.relative_to(root).as_posix()
    return None


#: Calls that import a module named by a string: ``importlib.import_module``, ``__import__``,
#: ``runpy.run_module`` (a dotted name) and ``runpy.run_path`` (a file path).
DYNAMIC_IMPORTS: Final[frozenset[str]] = frozenset(
    {"import_module", "__import__", "run_module", "run_path"}
)


def _dynamic_imports(tree: ast.Module) -> list[tuple[ast.Call, str, str | None]]:
    """Every call that imports by name: ``(call, function, literal target or None)``."""
    out: list[tuple[ast.Call, str, str | None]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        if name not in DYNAMIC_IMPORTS:
            continue
        first = node.args[0] if node.args else None
        literal = first.value if isinstance(first, ast.Constant) else None
        out.append((node, name, literal if isinstance(literal, str) else None))
    return out


def imported_but_unscanned(paths: Iterable[str], root: Path = ROOT) -> list[str]:
    """Repository modules a scanned module can import that the scan does not cover.

    Import statements count wherever they are (deferred ones inside functions included, those
    under ``TYPE_CHECKING`` not), and so do calls that import by name: a literal target must be
    scanned, and a target that is not a literal cannot be checked, so it is reported itself.
    """
    scanned = set(paths)
    missing: set[str] = set()
    for rel in scanned:
        source = (root / rel).read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        tree = ast.parse(source, filename=rel)
        package = rel.rsplit("/", 1)[0].replace("/", ".")
        for node in _runtime_imports(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                module = node.module or ""
                if node.level:
                    parent = package.rsplit(".", node.level - 1)[0] if node.level > 1 else package
                    module = f"{parent}.{module}" if module else parent
                names = [module, *(f"{module}.{alias.name}" for alias in node.names)]
            for name in names:
                target = _module_path(name, root)
                if target is not None and target not in scanned:
                    missing.add(f"{rel} -> {target}")
        for call, function, literal in _dynamic_imports(tree):
            if literal is None:
                missing.add(
                    f"{rel}:{call.lineno} -> {function}() of a target that is not a literal"
                )
                continue
            target = (
                literal.replace("\\", "/")
                if function == "run_path"
                else _module_path(literal, root)
            )
            if target is not None and (root / target).is_file() and target not in scanned:
                missing.add(f"{rel} -> {target}")
    return sorted(missing)


# -- the guard -----------------------------------------------------------------------------------


def test_the_closure_reaches_beyond_the_challenger_trees() -> None:
    """F-71's reason for this guard: the composition imports a module no directory scan names."""
    paths = closure()
    assert "synapse_kernel/challengers/composition.py" in paths
    assert "synapse_kernel/proof/analysis.py" in paths
    assert "synapse_kernel/policies/sentinel.py" in paths, paths
    assert not any(p.startswith(TREES) for p in ["synapse_kernel/policies/sentinel.py"])


def test_no_module_the_browser_runs_calls_a_platform_dependent_function() -> None:
    found = offences(scanned_paths())
    bad = unallowed(found)
    assert not bad, "\n".join(f"{o.path}:{o.line} {o.kind}: {o.text}" for o in bad)


def test_the_allowlist_names_only_live_frozen_sites() -> None:
    found = offences(scanned_paths())
    problems = stale(found, _read_line)
    assert not problems, problems
    sums = "\n".join(
        (ROOT / "docs/truth/sealed" / name).read_text(encoding="utf-8")
        for name in ("SHA256SUMS-W", "SHA256SUMS-C")
    )
    for path, _line in ALLOWED:
        assert not path.startswith(tuple(f"{folder}/" for folder in NEW_CODE)), path
        assert f"*{path}" in sums or f" {path}" in sums, (
            f"{path} is not frozen: fix it, not list it"
        )


def test_every_import_the_scanned_code_can_execute_is_scanned() -> None:
    """A deferred import (inside a function) escapes an import-time closure; none may leave the
    scanned set."""
    missing = imported_but_unscanned(scanned_paths())
    assert not missing, missing


def test_the_allowed_float_powers_are_exact_powers_of_two() -> None:
    import math

    from synapse_kernel.challengers import surge
    from synapse_kernel.release import rng

    assert math.ldexp(1.0, 256) == surge.ITEM_CAP
    assert math.ldexp(1.0, -53) == rng._TWO_POW_MINUS_53


def test_the_composition_never_reaches_the_sentinels_libm_branch() -> None:
    """F-71: ``inverse_normal`` calls ``math.log`` only in its tails; the composition's inputs are
    central, and the z values they give are pinned bit for bit (the browser checks the same)."""
    from synapse_kernel.challengers.sentinel_release import WORLD_FRACTILE
    from synapse_kernel.policies import sentinel

    pinned = {
        sentinel.critical_fractile(): "0x1.387be2c5d219cp+0",
        WORLD_FRACTILE: "-0x1.38cff4a42ac37p-2",
    }
    for p, z in pinned.items():
        assert not p < sentinel._P_LOW, p
        assert not p > 1 - sentinel._P_LOW, p
        assert sentinel.inverse_normal(p).hex() == z


# -- the guard can fail ---------------------------------------------------------------------------


def test_each_forbidden_construct_is_seen_when_planted() -> None:
    planted = (
        "import math\n"
        "import numpy as np\n"
        "import statistics\n"
        "from math import log\n"
        "from numpy.random import default_rng\n"
        "a = math.exp(1.0)\n"
        "b = np.random.default_rng(1)\n"
        "c = sum([0.1, 0.2, 0.3])\n"
        "d = 2.0 ** 0.5\n"
        "e = pow(2.0, 0.5)\n"
        "f = np.tanh(0.5)\n"
    )
    kinds = {o.kind for o in scan(planted, "planted.py")}
    assert "libm math.exp" in kinds
    assert "libm np.tanh" in kinds
    assert "numpy.random" in kinds
    assert "import statistics" in kinds
    assert "from math import log" in kinds
    assert "from numpy.random" in kinds
    assert "built-in sum()" in kinds
    assert "** (libm pow on a float)" in kinds
    assert "built-in pow() (libm on floats)" in kinds


def test_the_forms_that_could_hide_a_forbidden_call_are_seen() -> None:
    """Aliases, wildcards, a Fraction to a float power, and pow by keyword (CodeRabbit's review
    of #162): each form once slipped past the scan."""
    hides = "import * (hides which functions are called)"
    cases = {
        "import math as m\nx = m.log(2.0)\n": "libm m.log",
        "import numpy as nump\nx = nump.random.default_rng(1)\n": "numpy.random",
        "import cmath as c\nx = c.exp(1j)\n": "libm c.exp",
        "from math import *\nx = log(0.5)\n": f"from math {hides}",
        "from numpy import *\n": f"from numpy {hides}",
        "from fractions import Fraction\nx = Fraction(2, 1) ** 0.3\n": "** (libm pow on a float)",
        "x = pow(base=2.0, exp=0.5)\n": "built-in pow() (libm on floats)",
        "x = pow(2.0, exp=0.5)\n": "built-in pow() (libm on floats)",
        "kw = {}\nx = pow(**kw)\n": "built-in pow() (libm on floats)",
    }
    for source, kind in cases.items():
        assert kind in {o.kind for o in scan(source, "planted.py")}, source


def test_exact_constructs_pass() -> None:
    clean = (
        "import math\n"
        "from decimal import Decimal\n"
        "from fractions import Fraction\n"
        "import numpy as np\n"
        "a = math.sqrt(2.0) + math.floor(1.5) + math.ldexp(1.0, 3) + math.fsum([0.1, 0.2])\n"
        "b = 2 ** 62\n"
        "c = Decimal(10) ** -90\n"
        "d = Fraction(1, 3) ** 2\n"
        "e = np.sqrt(np.arange(3.0))\n"
        "f = pow(3, 5, 7)\n"
        "g = pow(3, 5, mod=7)\n"
        "h = Fraction(2, 3) ** -2\n"
        "import math as m\n"
        "i = m.sqrt(2.0)\n"
    )
    assert scan(clean, "clean.py") == []


def test_new_code_gets_no_allowlist() -> None:
    o = Offence("synapse_web/planted.py", 1, "built-in sum()", "x = sum(values)")
    planted: Allowlist = {(o.path, o.line): (o.text, "a planted entry that must not count")}
    assert unallowed([o], planted) == [o]
    frozen = Offence("synapse_kernel/planted.py", 1, "built-in sum()", "x = sum(values)")
    assert unallowed([frozen], {(frozen.path, 1): (frozen.text, "a planted entry")}) == []


def test_a_drifted_allowlist_entry_fails() -> None:
    planted: Allowlist = {("synapse_kernel/planted.py", 7): ("x = math.log(p)", "a planted entry")}
    offence = Offence("synapse_kernel/planted.py", 7, "libm math.log", "x = math.log(p)")
    assert stale([offence], lambda _p, _l: "x = math.log(q)", planted) == [
        "synapse_kernel/planted.py:7 no longer reads 'x = math.log(p)'"
    ]
    assert stale([], lambda _p, _l: "x = math.log(p)", planted) == [
        "synapse_kernel/planted.py:7 no longer offends; remove its entry"
    ]
    assert stale([offence], lambda _p, _l: "x = math.log(p)", planted) == []


def test_an_unscanned_deferred_or_dynamic_import_is_reported(tmp_path: Path) -> None:
    """The structural rule, exercised on files: an import inside a function, a dynamic import of a
    literal name, and one whose target is not a literal are each reported; a ``TYPE_CHECKING``
    import is not; and once every target is scanned, nothing is."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    for name in ("b", "c", "typed"):
        (pkg / f"{name}.py").write_text("X = 1\n", encoding="utf-8")
    (pkg / "a.py").write_text(
        "import importlib\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from pkg.typed import X\n"
        "def deferred() -> None:\n"
        "    from pkg.b import X\n"
        "def dynamic(name: str) -> None:\n"
        "    importlib.import_module('pkg.c')\n"
        "    importlib.import_module(name)\n",
        encoding="utf-8",
    )
    reported = imported_but_unscanned(["pkg/__init__.py", "pkg/a.py"], root=tmp_path)
    assert reported == [
        "pkg/a.py -> pkg/b.py",
        "pkg/a.py -> pkg/c.py",
        "pkg/a.py:9 -> import_module() of a target that is not a literal",
    ]
    (pkg / "a.py").write_text(
        "def deferred() -> None:\n    from pkg.b import X\n", encoding="utf-8"
    )
    scanned = ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]
    assert imported_but_unscanned(scanned, root=tmp_path) == []
    tree = ast.parse("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import pkg.typed\n")
    assert _runtime_imports(tree)[0].module == "typing"  # type: ignore[union-attr]
    assert len(_runtime_imports(tree)) == 1
    assert _module_path("synapse_kernel.lead_time") == "synapse_kernel/lead_time.py"
