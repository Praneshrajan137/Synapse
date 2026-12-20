"""The confirmatory attempt's map, rebuilt in the browser byte for byte (truth session 8, G).

``python -m scripts.proof_map --check`` rebuilds every file of ``docs/truth/proof/map/`` from the
attempt's committed parts with the frozen runner's code, and compares each with the committed file.
This module does the same in the browser's worker, through the same functions, unchanged:

- ``scripts.proof_map.recompute``: ``load_inputs``, ``load_parts`` and ``differences``;
- ``scripts.confirm.run``: ``analyse_world``, ``replicates``, ``replicate_seed`` and
  ``sums_digest``;
- ``scripts.proof_map``'s ``render`` and ``words``.

:func:`recompute` and :func:`build` mirror ``recompute.recompute`` and ``__main__.build`` line for
line, with two substitutions, each named on the page (S8-D-07):

1. **NumPy's version is recorded, not refused.** ``recompute`` refuses any numpy but freeze C's
   2.4.4, and the browser runs Pyodide's 2.4.6. The analysis records the version it ran under in
   one field, ``analysis.numpy``. Here that field must be the browser's own version, and in the
   committed results the runner's. Every other field must be equal (S8-M-36: every number is).
2. **The round's signature is verified by the page, not here.** ``recompute`` verifies it with
   ``synapse_beacon``, whose ``py_ecc`` the browser does not load. :func:`head` gives the page the
   signature the committed results name, and the page verifies it with the stamped verifier
   ``scripts/beacon/confirm_core.mjs`` before it asks for the map; :func:`check` returns the
   signature the recompute used, and the page refuses unless it is the one it verified.

Reading the attempt's committed signature here is the attempt boundary's one sanctioned
exception: the map's own recompute (PROOF.md).
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import TYPE_CHECKING, Any, Final

from synapse_web.jsondiff import first_difference

if TYPE_CHECKING:
    from scripts.proof_map.recompute import Inputs

__all__ = ["ENVIRONMENT_FIELD", "Refused", "build", "check", "handle", "head", "recompute"]

#: The one analysis field that records the environment, not the data (S8-D-07, substitution 1).
ENVIRONMENT_FIELD: Final[str] = "numpy"
#: The blind words' sums, stamped before the round; they seal the attempt's record (F-86).
BLIND: Final[str] = "docs/truth/proof/SHA256SUMS-BLIND"
#: The claims the page shows in words, from the rebuilt ``map.json``.
CLAIMS: Final[tuple[str, ...]] = ("C1", "C2", "C3")


class Refused(SystemExit):
    """``recompute``'s refusal of results that are not their parts' own, with where they differ.

    Its message is the frozen ``recompute``'s, word for word. The page also shows the first field
    that differs.
    """

    def __init__(self, name: str, problems: list[str], first: str | None) -> None:
        super().__init__(f"{name}: not its parts' own in {', '.join(problems)}")
        self.name = name
        self.problems = problems
        self.first = first


def recompute(inputs: Inputs) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """``scripts.proof_map.recompute.recompute``, line for line, with S8-D-07's substitutions.

    Returns the committed results, now shown to be the parts' own, and what was substituted:
    each world's numpy (as recorded, and here) and the signature the page must have verified.

    Raises:
        Refused: A world's committed results are not its parts' own.
        SystemExit: The analysis does not record numpy as substitution 1 expects, or the two worlds
            name different signatures.
    """
    import numpy as np

    from scripts.confirm import run as runner
    from scripts.proof_map import recompute as frozen

    dry = inputs.kind == "dry-run"
    parts = frozen.load_parts(inputs.parts)
    power = json.loads((runner.COMPOSITION / "power.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    substituted: dict[str, Any] = {
        "numpy": {},
        "round": None if dry else runner.ROUND,
        "signature": None,
    }
    for world in frozen.WORLDS:
        name = f"{inputs.results_label}-{world}.json"
        committed: dict[str, Any] = json.loads((inputs.results / name).read_text(encoding="utf-8"))
        signature = runner.DRY_SIGNATURE if dry else bytes.fromhex(str(committed["signature"]))
        if not dry:
            # Substitution 2: the page verifies this signature (confirm_core.mjs), not py_ecc here.
            if substituted["signature"] not in (None, signature.hex()):
                raise SystemExit(f"{name}: its signature is not the other world's")
            substituted["signature"] = signature.hex()
        head = {
            "attempt": inputs.results_label,
            "round": None if dry else runner.ROUND,
            "signature": None if dry else signature.hex(),
        }

        def seed_of(j: int, signature: bytes = signature) -> int:
            return runner.replicate_seed(dry, signature, j)

        analysed = runner.analyse_world(
            world,
            [p for p in parts if p.get("world") == world],
            runner.replicates(power, world, dry, 0),
            signature,
            head,
            seed_of,
        )
        # Through the runner's own serialisation (outputs.write_json), so a tuple or a key type
        # cannot pass for a difference: equal means equal as the results file stores it.
        recomputed = json.loads(json.dumps(analysed, sort_keys=True, separators=(",", ":")))
        # Substitution 1: the field that records numpy is named and checked, never skipped.
        here = recomputed.get("analysis", {}).get(ENVIRONMENT_FIELD)
        recorded = committed.get("analysis", {}).get(ENVIRONMENT_FIELD)
        if here != np.__version__ or recorded != runner.NUMPY:
            raise SystemExit(
                f"{name}: the analysis records numpy {here!r} here and {recorded!r} committed; "
                f"expected this browser's {np.__version__} and the runner's {runner.NUMPY}"
            )
        substituted["numpy"][world] = {"recorded": recorded, "here": here}
        recomputed["analysis"][ENVIRONMENT_FIELD] = recorded
        problems = frozen.differences(recomputed, committed, head, runner.sums_digest())
        if problems:
            first = first_difference(
                {key: recomputed.get(key) for key in problems},
                {key: committed.get(key) for key in problems},
            )
            raise Refused(name, problems, first)
        out[world] = committed
    return out, substituted


def build() -> tuple[dict[str, bytes], dict[str, Any]]:
    """``scripts.proof_map.__main__.build``, line for line, through :func:`recompute`.

    Returns every file of the map, by its path under ``docs/truth/proof/map/``, and what
    :func:`recompute` substituted.
    """
    import scripts.proof_map.__main__ as frozen
    from scripts.proof_map import recompute as rc
    from scripts.proof_map import render
    from scripts.proof_map import words as w

    inputs = rc.load_inputs(frozen.INPUTS)
    results, substituted = recompute(inputs)
    dry_runs = {
        world: json.loads((frozen.FROZEN / f"dry-run-{world}.json").read_text(encoding="utf-8"))
        for world in rc.WORLDS
    }
    words = w.load()
    template = (frozen.ROOT / "docs" / "truth" / "proof" / "PROOF.template.md").read_text(
        encoding="utf-8"
    )
    deviations, checked = inputs.deviations, inputs.checked()
    files = {
        "MAP.md": render.map_markdown(
            results, dry_runs, inputs.kind, frozen.ROUND, words, deviations, checked
        ).encode("utf-8"),
        "PROOF.md": render.proof_markdown(
            results, inputs.kind, frozen.ROUND, words, template, deviations, checked
        ).encode("utf-8"),
        "map.json": render.map_json(
            results, inputs.kind, inputs.label, frozen.ROUND, words, deviations, checked
        ),
    }
    for world in rc.WORLDS:
        files[f"figures/forest-{world}.svg"] = render.forest_svg(
            world, results[world]["analysis"], words
        ).encode("utf-8")
        files[f"per-item-{world}.csv"] = render.per_item_csv(results[world]).encode("utf-8")
    files["SHA256SUMS-MAP"] = render.sums(files)
    return files, substituted


def head() -> dict[str, Any]:
    """What the page checks before the map is rebuilt: the round and the signature the committed
    results name, and two seeds the run derived from that signature, as the results record them.

    The page derives both seeds again in JavaScript from the signature it verified: replicate 0's
    (PREREG-1 section 5, ``"synapse/prereg-1/confirm/"``) and the bootstrap's (section 7,
    ``"synapse/prereg-1/bootstrap/"``). Seeds travel as decimal strings, since they exceed the
    integers JavaScript holds exactly. :func:`check` then shows the results to be the parts' own.
    """
    from scripts.confirm import run as runner
    from scripts.proof_map import recompute as rc

    inputs = rc.load_inputs(rc.ROOT / "docs" / "truth" / "proof" / "map-inputs.json")
    if inputs.kind != "attempt":
        raise SystemExit(f"map inputs: kind {inputs.kind!r}; the page checks an attempt's map")
    # map-inputs.json changed by design after the round (F-86), so it is bound here to what was
    # sealed before it: the attempt record its nonce names must be listed in SHA256SUMS-BLIND
    # (whose line the page's provenance check then holds it to), and name this round and freeze C.
    record_path = f"docs/truth/confirm/attempts/{inputs.nonce}.json"
    blind = (rc.ROOT / BLIND).read_text(encoding="utf-8")
    listed = {line.split(maxsplit=1)[1].lstrip("*").strip() for line in blind.splitlines() if line}
    if record_path not in listed:
        raise SystemExit(f"map inputs: the attempt {inputs.nonce} has no record sealed in {BLIND}")
    record = json.loads((rc.ROOT / record_path).read_text(encoding="utf-8"))
    if record.get("nonce") != inputs.nonce or record.get("round") != runner.ROUND:
        raise SystemExit(f"{record_path}: its nonce and round are not the inputs' and the run's")
    if record.get("freeze_c_sums_sha256") != runner.sums_digest():
        raise SystemExit(f"{record_path}: its freeze C sums digest is not this checkout's")
    worlds: dict[str, Any] = {}
    signatures = set()
    for world in rc.WORLDS:
        name = f"{inputs.results_label}-{world}.json"
        committed = json.loads((inputs.results / name).read_text(encoding="utf-8"))
        first = committed["rows"]["N"][0]
        if first["j"] != 0:
            raise SystemExit(f"{name}: cell N's first row is replicate {first['j']}, not 0")
        signatures.add(str(committed["signature"]))
        worlds[world] = {
            "round": committed["round"],
            "replicate_0_seed": str(first["seed"]),
            "bootstrap_seed": str(committed["analysis"]["seed"]),
        }
    if len(signatures) != 1:
        raise SystemExit("the two worlds' results name different signatures")
    return {
        "round": runner.ROUND,
        "signature": signatures.pop(),
        "attempt": inputs.results_label,
        "label": inputs.label,
        "attempt_record": {
            "path": record_path,
            "created_utc": record.get("created_utc"),
            "commit": record.get("commit"),
        },
        "worlds": worlds,
    }


def _first_byte(mine: bytes, theirs: bytes) -> int | None:
    """The offset of the first byte that differs; ``None`` when the two are equal."""
    for offset, (a, b) in enumerate(zip(mine, theirs, strict=False)):
        if a != b:
            return offset
    return None if len(mine) == len(theirs) else min(len(mine), len(theirs))


def _row(name: str, data: bytes, committed: bytes | None) -> dict[str, Any]:
    """One file's comparison: its size and SHA-256 here and as committed, and the first byte that
    differs."""
    return {
        "file": name,
        "equal": committed == data,
        "bytes": len(data),
        "committed_bytes": None if committed is None else len(committed),
        "sha256": hashlib.sha256(data).hexdigest(),
        "committed_sha256": None if committed is None else hashlib.sha256(committed).hexdigest(),
        "first_byte": None
        if committed == data
        else _first_byte(data, b"" if committed is None else committed),
    }


def check() -> dict[str, Any]:
    """Rebuild the map and compare every file with the committed one, as ``--check`` does.

    Like ``--check``, a committed file the build does not make counts against the map
    (``extra``). When the results are not their parts' own, no file is rendered (``refused``).
    Afterwards freeze W's run-time check runs again, as after every computation in the browser.
    """
    import scripts.proof_map.__main__ as frozen
    from scripts.proof_map import recompute as rc
    from synapse_web import boot

    started = time.perf_counter()
    try:
        files, substituted = build()
    except Refused as refused:
        return {
            "equal": False,
            "refused": {
                "results": refused.name,
                "problems": refused.problems,
                "first": refused.first,
            },
            "files": [],
            "extra": [],
            "seconds": time.perf_counter() - started,
            "frozen_files_rechecked": boot.recheck(),
        }
    rows = []
    for name, data in sorted(files.items()):
        path = frozen.OUT / name
        rows.append(_row(name, data, path.read_bytes() if path.is_file() else None))
    extra = sorted(
        p.relative_to(frozen.OUT).as_posix() for p in frozen.OUT.rglob("*") if p.is_file()
    )
    extra = [name for name in extra if name not in files]
    shown = json.loads(files["map.json"])
    return {
        "equal": all(row["equal"] for row in rows) and not extra,
        "refused": None,
        "files": rows,
        "extra": extra,
        "substituted": substituted,
        "round": shown["round"],
        "headline": shown["headline"]["found"],
        "world_compare": shown["world_compare"],
        "claims": {
            world: {claim: shown["worlds"][world]["sentences"][claim] for claim in CLAIMS}
            for world in rc.WORLDS
        },
        "seconds": time.perf_counter() - started,
        "frozen_files_rechecked": boot.recheck(),
    }


def handle(action: str, payload_json: str) -> str:
    """The worker's entry point: ``head`` or ``map`` (neither takes a payload), as canonical
    JSON."""
    json.loads(payload_json)
    if action == "head":
        out = head()
    elif action == "map":
        out = check()
    else:
        raise ValueError(f"unknown action {action!r}")
    return json.dumps(out, sort_keys=True, separators=(",", ":"))
