"""What runs before the engine's check (truth session 8, F-98).

A module's static imports are loaded before any of its own code runs, so a page's static imports
come before its engine has checked anything. No page may therefore statically import a
third-party or repository module: the contest and proof pages import those by ``import()``, once
the engine's worker has fetched each with the SRI hash the lock pins, which every engine enforces
on a fetch. A static import of a changed module was refused in all three engines by the page's
import map, which stopped the page's whole script with no refusal by name (measured 2026-12-19;
CodeRabbit on #167). And WebKit does not enforce the map on ``import()`` (F-76), so without the
worker's check first, a changed module would run there.

So an ``import()`` counts as after the check only in the one form a module's own order proves: in
a statement at the module's top level, outside any function or class, after a top-level statement
that awaits the engine's boot, ``await engine.boot();``, alone or as the only statement of a ``try``
whose ``catch`` ends by throwing, where ``engine`` is a top-level ``const`` bound to
``startEngine(...)`` and the module imports ``startEngine``, by that name, from
``engine/client.mjs``. Top-level statements run in order, and a failed boot stops the module there.
A ``try`` that holds anything else could declare an ``engine`` of its own. Every other ``import()``
counts as before the check, followed through the site's own modules (CodeRabbit on #167, three
times: a ``startEngine`` of a module's own passed once, its boot need check nothing, and an engine a
``try`` declared passed as the real one). This reads a page's form, not whether its code is honest.
A module that writes to its engine, its boot included, fails where it writes, because
``startEngine`` returns a frozen engine (F-118, CodeRabbit on #167; three plants in
``web/tests/before-the-check.spec.mjs``). A module that patched the globals the client uses, such
as ``Worker``, before its boot would still pass this guard. Such a change is to the site's own
pages, which review sees, and ``web/tests/before-the-check.spec.mjs`` measures what each page
fetches before its check, in each engine.

A worker has no import map, so the modules the worker itself imports run unchecked in every
engine. They are the engine's own code, as the worker is: each is pinned in the lock and checked
from outside by ``scripts.web.verify_served``. The worker's opening comment names each of them,
and this test holds that list to the imports.

What the guard reads (F-101, F-110, CodeRabbit on #167): every page the build serves, from the
build's own list; every script element of each page, through Python's HTML parser, of which it
reads a module script and the import map, by a type every engine reads alike; and every import of
each module a page loads, as a full JavaScript grammar parses it (tree-sitter's), so that a
comment, a string, a line terminator or a space inside an import changes nothing. A pattern read
them before, and missed imports the grammar reads. It is still a reading of the code. What the
browser itself fetched before the check is measured in each engine by
``web/tests/before-the-check.spec.mjs``, which asks the test server which file each fetch
reached.

What the guard refuses: whatever its reading could get wrong (F-104, F-105). A path is read only
when plainly spelled, since the browser and each host read the other spellings by rules of their
own, and each copy of those rules here missed some. Any other script element (a classic script
among them), a base element and an import map that maps a path each change what a page runs in a
way this reading does not follow, as do a module the grammar cannot parse, a module path spelled
with an escape, and an ``import()`` whose path is computed, in a page or in the worker. The guard
keeps no table of the types a browser runs as a classic script, which could fall behind an engine:
it refuses every type but those two, read as every engine reads them. A refusal fails the guard, as
a foreign module does.
"""

from __future__ import annotations

import json
import posixpath
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import tree_sitter_javascript
from tree_sitter import Language, Node, Parser

from scripts.web.assemble import NOT_SERVED, ls_files

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "web"
WORKER = "engine/worker.mjs"
#: The third-party modules the worker imports itself, so runs unchecked (served paths).
WORKER_UNCHECKED = frozenset(
    {
        "vendor/noble-hashes/legacy.js",
        "vendor/noble-hashes/sha2.js",
        "vendor/pyodide/pyodide.mjs",
    }
)
#: JavaScript as a full grammar reads it: tree-sitter's, which reads a comment, a string, a template
#: and a regular expression where an engine does (truth session 8, F-110; CodeRabbit on #167).
JAVASCRIPT = Parser(Language(tree_sitter_javascript.language()))
#: What the grammar reads that a module does not have: an HTML-like comment, a classic script's
#: syntax, and JSX, which no engine runs. Inside either it reads code as a comment or as text,
#: where an engine reads the text otherwise (V8 refuses a module with an HTML-like comment,
#: measured 2026-12-19), so a module with either is refused.
NOT_MODULE_SYNTAX = "html_comment"
NOT_MODULE_SYNTAX_PREFIX = "jsx_"
#: What runs when it is called, or when a class is built, not where it is written: an ``import()``
#: inside one runs at a time this guard cannot read (CodeRabbit on #167).
CALLED_LATER = frozenset(
    {
        "arrow_function",
        "class",
        "class_body",
        "class_declaration",
        "class_static_block",
        "field_definition",
        "function_declaration",
        "function_expression",
        "generator_function",
        "generator_function_declaration",
        "method_definition",
    }
)
#: A script element's type is read as the HTML standard reads ``module`` and ``importmap``: as
#: written, with ASCII case ignored ("prepare the script element", steps 10, 12 and 13; checked
#: 2026-12-19). Firefox 162 also strips whitespace around them, and Chromium 160 and WebKit 27.2
#: do not (measured the same day), so a padded type is refused.
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
#: Where a served path that is not the site's own comes from.
FOREIGN = ("vendor/", "repo/")
#: The module whose ``startEngine`` starts the engine's worker, by its served path.
ENGINE_CLIENT = "engine/client.mjs"
#: A plainly spelled segment of a path: lowercase letters, digits, ``_`` and ``-``, with ``.``
#: only between them. The browser and every host read a path of these segments alike (F-104).
SEGMENT = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)*")
#: A bare name an import map may map: no ``.`` or ``/`` first and no ``:``, so not a path or a URL.
BARE_KEY = re.compile(r"@?[a-z0-9][a-z0-9._-]*(?:/[a-z0-9._-]+)*/?")
#: A reader for planted pages that load nothing of their own.
NO_FILES: dict[str, str] = {}


