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

Nor can it see code written to evade it: ``exec`` or ``eval`` of a string, a function or module
reached through ``getattr`` with a computed name, a rebound built-in. It reads the code as
written, imports included (deferred and dynamic ones, and every package initializer an import
runs), and refuses what a reviewer could miss in it. Deliberate evasion is for review to catch;
its effect on the numbers, for the browser's bit-for-bit parity checks.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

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
    # synapse_web.parity loads deviation 1's world (W-d1) inside a function (truth session 8).
    "synapse_kernel.deviation1",
    # The contest's native command verifies its round with the beacon verifier (a deferred import
    # in synapse_contest.run; truth session 8, S8-D-06). Every import new code can make is scanned.
    "synapse_beacon",
    # The proof page rebuilds the confirmatory map in the browser (truth session 8, G): the map's
    # build and the frozen runner's analysis, reached through synapse_web.proofmap, which imports
    # both inside its functions (deferred imports, as the frozen recompute does), so both are named.
    "synapse_web.proofmap",
    "scripts.proof_map.__main__",
    "scripts.confirm.run",
    # The runner's check of the parts imports the challengers' code digest inside check_parts.
    "scripts.challengers.measure",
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
#: numpy's operations that hand their work to BLAS or LAPACK (truth session 8, F-84). Pyodide's
#: numpy is built without either and falls back to numpy's own loops, while the laptop's wheel
#: calls OpenBLAS, which sums in its own order, with fused multiply-adds, by CPU: the same call can
#: differ in the last bit between the two. Measured absent from every scanned module (S8-M-37).
BLAS: Final[frozenset[str]] = frozenset(
    {"dot", "vdot", "inner", "matmul", "tensordot", "einsum", "einsum_path", "linalg"}
)
FORBIDDEN_MODULES: Final[frozenset[str]] = frozenset(
    {"random", "secrets", "statistics", "numpy.random"}
)
EXACT_TYPES: Final[frozenset[str]] = frozenset({"Decimal", "Fraction"})