def site_reader(served: str) -> str:
    """The text of one of the site's own files, by its served path."""
    return (SITE / served).read_text(encoding="utf-8")


def resolve(importer: str, specifier: str) -> str:
    """The served path a relative specifier names, from the served path of its importer.

    Only a plainly spelled path is read: ``./`` and ``../`` first, then segments that ``SEGMENT``
    matches. The browser, the test server and any static host read such a path alike, so this
    guard holds no copy of their rules. Its earlier copies read some spellings wrongly: an empty
    segment that ``..`` removes passed it as an own file, and others failed it only by accident, as
    own files that do not exist (truth session 8, F-103, F-104). Any other spelling is refused, so
    it fails this guard whatever it reaches.
    """
    if specifier.startswith("/"):
        msg = (
            f"{importer} imports {specifier!r}, a path from the host's root, which hosts differ on"
        )
        raise ValueError(msg)
    if not specifier.startswith(("./", "../")):
        msg = f"{importer} imports {specifier!r}, a bare name that no import map resolves here"
        raise ValueError(msg)
    parts = specifier.split("/")
    plain = [part for part in parts if part not in (".", "..")]
    lead = len(parts) - len(plain)  # the dot segments, which must all come first
    if parts[lead:] != plain or not plain or not all(SEGMENT.fullmatch(part) for part in plain):
        msg = (
            f"{importer} imports {specifier!r}, which is not plainly spelled: the browser and each "
            "host read it by rules of their own, which this guard does not copy (F-104)"
        )
        raise ValueError(msg)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(importer), specifier))
    if target == ".." or target.startswith("../"):
        msg = f"{importer} imports {specifier!r}, which leaves the site"
        raise ValueError(msg)
    return target


@dataclass(frozen=True)
class ModuleImports:
    """A module's imports as the grammar parses them: the path of each static ``import`` and
    ``export ... from``, the path of each ``import()`` whose path is a string literal, how many
    ``import()`` calls have a computed path, and the paths of the literal ``import()`` calls this
    guard cannot show run after the engine's check (``early``)."""

    static: tuple[str, ...]
    dynamic: tuple[str, ...]
    computed: int
    early: tuple[str, ...] = ()


def _string_value(served: str, node: Node) -> str:
    """A string literal's value. One spelled with an escape is refused: this guard reads a path
    only when plainly spelled (F-104)."""
    parts = node.named_children
    if any(part.type != "string_fragment" for part in parts):
        msg = f"{served} spells a module path with an escape, so it is not plainly spelled"
        raise ValueError(msg)
    return "".join((part.text or b"").decode("utf-8") for part in parts)


def _named(node: Node | None) -> list[Node]:
    """A node's named children, comments left out."""
    return [] if node is None else [c for c in node.named_children if c.type != "comment"]


def _imports_the_client_start(served: str, root: Node) -> bool:
    """Whether a module imports ``startEngine``, by that name, from the engine's client. Its every
    use at the top level is then the client's: a module that also declares the name fails before any
    of its code runs (CodeRabbit on #167)."""
    for statement in _named(root):
        source = statement.child_by_field_name("source")
        if (
            statement.type != "import_statement"
            or source is None
            or resolve(served, _string_value(served, source)) != ENGINE_CLIENT
        ):
            continue
        for clause in _named(statement):
            for imports in _named(clause) if clause.type == "import_clause" else []:
                for specifier in _named(imports) if imports.type == "named_imports" else []:
                    name = specifier.child_by_field_name("name")
                    if (
                        name is not None
                        and name.text == b"startEngine"
                        and specifier.child_by_field_name("alias") is None
                    ):
                        return True
    return False


def _engines(served: str, root: Node) -> set[str]:
    """The names a module's top level binds, by ``const``, to ``startEngine(...)``, where the module
    imports ``startEngine`` from the engine's client. A ``startEngine`` of its own, or from anywhere
    else, need not start the engine or check anything."""
    names: set[str] = set()
    if not _imports_the_client_start(served, root):
        return names
    for statement in _named(root):
        if statement.type != "lexical_declaration" or statement.children[0].type != "const":
            continue
        for declarator in _named(statement):
            name = declarator.child_by_field_name("name")
            value = declarator.child_by_field_name("value")
            function = None if value is None else value.child_by_field_name("function")
            if (
                name is not None
                and name.type == "identifier"
                and value is not None
                and value.type == "call_expression"
                and function is not None
                and function.text == b"startEngine"
            ):
                names.add((name.text or b"").decode("utf-8"))
    return names


def _awaits_boot(statement: Node, engines: set[str]) -> bool:
    """Whether a statement is ``await engine.boot();``, for an engine the module's top level
    bound."""
    inside = _named(statement) if statement.type == "expression_statement" else []
    if len(inside) != 1 or inside[0].type != "await_expression":
        return False
    awaited = _named(inside[0])
    if len(awaited) != 1 or awaited[0].type != "call_expression":
        return False
    call = awaited[0]
    function = call.child_by_field_name("function")
    if function is None or function.type != "member_expression":
        return False
    owner = function.child_by_field_name("object")
    method = function.child_by_field_name("property")
    return (
        owner is not None
        and owner.type == "identifier"
        and (owner.text or b"").decode("utf-8") in engines
        and method is not None
        and method.text == b"boot"
        and not _named(call.child_by_field_name("arguments"))
    )


def _checked_after(served: str, root: Node) -> int | None:
    """Where a module's own order proves its engine's check done: the end of its first top-level
    statement that is ``await engine.boot();``, alone or as the only statement of a ``try`` whose
    ``catch`` ends by throwing. Top-level statements run in order, and a failed boot stops the
    module at that statement. A ``try`` that holds anything else could declare, or hoist, an
    ``engine`` of its own, whose boot checks nothing (CodeRabbit on #167). ``None`` when no
    statement has either form."""
    engines = _engines(served, root)
    for statement in _named(root):
        if _awaits_boot(statement, engines):
            return statement.end_byte
        if statement.type == "try_statement" and statement.child_by_field_name("finalizer") is None:
            body = statement.child_by_field_name("body")
            handler = statement.child_by_field_name("handler")
            rest = _named(None if handler is None else handler.child_by_field_name("body"))
            inside = _named(body)
            if (
                len(inside) == 1
                and _awaits_boot(inside[0], engines)
                and rest
                and rest[-1].type == "throw_statement"
            ):
                return statement.end_byte
    return None


def _after_the_check(node: Node, checked_after: int | None) -> bool:
    """Whether an ``import()`` runs after the engine's check, as its module's own order proves: in
    a top-level statement after the boot (:func:`_checked_after`), outside any function or class."""
    if checked_after is None:
        return False
    statement = node
    while statement.parent is not None and statement.parent.type != "program":
        statement = statement.parent
        if statement.type in CALLED_LATER:
            return False
    return statement.start_byte >= checked_after


def module_imports(served: str, text: str) -> ModuleImports:
    """Every import of the module served at ``served``. A module the grammar cannot parse is
    refused, as is one with syntax the grammar reads and a module does not have."""
    tree = JAVASCRIPT.parse(text.encode("utf-8"))
    if tree.root_node.has_error:
        msg = f"{served} does not parse as JavaScript, so this guard cannot read its imports"
        raise ValueError(msg)
    checked_after = _checked_after(served, tree.root_node)
    static: list[str] = []
    dynamic: list[str] = []
    early: list[str] = []
    computed = 0
    todo = [tree.root_node]
    while todo:
        node = todo.pop()
        if node.type == NOT_MODULE_SYNTAX or node.type.startswith(NOT_MODULE_SYNTAX_PREFIX):
            msg = (
                f"{served} has {node.type!r}, which is not module syntax: the grammar reads it, "
                "and an engine reads that text otherwise, so this guard cannot follow it"
            )
            raise ValueError(msg)
        if node.type in {"import_statement", "export_statement"}:
            source = node.child_by_field_name("source")
            if source is not None:
                static.append(_string_value(served, source))
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")
            if function is not None and function.type == "import":
                arguments = node.child_by_field_name("arguments")
                given = [] if arguments is None else arguments.named_children
                given = [argument for argument in given if argument.type != "comment"]
                if given and given[0].type == "string":  # a path, then any options
                    dynamic.append(_string_value(served, given[0]))
                    if not _after_the_check(node, checked_after):
                        early.append(dynamic[-1])
                else:
                    computed += 1
        todo.extend(node.children)
    return ModuleImports(
        static=tuple(static), dynamic=tuple(dynamic), computed=computed, early=tuple(early)
    )


def static_closure(
    entry: str, read: Callable[[str], str] = site_reader, *, dynamic: bool = False
) -> tuple[set[str], set[str]]:
    """The site's own modules an entry loads, and the foreign ones it reaches: by static import,
    and with ``dynamic`` also by ``import()`` with a literal path, from every own module reached,
    where an ``import()`` whose path is computed is refused. One reading follows both kinds of
    import, so no own module is reached and left unread (CodeRabbit on #167). Each own module is
    read once, so a cycle ends."""
    own: set[str] = set()
    foreign: set[str] = set()
    todo = [entry]
    while todo:
        served = todo.pop()
        if served in own:
            continue
        own.add(served)
        found = module_imports(served, read(served))
        specifiers = list(found.static)
        if dynamic:
            if found.computed:
                msg = (
                    f"{served} has an import() whose path is computed, so this test cannot name "
                    "the module it runs: import a literal path"
                )
                raise ValueError(msg)
            specifiers.extend(found.dynamic)
        for specifier in specifiers:
            target = resolve(served, specifier)
            if target.startswith(FOREIGN):
                foreign.add(target)
            else:
                todo.append(target)
    return own, foreign


@dataclass(frozen=True)
class PageScripts:
    """A page's module scripts as a browser runs them: by served path, inline ones by their text,
    and how many script elements were read."""

    modules: tuple[str, ...]
    inline: tuple[str, ...]
    elements: int