#: Frozen sites that offend in form but not in fact: ``(path, line) -> (exact text, reason)``.
#: Measured on ``main`` at ``2bae2aa`` (truth session 8): these seven are every offence in the
#: scanned set, and every one is frozen (freeze W or freeze C). The proof page (G) brought the
#: frozen runner's analysis into the scanned set, and with it the three ``run.py`` sites, measured
#: on ``main`` at ``d2bd820``; each sums integers, as every committed part stores them. The runner's
#: check of the parts imports ``scripts.challengers.measure`` for its code digest alone, so that
#: module is scanned too: its three sites lie in functions the map never calls, which
#: ``tests/web/test_proofmap.py`` traces.
ALLOWED: Final[dict[tuple[str, int], tuple[str, str]]] = {
    ("scripts/challengers/measure.py", 38): (
        "import statistics",
        "in the challengers' measurement on development seeds, which the map never runs: the map "
        "calls only code_digest from this module, traced in tests/web/test_proofmap.py",
    ),
    ("scripts/challengers/measure.py", 290): (
        'clipped = sum(r["report"]["clipped"] for r in rows)',
        "in the challengers' measurement on development seeds, which the map never runs: the map "
        "calls only code_digest from this module, traced in tests/web/test_proofmap.py",
    ),
    ("scripts/challengers/measure.py", 291): (
        'decisions = sum(r["report"]["decisions"] for r in rows)',
        "in the challengers' measurement on development seeds, which the map never runs: the map "
        "calls only code_digest from this module, traced in tests/web/test_proofmap.py",
    ),
    ("scripts/confirm/run.py", 703): (
        'clipped=sum(rep["clipped"][0][k] for rep in reports for k in challenger),',
        "a sum of integers, the challengers' clipped counts as each part stores them: exact; "
        "asserted below for every committed part",
    ),
    ("scripts/confirm/run.py", 704): (
        'decisions=sum(rep["decided"][0][k] for rep in reports for k in challenger),',
        "a sum of integers, the challengers' decision counts as each part stores them: exact; "
        "asserted below for every committed part",
    ),
    ("scripts/confirm/run.py", 728): (
        '"replicates": sum(len(rows) for rows in part["rows"].values()),',
        "a sum of integers (lengths): exact",
    ),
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


def _is_none(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _pow_is_two_argument(call: ast.Call) -> bool:
    """Whether a built-in ``pow`` call is ``pow(base, exp)``: arguments resolved positionally and
    by keyword. ``pow(3, 5, mod=7)`` is modular integer arithmetic and exact; a modulus of ``None``
    (``pow(2.0, 0.5, mod=None)``) is the two-argument power; an unresolvable ``**kwargs`` is
    treated as one."""
    if any(k.arg is None for k in call.keywords):
        return True
    mod = call.args[2] if len(call.args) >= 3 else None
    for keyword in call.keywords:
        if keyword.arg == "mod":
            mod = keyword.value
    has_mod = mod is not None and not _is_none(mod)
    return not has_mod and len(call.args) + len(call.keywords) >= 2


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
            elif len(chain) == 2 and chain[0] in ("builtins", "__builtins__") and chain[1] == "sum":
                add(node, "built-in sum()")
            # An array's own method (a.dot(b)) reaches BLAS as numpy's function does, so these
            # names are refused on any base; only ``inner``, a common word, needs a numeric one.
            elif node.attr in BLAS and (node.attr != "inner" or _base_name(node) in numeric):
                add(node, f"BLAS {'.'.join(chain) or node.attr}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in FORBIDDEN_MODULES:
                    add(node, f"import {alias.name}")
                elif alias.name == "numpy.linalg" or alias.name.startswith("numpy.linalg."):
                    add(node, f"BLAS import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module in FORBIDDEN_MODULES:
                add(node, f"from {module}")
            elif module == "builtins" and any(a.name == "sum" for a in node.names):
                add(node, "built-in sum()")
            elif module == "numpy.linalg" or module.startswith("numpy.linalg."):
                add(node, f"BLAS from {module}")
            elif module in {"math", "cmath", "numpy"}:
                if any(a.name == "*" for a in node.names):
                    add(node, f"from {module} import * (hides which functions are called)")
                bad = [a.name for a in node.names if a.name in TRANSCENDENTAL | {"random"}]
                if bad:
                    add(node, f"from {module} import {', '.join(bad)}")
                blas = [a.name for a in node.names if module == "numpy" and a.name in BLAS]
                if blas:
                    add(node, f"BLAS from numpy import {', '.join(blas)}")
            elif module == "operator" and any(a.name in {"matmul", "imatmul"} for a in node.names):
                add(node, "BLAS from operator import matmul")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if not _exact_power(node):
                add(node, "** (libm pow on a float)")
        elif isinstance(node, ast.BinOp | ast.AugAssign) and isinstance(node.op, ast.MatMult):
            add(node, "BLAS @ (a matrix product)")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "pow" and _pow_is_two_argument(node):
                add(node, "built-in pow() (libm on floats)")
        # The built-in sum named anywhere, not only called: map(sum, rows) runs it too (truth
        # session 8, P7). A call's function is such a name, so a call is found here once.
        elif isinstance(node, ast.Name) and node.id == "sum" and isinstance(node.ctx, ast.Load):
            add(node, "built-in sum()")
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


def _module_path(
    name: str, root: Path = ROOT, installed: Mapping[str, str] | None = None
) -> str | None:
    """The repository file a dotted module name loads, or ``None`` outside the repository. A
    package directory wins over a module file of the same name, as in Python's path finder.

    ``installed`` maps a top-level package that an install of a repository folder provides
    (``pip install -e packages/`` provides ``synapse_common``) to that folder. Python searches
    the root first, so the folder serves the name only when the root holds nothing by it.
    """
    if not name or any(not part.isidentifier() for part in name.split(".")):
        return None
    parts = name.split(".")
    folder = (installed or {}).get(parts[0])
    at_root = (root / parts[0]).exists() or (root / f"{parts[0]}.py").is_file()
    base = (root if folder is None or at_root else root / folder).joinpath(*parts)
    for candidate in (base / "__init__.py", base.with_suffix(".py")):
        if candidate.is_file():
            return candidate.relative_to(root).as_posix()
    return None


def _module_files(
    name: str, root: Path = ROOT, installed: Mapping[str, str] | None = None
) -> list[str]:
    """Every repository file that importing ``name`` can run, outermost first.

    Python imports ``a.b.c`` by running ``a``, then ``a.b``, then ``a.b.c``. Each enclosing
    package's initializer runs even when the last module is missing: the import then fails, and
    the caller may catch the error with the initializers' effects in place. A prefix that is a
    plain module runs too, and the descent stops there, since Python then finds it is not a
    package; it stops too at a name that is nowhere, and passes through a namespace directory.
    """
    parts = name.split(".")
    out: list[str] = []
    for i in range(1, len(parts) + 1):
        found = _module_path(".".join(parts[:i]), root, installed)
        if found is not None:
            out.append(found)
            if not found.endswith("/__init__.py"):
                break
        elif not root.joinpath(*parts[:i]).is_dir():
            break
    return out


#: Calls that import a module named by a string: ``importlib.import_module``, ``__import__``,
#: ``runpy.run_module`` (a dotted name) and ``runpy.run_path`` (a file path).
DYNAMIC_IMPORTS: Final[frozenset[str]] = frozenset(
    {"import_module", "__import__", "run_module", "run_path"}
)


def _literal(node: ast.expr | None) -> object:
    """A literal's value (a string, an integer, a list or tuple of strings), or ``...``."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.List | ast.Tuple) and all(
        isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts
    ):
        return [e.value for e in node.elts if isinstance(e, ast.Constant)]
    return ...


def _argument(call: ast.Call, position: int, keyword: str) -> ast.expr | None:
    for k in call.keywords:
        if k.arg == keyword:
            return k.value
    return call.args[position] if len(call.args) > position else None


def _dynamic_targets(call: ast.Call, function: str, package: str) -> list[str] | None:
    """The modules (dotted names, or a file path for ``run_path``) a call that imports by name
    loads; ``None`` when they cannot be resolved from literals.

    ``import_module(".x", package="p")`` and ``__import__("x", ..., level=1)`` are resolved as
    Python resolves them (``importlib.util.resolve_name``); ``__import__``'s ``fromlist`` names
    count as submodules too.
    """
    if any(k.arg is None for k in call.keywords):
        return None
    names = {"run_path": "path_name", "run_module": "mod_name"}
    target = _literal(_argument(call, 0, names.get(function, "name")))
    if not isinstance(target, str):
        return None
    if function in ("run_path", "run_module"):
        return [target]
    if function == "import_module":
        if not target.startswith("."):
            return [target]
        anchor = _literal(_argument(call, 1, "package"))
        if not isinstance(anchor, str):
            return None
        try:
            return [importlib.util.resolve_name(target, anchor)]
        except ImportError:
            return None
    level = _literal(_argument(call, 4, "level"))
    level = 0 if level is ... and _argument(call, 4, "level") is None else level
    if not isinstance(level, int) or isinstance(level, bool) or level < 0:
        return None
    base = target
    if level:
        anchor = _import_anchor(_argument(call, 1, "globals"), package)
        if anchor is None:
            return None
        try:
            base = importlib.util.resolve_name("." * level + target, anchor)
        except ImportError:
            return None
    fromlist = _argument(call, 3, "fromlist")
    extra = _literal(fromlist) if fromlist is not None else []
    # A "*" loads every name the package's __all__ lists, which no literal here names.
    if not isinstance(extra, list) or "*" in extra:
        return None
    return [base, *(f"{base}.{name}" for name in extra)]


def _import_anchor(passed: ast.expr | None, package: str) -> str | None:
    """The package a relative ``__import__`` resolves against.

    Python reads it from the globals the call passes (``__package__`` first), not from the file
    the call sits in, so only two forms are resolved: ``globals()``, this file's own package, and
    a dictionary literal whose keys are all strings and which names ``__package__`` (the last
    such key wins, as in Python). Anything else is ``None``: reported, never assumed.
    """
    if (
        isinstance(passed, ast.Call)
        and isinstance(passed.func, ast.Name)
        and passed.func.id == "globals"
        and not passed.args
        and not passed.keywords
    ):
        return package
    if not isinstance(passed, ast.Dict):
        return None
    anchor: object = None
    for key, value in zip(passed.keys, passed.values, strict=True):
        if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
            return None
        if key.value == "__package__":
            anchor = _literal(value)
    return anchor if isinstance(anchor, str) and anchor else None


def _dynamic_imports(tree: ast.Module) -> list[tuple[ast.Call, str]]:
    """Every call that imports by name: ``(call, function)``."""
    out: list[tuple[ast.Call, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        if name in DYNAMIC_IMPORTS:
            out.append((node, name))
    return out


def imported_but_unscanned(
    paths: Iterable[str], root: Path = ROOT, installed: Mapping[str, str] | None = None
) -> list[str]:
    """Repository modules a scanned module can import that the scan does not cover
    (``installed`` as :func:`_module_path` reads it).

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
                for target in _module_files(name, root, installed):
                    if target not in scanned:
                        missing.add(f"{rel} -> {target}")
        for call, function in _dynamic_imports(tree):
            resolved = _dynamic_targets(call, function, package)
            if resolved is None:
                missing.add(
                    f"{rel}:{call.lineno} -> {function}() of a target literals do not settle"
                )
                continue
            for name in resolved:
                targets = (
                    [name.replace("\\", "/")]
                    if function == "run_path"
                    else _module_files(name, root, installed)
                )
                for target in targets:
                    if (root / target).is_file() and target not in scanned:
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


def test_the_runners_summed_counts_are_integers_in_every_committed_part() -> None:
    """``run.py`` lines 703 and 704 sum the counts each part's report stores. A sum of integers is
    exact under every CPython; a float among them would be summed with compensation from 3.12 on
    (the browser runs 3.14), so every committed part, the attempt's and the dry run's, is read."""
    from scripts.proof_map.recompute import load_parts

    folders = (
        "docs/truth/confirm/archive/48728451916/parts",
        "docs/truth/confirm/rehearsals/archive/46677876666/parts",
    )
    for folder in folders:
        counted = 0
        for part in load_parts(ROOT / folder):
            for rows in part["rows"].values():
                for row in rows:
                    report = row["synapse"]["report"]
                    for key in ("clipped", "decided"):
                        values = report[key][0]
                        assert all(type(v) is int for v in values), (folder, key, values)
                        counted += len(values)
        assert counted == 8000, (folder, counted)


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


def test_each_blas_backed_operation_is_seen_when_planted() -> None:
    """F-84: every form that reaches BLAS or LAPACK is refused; numpy's exact elementwise forms
    are not."""
    cases = {
        "c = a @ b\n": "BLAS @ (a matrix product)",
        "a @= b\n": "BLAS @ (a matrix product)",
        "import numpy as np\nc = np.dot(a, b)\n": "BLAS np.dot",
        "c = a.dot(b)\n": "BLAS a.dot",
        "import numpy as np\nc = np.vdot(a, b)\n": "BLAS np.vdot",
        "import numpy as np\nc = np.inner(a, b)\n": "BLAS np.inner",
        "import numpy as np\nc = np.matmul(a, b)\n": "BLAS np.matmul",
        "import numpy as np\nc = np.tensordot(a, b)\n": "BLAS np.tensordot",
        "import numpy as np\nc = np.einsum('i,i', a, b)\n": "BLAS np.einsum",
        "import numpy as np\nc = np.linalg.solve(a, b)\n": "BLAS np.linalg",
        "import numpy.linalg\n": "BLAS import numpy.linalg",
        "from numpy.linalg import solve\n": "BLAS from numpy.linalg",
        "from numpy import dot, matmul\n": "BLAS from numpy import dot, matmul",
        "from operator import matmul\n": "BLAS from operator import matmul",
        "import operator\nc = operator.matmul(a, b)\n": "BLAS operator.matmul",
    }
    for source, kind in cases.items():
        kinds = [o.kind for o in scan(source, "planted.py")]
        assert kind in kinds, (source, kinds)
    exact = (
        "import numpy as np\n"
        "c = a * b\n"
        "d = np.multiply.outer(a, b)\n"
        "e = np.add(a, b)\n"
        "inner = 3\n"
        "f = self.inner\n"
    )
    assert scan(exact, "exact.py") == []


def test_the_built_in_sum_is_seen_wherever_it_is_named() -> None:
    """Truth session 8, P7: ``sum`` passed as a value runs it as surely as a call does."""
    for line, planted in enumerate(
        (
            "totals = list(map(sum, rows))\n",
            "import builtins\nt = builtins.sum(rows)\n",
            "from builtins import sum as add_up\n",
            "t = sorted(rows, key=sum)\n",
        )
    ):
        offences = [o for o in scan(planted, f"p{line}.py") if o.kind == "built-in sum()"]
        assert len(offences) == 1, planted
    # A call is one offence, not two (the call and its name).
    assert len(scan("t = sum(rows)\n", "call.py")) == 1
    assert scan("total = 0\nfor r in rows:\n    total = total + r\n", "loop.py") == []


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
        "x = pow(2.0, 0.5, mod=None)\n": "built-in pow() (libm on floats)",
        "x = pow(2.0, 0.5, None)\n": "built-in pow() (libm on floats)",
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
        "pkg/a.py:9 -> import_module() of a target literals do not settle",
    ]
    (pkg / "a.py").write_text(
        "def deferred() -> None:\n    from pkg.b import X\n", encoding="utf-8"
    )
    scanned = ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]
    assert imported_but_unscanned(scanned, root=tmp_path) == []


def test_a_relative_dynamic_import_is_resolved_as_python_resolves_it(tmp_path: Path) -> None:
    """CodeRabbit's second review of #162: ``import_module(".x", package=...)`` and
    ``__import__(..., level=1)`` load a module by a relative name; each is resolved and checked,
    and one that cannot be resolved from literals is reported."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    for name in ("target", "sibling", "sub"):
        (pkg / f"{name}.py").write_text("X = 1\n", encoding="utf-8")
    (pkg / "a.py").write_text(
        "import importlib\n"
        "def relative(anchor: str) -> None:\n"
        "    importlib.import_module('.target', package='pkg')\n"
        "    importlib.import_module('.target', anchor)\n"
        "    __import__('sibling', globals(), locals(), [], 1)\n"
        "    __import__('pkg', fromlist=['sub'])\n",
        encoding="utf-8",
    )
    assert imported_but_unscanned(["pkg/__init__.py", "pkg/a.py"], root=tmp_path) == [
        "pkg/a.py -> pkg/sibling.py",
        "pkg/a.py -> pkg/sub.py",
        "pkg/a.py -> pkg/target.py",
        "pkg/a.py:4 -> import_module() of a target literals do not settle",
    ]
    tree = ast.parse("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import pkg.typed\n")
    assert _runtime_imports(tree)[0].module == "typing"  # type: ignore[union-attr]
    assert len(_runtime_imports(tree)) == 1
    assert _module_path("synapse_kernel.lead_time") == "synapse_kernel/lead_time.py"


def test_a_relative_import_resolves_against_the_globals_it_passes(tmp_path: Path) -> None:
    """CodeRabbit's third review of #162. A relative ``__import__`` resolves against the globals
    it is passed: given ``{'__package__': 'other'}`` it loads ``other.target`` even from a file in
    ``pkg``. Globals the scan cannot read are reported, and so is a ``"*"`` from-list, which loads
    whatever the package's ``__all__`` names."""
    for name in ("pkg", "other"):
        (tmp_path / name).mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("__all__ = ['exported']\n", encoding="utf-8")
    (tmp_path / "pkg" / "exported.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "near.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "other" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "other" / "target.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "a.py").write_text(
        "def relative(namespace: dict[str, str]) -> None:\n"
        "    __import__('target', {'__package__': 'other'}, None, ['X'], 1)\n"
        "    __import__('near', globals(), None, [], 1)\n"
        "    __import__('target', namespace, None, [], 1)\n"
        "    __import__('target', {'__name__': 'other.x'}, None, [], 1)\n"
        "    __import__('pkg', fromlist=['*'])\n",
        encoding="utf-8",
    )
    scanned = ["pkg/__init__.py", "pkg/a.py"]
    assert imported_but_unscanned(scanned, root=tmp_path) == [
        "pkg/a.py -> other/__init__.py",
        "pkg/a.py -> other/target.py",
        "pkg/a.py -> pkg/near.py",
        "pkg/a.py:4 -> __import__() of a target literals do not settle",
        "pkg/a.py:5 -> __import__() of a target literals do not settle",
        "pkg/a.py:6 -> __import__() of a target literals do not settle",
    ]
    # Scanning the resolved targets quiets them; the unreadable forms stay reported.
    resolved = ["pkg/near.py", "pkg/exported.py", "other/__init__.py", "other/target.py"]
    assert len(imported_but_unscanned([*scanned, *resolved], root=tmp_path)) == 3


def test_an_import_runs_every_enclosing_initializer_even_of_a_missing_module(
    tmp_path: Path,
) -> None:
    """CodeRabbit's fourth review of #162. Importing ``a.b.c`` runs ``a/__init__.py`` and
    ``a/b/__init__.py`` first, and runs them even when ``c`` does not exist: the import fails
    after them, and a caller may catch that. So each enclosing initializer must be scanned."""
    for folder in ("pkg", "other", "deep/inner"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "other" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "deep" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "deep" / "inner" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "deep" / "inner" / "leaf.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "a.py").write_text(
        "def deferred() -> None:\n"
        "    try:\n"
        "        __import__('missing', {'__package__': 'other'}, None, [], 1)\n"
        "    except ModuleNotFoundError:\n"
        "        pass\n"
        "    import deep.inner.leaf\n",
        encoding="utf-8",
    )
    scanned = ["pkg/__init__.py", "pkg/a.py", "deep/inner/leaf.py"]
    assert imported_but_unscanned(scanned, root=tmp_path) == [
        "pkg/a.py -> deep/__init__.py",
        "pkg/a.py -> deep/inner/__init__.py",
        "pkg/a.py -> other/__init__.py",
    ]
    initializers = ["deep/__init__.py", "deep/inner/__init__.py", "other/__init__.py"]
    assert imported_but_unscanned([*scanned, *initializers], root=tmp_path) == []
    assert _module_files("other.missing", tmp_path) == ["other/__init__.py"]
    assert _module_files("deep.inner.leaf", tmp_path) == [
        "deep/__init__.py",
        "deep/inner/__init__.py",
        "deep/inner/leaf.py",
    ]


def test_the_descent_stops_at_a_plain_module_and_passes_a_namespace(tmp_path: Path) -> None:
    """CodeRabbit's fifth review of #162, a negative control. With ``other.py`` and
    ``other/inner/__init__.py`` but no ``other/__init__.py``, importing ``other.inner.missing``
    runs ``other.py`` and stops (it is not a package), so the initializer below it is never run
    and must not be required. A directory without an initializer is a namespace package, and the
    descent passes through it."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "other" / "inner").mkdir(parents=True)
    (tmp_path / "other.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "other" / "inner" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "space" / "inner").mkdir(parents=True)
    (tmp_path / "space" / "inner" / "__init__.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "a.py").write_text(
        "def deferred() -> None:\n"
        "    try:\n"
        "        import other.inner.missing\n"
        "    except ImportError:\n"
        "        pass\n"
        "    import space.inner\n",
        encoding="utf-8",
    )
    scanned = ["pkg/__init__.py", "pkg/a.py"]
    assert imported_but_unscanned(scanned, root=tmp_path) == [
        "pkg/a.py -> other.py",
        "pkg/a.py -> space/inner/__init__.py",
    ]
    covered = [*scanned, "other.py", "space/inner/__init__.py"]
    assert imported_but_unscanned(covered, root=tmp_path) == []
    assert _module_files("other.inner.missing", tmp_path) == ["other.py"]
    assert _module_files("space.inner", tmp_path) == ["space/inner/__init__.py"]
    assert _module_files("nowhere.inner", tmp_path) == []