class _ScriptElements(HTMLParser):
    """Each script element of a page, its attributes and its text, and how many base elements."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[dict[str, str], str]] = []
        self.bases = 0
        self._open: dict[str, str] | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "base":
            self.bases += 1
        if tag == "script":
            self._open = {}
            for name, value in attrs:  # as a browser does, the first of a repeated attribute
                self._open.setdefault(name, value or "")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._open is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._open is not None:
            self.found.append((self._open, "".join(self._text)))
            self._open = None


def script_kind(attrs: dict[str, str]) -> str:
    """``module`` or ``importmap`` when every engine reads the element as one, else ``other``.

    Every engine reads it as one when its ``type`` is ``module`` or ``importmap`` with ASCII case
    ignored, as the HTML standard does (steps 10, 12 and 13 of "prepare the script element"). With
    whitespace around it, Firefox 162 does and Chromium 160 and WebKit 27.2 do not (measured
    2026-12-19; CodeRabbit on #167), so that is ``other``: the standard strips whitespace only in
    its test for a classic script (step 11). Without a ``type``, an element
    is a classic script or a type no engine runs, and either is ``other``. This guard refuses every
    ``other``, so it never has to decide which types an engine runs as a classic script (measured
    the same day: a type with parameters runs in none of the three, nor does
    ``type="javascript"``).
    """
    if "type" not in attrs:
        return "other"
    kind = attrs["type"].translate(ASCII_LOWER)
    return kind if kind in {"module", "importmap"} else "other"


def check_import_map(page: str, text: str) -> None:
    """Refuse an import map that maps anything but a bare name (truth session 8, F-105).

    An import map may map a path as well as a bare name, so a page's own ``./b.mjs`` could fetch
    a third party's module. This guard reads a path as the page's own, so no path may be mapped.
    """
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as error:
        msg = f"{page} has an import map this guard cannot read ({error})"
        raise ValueError(msg) from error
    if not isinstance(parsed, dict):
        msg = f"{page} has an import map this guard cannot read (not an object)"
        raise ValueError(msg)
    scopes = parsed.get("scopes", {})
    if not isinstance(scopes, dict):
        msg = f"{page} has an import map this guard cannot read (scopes not an object)"
        raise ValueError(msg)
    for mapping in (parsed.get("imports", {}), *scopes.values()):
        if not isinstance(mapping, dict):
            msg = f"{page} has an import map this guard cannot read (a mapping not an object)"
            raise ValueError(msg)
        for key in mapping:
            if not BARE_KEY.fullmatch(key):
                msg = f"{page} has an import map that maps {key!r}, which is not a bare name"
                raise ValueError(msg)


def page_scripts(page: str, html: str) -> PageScripts:
    """Every script element of the page served at ``page``, refusing what this guard cannot follow:
    a page it cannot read whole, a script element but a module script and the import map (a
    classic script among them), a base element, and an import map that maps a path (F-105)."""
    reader = _ScriptElements()
    reader.feed(html)
    reader.close()
    # A browser's parser and html.parser read alike only a page whose every "<script" is a whole
    # element: one never closed, one in a comment, or a script whose text holds "<!--<script>" is
    # read otherwise (measured 2026-12-19, CodeRabbit on #167). So each "<script" must be one.
    started = html.lower().count("<script")
    if len(reader.found) != started:
        msg = (
            f"{page} has {started} '<script' and {len(reader.found)} whole script elements: this "
            "guard cannot read whole an element never closed, one in a comment, or a script that "
            "holds '<!--<script>', which a browser reads otherwise"
        )
        raise ValueError(msg)
    if reader.bases:
        msg = f"{page} has a base element, which moves every relative URL of the page"
        raise ValueError(msg)
    modules: list[str] = []
    inline: list[str] = []
    for attrs, text in reader.found:
        kind = script_kind(attrs)
        if kind == "other":
            source = attrs.get("src", "inline")
            if "type" in attrs:
                spelled = f"type {attrs['type']!r}"
            elif "language" in attrs:
                spelled = f"language {attrs['language']!r}"
            else:
                spelled = "no type"
            msg = (
                f"{page} has a script element with {spelled} ({source}): this guard reads a module "
                "script and the import map only, and refuses the rest, a classic script among "
                "them, which runs before any module and may import()"
            )
            raise ValueError(msg)
        if kind == "importmap":
            check_import_map(page, text)
            continue
        if "src" in attrs:
            modules.append(resolve(page, attrs["src"].strip()))
        else:
            inline.append(text)
    return PageScripts(modules=tuple(modules), inline=tuple(inline), elements=len(reader.found))


def served_pages() -> list[str]:
    """Every page the site serves, as served paths: the build's own list, so none is skipped."""
    served = [path for path in ls_files("HEAD", "web") if not path.startswith(NOT_SERVED)]
    return [path.removeprefix("web/") for path in served if path.endswith(".html")]


def foreign_before_the_check(
    page: str, html: str, read: Callable[[str], str] = site_reader
) -> set[str]:
    """The third-party and repository modules a page can run before its engine's check: its module
    scripts, what they import statically, and what they import by ``import()`` where this guard
    cannot show the check done (``ModuleImports.early``), followed through every own module so
    reached. A module's static imports all run before its own code, so before its boot. An
    ``import()`` whose path is computed is refused: this guard could tell neither what nor when it
    runs (CodeRabbit on #167)."""
    scripts = page_scripts(page, html)
    foreign = {path for path in scripts.modules if path.startswith(FOREIGN)}
    found = [(page, module_imports(page, text)) for text in scripts.inline]
    todo = [path for path in scripts.modules if not path.startswith(FOREIGN)]
    seen: set[str] = set()
    while found or todo:
        if not found:
            served = todo.pop()
            if served not in seen:
                seen.add(served)
                found.append((served, module_imports(served, read(served))))
            continue
        served, imports = found.pop()
        if imports.computed:
            msg = (
                f"{served} has an import() whose path is computed, so this guard can tell neither "
                "what nor when it runs: import a literal path"
            )
            raise ValueError(msg)
        for specifier in (*imports.static, *imports.early):
            target = resolve(served, specifier)
            if target.startswith(FOREIGN):
                foreign.add(target)
            else:
                todo.append(target)
    return foreign


def opening_comment(text: str) -> str:
    """The comment lines at the top of a module."""
    lines = []
    for line in text.splitlines():
        if not line.startswith("//"):
            break
        lines.append(line)
    return "\n".join(lines)


def test_every_served_page_and_every_script_element_is_seen() -> None:
    """The pages the next test walks are the pages the build serves, and every script element
    of each is read: a new page, or a script element written in another form, cannot skip it."""
    pages = served_pages()
    assert {
        "index.html",
        "parity/index.html",
        "budget/index.html",
        "play/index.html",
        "contest/index.html",
        "proof/index.html",
    } <= set(pages), pages
    for page in pages:
        page_scripts(page, site_reader(page))  # refuses a page whose every "<script" it cannot read


def test_no_page_runs_a_third_party_or_repository_module_before_the_check() -> None:
    for page in served_pages():
        foreign = foreign_before_the_check(page, site_reader(page))
        assert not foreign, (
            f"{page} loads {sorted(foreign)} before its own code runs, so before the engine's "
            "check: import it after boot instead (F-98)"
        )


#: A planted page's module, the engine it starts, and the check's boot as the pages write it.
ENGINE = "import { startEngine } from '../engine/client.mjs';\nconst engine = startEngine({});\n"
BOOT = "try {\n  await engine.boot();\n} catch (error) {\n  fail(error);\n  throw error;\n}\n"
LATE_PAGE = {
    "engine/client.mjs": "export function startEngine() {}\n",
    "page/fake.mjs": "export function startEngine() {\n  return { boot: async () => {} };\n}\n",
    "page/b.mjs": "import '../vendor/y.js';\n",
    "page/c.mjs": "await import('../vendor/z.js');\n",
}


def foreign_before_the_check_of(entry: str) -> set[str]:
    """A planted page whose one module script is ``entry``."""
    planted = {**LATE_PAGE, "page/a.mjs": entry}
    html = '<script type="module" src="./a.mjs"></script>'
    return foreign_before_the_check("page/index.html", html, planted.__getitem__)


def test_an_import_after_the_engine_s_check_is_not_counted() -> None:
    """The positive control: the form the pages use, and the bare boot."""
    assert foreign_before_the_check_of(ENGINE + BOOT + "await import('../vendor/z.js');\n") == set()
    assert (
        foreign_before_the_check_of(
            ENGINE + "await engine.boot();\nconst { z } = await import('../vendor/z.js');\n"
        )
        == set()
    )


@pytest.mark.parametrize(
    ("entry", "found"),
    [
        (ENGINE + "await import('../vendor/z.js');\n" + BOOT, {"vendor/z.js"}),
        (
            ENGINE + "async function later() {\n  return import('../vendor/z.js');\n}\n" + BOOT,
            {"vendor/z.js"},
        ),
        (ENGINE + "engine.boot();\nawait import('../vendor/z.js');\n", {"vendor/z.js"}),
        (
            ENGINE + "try {\n  await engine.boot();\n} catch (error) {\n  fail(error);\n}\n"
            "await import('../vendor/z.js');\n",
            {"vendor/z.js"},
        ),
        (
            "const engine = other();\nawait engine.boot();\nawait import('../vendor/z.js');\n",
            {"vendor/z.js"},
        ),
        (ENGINE + "await import('./b.mjs');\n" + BOOT, {"vendor/y.js"}),
        ("import './c.mjs';\n" + ENGINE + BOOT, {"vendor/z.js"}),
        (
            "function startEngine() {\n  return { boot: async () => {} };\n}\n"
            "const engine = startEngine({});\nawait engine.boot();\n"
            "await import('../vendor/z.js');\n",
            {"vendor/z.js"},
        ),
        (
            "import { startEngine } from './fake.mjs';\nconst engine = startEngine({});\n"
            "await engine.boot();\nawait import('../vendor/z.js');\n",
            {"vendor/z.js"},
        ),
        (
            ENGINE + "try {\n  const engine = { boot: async () => {} };\n  await engine.boot();\n"
            "} catch (error) {\n  throw error;\n}\nawait import('../vendor/z.js');\n",
            {"vendor/z.js"},
        ),
        (
            ENGINE + "try {\n  engine.boot = async () => {};\n  await engine.boot();\n"
            "  function engine() {}\n} catch (error) {\n  throw error;\n}\n"
            "await import('../vendor/z.js');\n",
            {"vendor/z.js"},
        ),
    ],
    ids=[
        "before-the-boot",
        "in-a-function",
        "boot-not-awaited",
        "boot-failure-caught",
        "not-the-engine",
        "own-module-imported-early",
        "helper-module-top-level",
        "a-start-engine-of-its-own",
        "a-start-engine-from-elsewhere",
        "an-engine-of-the-try-s-own",
        "an-engine-hoisted-in-the-try",
    ],
)
def test_an_import_the_guard_cannot_show_runs_after_the_check_is_counted(
    entry: str, found: set[str]
) -> None:
    """CodeRabbit on #167: the page guard read static imports only, so an ``import()`` before the
    engine's check passed it (the browser spec measures that case, in three engines)."""
    assert foreign_before_the_check_of(entry) == found


def test_a_computed_import_in_a_page_is_refused() -> None:
    with pytest.raises(ValueError, match="computed"):
        foreign_before_the_check_of(
            ENGINE + BOOT + "const p = '../vendor/z.js';\nawait import(p);\n"
        )


def worker_runs_unchecked(read: Callable[[str], str] = site_reader) -> set[str]:
    """The third-party and repository modules the worker imports, so runs unchecked: by static
    import, and by ``import()`` with a literal path, from every own module it reaches either way.
    An ``import()`` whose path is computed is refused, since this test could not name what it
    runs (CodeRabbit on #167)."""
    return static_closure(WORKER, read, dynamic=True)[1]


def test_the_worker_names_every_module_it_runs_unchecked() -> None:
    assert worker_runs_unchecked() == WORKER_UNCHECKED
    comment = opening_comment(site_reader(WORKER))
    for path in sorted(WORKER_UNCHECKED):
        assert path in comment, f"the worker's opening comment does not name {path}"


def test_a_page_importing_a_third_party_module_statically_is_caught() -> None:
    """The negative control: the contest page as it was before its repair."""
    planted = {
        "contest/contest.mjs": (
            "import { startEngine } from '../engine/client.mjs';\n"
            "import { sha256 } from '../vendor/noble-hashes/sha2.js';\n"
            "const later = await import('../vendor/noble-hashes/hmac.js');\n"
        ),
        "engine/client.mjs": "export function startEngine() {}\n",
    }
    own, foreign = static_closure("contest/contest.mjs", planted.__getitem__)
    assert own == {"contest/contest.mjs", "engine/client.mjs"}
    assert foreign == {"vendor/noble-hashes/sha2.js"}


def test_a_multi_line_import_and_a_re_export_are_read() -> None:
    planted = {
        "page/a.mjs": (
            "import {\n  x,\n  y,\n} from './b.mjs';\nexport { z } from '../vendor/z.js';\n"
        ),
        "page/b.mjs": 'export * from "../repo/scripts/beacon/confirm_core.mjs";\n',
    }
    own, foreign = static_closure("page/a.mjs", planted.__getitem__)
    assert own == {"page/a.mjs", "page/b.mjs"}
    assert foreign == {"vendor/z.js", "repo/scripts/beacon/confirm_core.mjs"}


def test_a_worker_import_left_unnamed_is_caught() -> None:
    planted = {
        WORKER: (
            "// The engine. It imports vendor/pyodide/pyodide.mjs unchecked.\n"
            "import { verify } from './provenance.mjs';\n"
            "const { loadPyodide } = await import('../vendor/pyodide/pyodide.mjs');\n"
        ),
        "engine/provenance.mjs": "import { sha256 } from '../vendor/noble-hashes/sha2.js';\n",
    }
    assert worker_runs_unchecked(planted.__getitem__) == {
        "vendor/noble-hashes/sha2.js",
        "vendor/pyodide/pyodide.mjs",
    }
    assert "vendor/noble-hashes/sha2.js" not in opening_comment(planted[WORKER])


def test_every_form_of_a_module_script_element_is_read() -> None:
    """CodeRabbit on #167 (F-101): attributes in either order, quoted either way or not at all,
    in any case, with spaces around the equals sign."""
    html = (
        "<script src='./a.mjs' type=module></script>\n"
        '<SCRIPT TYPE="Module" SRC="./b.mjs"></SCRIPT>\n'
        '<script type="module" src="./c.mjs"></script>\n'
        "<script\n  type = 'module'\n  src = ./d.mjs ></script>\n"
    )
    scripts = page_scripts("page/index.html", html)
    assert scripts.modules == ("page/a.mjs", "page/b.mjs", "page/c.mjs", "page/d.mjs")
    assert scripts.elements == 4


def test_an_inline_module_script_is_read() -> None:
    html = '<script type="module">import { x } from "../vendor/z.js";</script>'
    assert foreign_before_the_check("page/index.html", html, NO_FILES.__getitem__) == {
        "vendor/z.js"
    }


def test_every_script_but_a_module_script_or_the_import_map_is_refused() -> None:
    """A classic script runs while the page is parsed, before any module, and may ``import()``.

    This guard reads a module script and the import map only, so every other script element is
    refused, whatever its source (an inline one, the site's own, or a third party's: truth session
    8, F-105) and whatever its type. It keeps no table of the types a browser runs: a type with
    parameters runs in none of Chromium 160, Firefox 162 and WebKit 27.2 (measured 2026-12-19, so
    CodeRabbit's report on #167 that one does was wrong), and the table could still fall behind an
    engine. The site has a module script and an import map only.
    """
    own = {"page/theme.js": "import('../vendor/z.js');\n"}
    for html in (
        "<script>import('../vendor/z.js');</script>",
        '<script src="./theme.js"></script>',
        '<script type="text/javascript" src="../repo/scripts/y.js"></script>',
        '<script type="text/javascript;charset=utf-8" src="../repo/scripts/y.js"></script>',
        '<script type="text/plain" src="../vendor/z.js"></script>',
        '<script language="javascript1.6" src="../vendor/z.js"></script>',
        '<script type="module;charset=utf-8" src="../vendor/z.js"></script>',
        '<script type="importmap;x">{"imports": {"./a.mjs": "../vendor/z.js"}}</script>',
    ):
        with pytest.raises(ValueError, match="a classic script"):
            foreign_before_the_check("page/index.html", html, own.__getitem__)


def test_an_import_after_another_statement_on_its_line_is_read() -> None:
    """CodeRabbit on #167 (F-101): a static import may follow a ``;``, a ``}`` or a comment."""
    planted = {
        "page/a.mjs": (
            "const x = 1; import { a } from '../vendor/z.js';\n"
            "function f() {} import '../vendor/y.js';\n"
            "/* note */ export * from '../repo/w.mjs';\n"
        ),
    }
    _own, foreign = static_closure("page/a.mjs", planted.__getitem__)
    assert foreign == {"vendor/z.js", "vendor/y.js", "repo/w.mjs"}


def test_an_import_with_a_comment_or_another_line_terminator_inside_is_read() -> None:
    """CodeRabbit on #167: the scan's pattern read neither ``import /* c */ '...'`` nor a comment
    holding a quote inside the braces. Nor did it read an import after a line terminator other
    than LF, or after a space other than a tab or a space: JavaScript has more of each."""
    planted = {
        "page/a.mjs": (
            "import /* c */ '../vendor/z.js';\n"
            "import { a /* it's */ } from '../vendor/y.js';\n"
            "x();\u2028import '../vendor/w.js';\n"
            "x();\u00a0import '../vendor/v.js';\n"
            "export /* c */ * from '../repo/u.mjs';\n"
        ),
    }
    _own, foreign = static_closure("page/a.mjs", planted.__getitem__)
    assert foreign == {"vendor/z.js", "vendor/y.js", "vendor/w.js", "vendor/v.js", "repo/u.mjs"}


def test_a_module_that_does_not_parse_is_refused() -> None:
    planted = {"page/a.mjs": "import { from '../vendor/z.js';\n"}
    with pytest.raises(ValueError, match="does not parse"):
        static_closure("page/a.mjs", planted.__getitem__)


def test_every_literal_import_in_the_worker_is_read() -> None:
    """A space or a comment may stand between ``import`` and its parenthesis."""
    planted = {WORKER: "await import ('../vendor/x.js');\nawait import/* c */('../repo/y.mjs');\n"}
    assert worker_runs_unchecked(planted.__getitem__) == {"vendor/x.js", "repo/y.mjs"}


def test_a_literal_import_with_a_comment_or_options_in_its_parentheses_is_read() -> None:
    """The grammar reads a comment inside the parentheses as one more node, so a literal path
    with a comment before it, or with an options argument after it, is still a literal path."""
    planted = {
        WORKER: (
            "await import(/* c */ '../vendor/w.js');\n"
            "await import('../vendor/v.js', { with: { type: 'json' } });\n"
        )
    }
    assert worker_runs_unchecked(planted.__getitem__) == {"vendor/w.js", "vendor/v.js"}


def test_what_the_grammar_reads_but_a_module_does_not_have_is_refused() -> None:
    """tree-sitter's grammar reads an HTML-like comment, which only a classic script has, and JSX,
    which no engine runs. Where it reads either, an engine reads the text otherwise (V8 refuses a
    module with an HTML-like comment, measured 2026-12-19), so the guard cannot follow it."""
    for text in (
        "x();\n--> import('../vendor/z.js');\n",
        "const y = <a>import('../vendor/z.js')</a>;\n",
    ):
        with pytest.raises(ValueError, match="not module syntax"):
            worker_runs_unchecked({WORKER: text}.__getitem__)


def test_a_computed_import_in_the_worker_is_refused() -> None:
    """CodeRabbit on #167: an ``import()`` whose path is computed names no module this test can
    read, so the worker could run a third-party module its opening comment never names."""
    planted = {
        WORKER: (
            "import { a } from './b.mjs';\n"
            "const p = '../vendor/noble-hashes/hmac.js';\n"
            "await import(p);\n"
        ),
        "engine/b.mjs": "export const a = 1;\n",
    }
    with pytest.raises(ValueError, match="computed"):
        worker_runs_unchecked(planted.__getitem__)


def test_an_own_module_the_worker_imports_by_import_is_read() -> None:
    """CodeRabbit on #167: an own module the worker reaches by ``import()`` was never read, so a
    third-party module it imports ran unnamed. Read here through two such modules and a cycle."""
    planted = {
        WORKER: "// The engine.\nconst { x } = await import('./extra.mjs');\n",
        "engine/extra.mjs": (
            "import { hmac } from '../vendor/noble-hashes/hmac.js';\n"
            "import './worker.mjs';\n"
            "export const x = await import('./deeper.mjs');\n"
        ),
        "engine/deeper.mjs": "export { verify } from '../repo/scripts/beacon/confirm_core.mjs';\n",
    }
    assert worker_runs_unchecked(planted.__getitem__) == {
        "vendor/noble-hashes/hmac.js",
        "repo/scripts/beacon/confirm_core.mjs",
    }


def test_a_computed_import_in_an_own_module_the_worker_imports_is_refused() -> None:
    planted = {
        WORKER: "// The engine.\nawait import('./extra.mjs');\n",
        "engine/extra.mjs": "const p = '../vendor/noble-hashes/hmac.js';\nawait import(p);\n",
    }
    with pytest.raises(ValueError, match="computed"):
        worker_runs_unchecked(planted.__getitem__)


#: Spellings that fetch a file from ``vendor/`` or ``repo/`` on the test server, on the Windows
#: laptop (measured 2026-12-19, F-104): a doubled slash and a percent-escape (F-103); an empty
#: segment that ``..`` removes, an encoded slash and an encoded ``..`` (CodeRabbit on #167); and an
#: encoded backslash, a backslash, capitals, a trailing dot and a trailing space, which no review
#: named. F-103's reading took the fourth for the site's own ``z.js``, and the last five for own
#: files that do not exist.
OTHER_SPELLINGS = (
    "..//vendor/z.js",
    "../%76endor/z.js",
    "../%72epo/w.mjs",
    "./../vendor//../z.js",
    "../%2fvendor/z.js",
    "./..%2fvendor/z.js",
    "../vendor%5cz.js",
    "../vendor\\\\z.js",
    "../VENDOR/z.js",
    "../vendor./z.js",
    "../vendor /z.js",
)


def test_a_spelling_the_browser_or_a_host_could_read_another_way_is_refused() -> None:
    """Each of them is refused, not read: a refused spelling fails this guard, whatever it reaches.

    The site's own code spells every path plainly, and the next test holds it to that.
    """
    for specifier in OTHER_SPELLINGS:
        planted = {"page/a.mjs": f"import '{specifier}';\n", "z.js": ""}
        with pytest.raises(ValueError, match="not plainly spelled"):
            static_closure("page/a.mjs", planted.__getitem__)


def test_a_specifier_is_relative_only_as_the_browser_reads_it() -> None:
    """Only ``/``, ``./`` and ``../`` start a relative specifier: ``..%2f`` and ``.x/`` are bare.

    The browser refuses to resolve ``..%2fvendor/x.js`` ("Failed to resolve module specifier",
    measured 2026-12-19, F-104), so the guard refuses it too, before any decoding.
    """
    for specifier in ("..%2fvendor/x.js", ".x/y.js"):
        with pytest.raises(ValueError, match="a bare name"):
            static_closure("page/a.mjs", {"page/a.mjs": f"import '{specifier}';\n"}.__getitem__)


def test_a_path_from_the_host_s_root_is_refused() -> None:
    """``/x`` names the host's root: the site's own on the deployed host, the test server's above
    every site. The two differ, so the guard does not read it (F-104)."""
    with pytest.raises(ValueError, match="the host's root"):
        resolve("page/a.mjs", "/vendor/z.js")


def test_a_base_element_is_refused() -> None:
    """A base element changes where each relative URL of the page leads, and this guard reads them
    from the page's own URL (truth session 8, F-105)."""
    html = '<base href="../vendor/"><script type="module" src="./z.js"></script>'
    with pytest.raises(ValueError, match="a base element"):
        foreign_before_the_check("page/index.html", html, {"page/z.js": ""}.__getitem__)


def test_an_import_map_that_maps_a_path_is_refused() -> None:
    """An import map may map a path as well as a bare name, and the page's own ``./b.mjs`` would
    then fetch ``vendor/z.js``. This guard does not read where a mapped path leads, so only bare
    names may be mapped, at the top level or in a scope (truth session 8, F-105)."""
    module = '<script type="module">import "./b.mjs";</script>'
    for mapping in (
        '{"imports":{"./b.mjs":"../vendor/z.js"}}',
        '{"imports":{"/page/":"/vendor/"}}',
        '{"scopes":{"./":{"./b.mjs":"../vendor/z.js"}}}',
        '{"imports":{"http://127.0.0.1/page/b.mjs":"../vendor/z.js"}}',
        "{not json",
    ):
        html = f'<script type="importmap">{mapping}</script>{module}'
        with pytest.raises(ValueError, match="import map"):
            foreign_before_the_check("page/index.html", html, {"page/b.mjs": ""}.__getitem__)


def test_an_import_map_of_bare_names_is_read() -> None:
    """The positive control: the contest page's own form, bare prefixes with their integrity, and
    the page's module read after it (CodeRabbit on #167: a control that read no module showed
    only that the map was not refused)."""
    mapping = (
        '{"imports":{"@noble/hashes/":"../vendor/noble-hashes/"},'
        '"integrity":{"../vendor/noble-hashes/sha2.js":"sha384-x"}}'
    )
    module = '<script type="module" src="./a.mjs"></script>'
    html = f'<script type="importmap">{mapping}</script>{module}'
    read: list[str] = []

    def reader(path: str) -> str:
        read.append(path)
        return ""

    assert not foreign_before_the_check("page/index.html", html, reader)
    assert read == ["page/a.mjs"]


# Three fragments that the browsers read otherwise than html.parser does (measured 2026-12-19 in
# Chromium, Firefox and WebKit, against CPython 3.11.15). A script element never closed is in the
# browser's document, and html.parser reports none. A script holding "<!--<script>" goes on, in the
# browser, past the first "</script>" to the next: html.parser stops at the first, so it misses the
# static import after it, which the browser's module would fetch. A comment holds no element for
# either, but its "<script" is counted, so it is refused too: the guard reads a page whole or not
# at all.
UNREADABLE = {
    "a script element never closed": '<script type="module" src="./a.mjs">',
    "a script that holds <!--<script>": (
        '<script type="module">\nconst s = `<!--<script>\n</script>\n`; '
        "import '../vendor/x.js'; const t = `\n-->`;\n</script>"
    ),
    "a script element in a comment": (
        '<!-- <script type="module" src="../vendor/x.js"></script> -->'
    ),
}


@pytest.mark.parametrize("html", UNREADABLE.values(), ids=list(UNREADABLE))
def test_a_page_this_guard_cannot_read_whole_is_refused(html: str) -> None:
    with pytest.raises(ValueError, match="cannot read whole"):
        page_scripts("page/index.html", html)


def test_an_import_map_is_read_and_not_run() -> None:
    html = (
        '<script type="importmap">{"imports":{}}</script>'
        '<script type="module" src="./a.mjs"></script>'
    )
    scripts = page_scripts("page/index.html", html)
    assert scripts == PageScripts(modules=("page/a.mjs",), inline=(), elements=2)


def test_a_data_block_is_refused_though_no_browser_runs_it() -> None:
    """The guard keeps no table of the types a browser runs, so it refuses a data block too."""
    html = '<script type="application/json">{"src":"../vendor/z.js"}</script>'
    with pytest.raises(ValueError, match="type 'application/json'"):
        page_scripts("page/index.html", html)


def test_a_type_is_read_only_as_every_engine_reads_it() -> None:
    """ASCII case is ignored, and nothing else, as the HTML standard reads ``module`` and
    ``importmap`` (steps 10, 12 and 13 of "prepare the script element", checked 2026-12-19). Its
    one stripping of whitespace is in the test for a classic script (step 11). Firefox 162 strips
    whitespace around ``module`` and ``importmap`` too, and runs the element; Chromium 160 and
    WebKit 27.2 do not run it (measured 2026-12-19; CodeRabbit on #167). So a padded type is
    refused, as is a parameter or a no-break space, which no engine reads as either."""
    for spelled in ("module", "Module", "MODULE"):
        assert script_kind({"type": spelled}) == "module"
    assert script_kind({"type": "importMap"}) == "importmap"
    for spelled in (
        " module ",
        "\tmodule\n",
        "module\f",
        " importmap ",
        "\u00a0module",
        "module;charset=utf-8",
        "text/module",
        "",
        "text/javascript",
    ):
        assert script_kind({"type": spelled}) == "other"
    assert script_kind({"language": "module"}) == "other"
    assert script_kind({}) == "other"


def test_a_path_that_leaves_the_site_is_refused() -> None:
    with pytest.raises(ValueError, match="leaves the site"):
        resolve("a.mjs", "../vendor/z.js")
    with pytest.raises(ValueError, match="bare name"):
        resolve("page/a.mjs", "@noble/hashes/sha2.js")
