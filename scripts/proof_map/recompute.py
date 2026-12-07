"""Recompute each world of a confirmatory run from its committed parts, with the frozen code.

The map is a pure function of the committed parts. :func:`recompute` reads every part, rebuilds both
worlds through ``scripts.confirm.run.analyse_world`` (the frozen merge's own path, minus the round's
fetch and the attempt's checks), and refuses unless the result equals the committed results in every
field the merge computes and they hold no field besides the head, the commit and freeze C's sums
(:func:`differences`). Only ``merge_environment``, where the merge ran, may differ. So
anyone can reproduce every number the map shows from the parts alone, and a results file that is not
the parts' own cannot be rendered.

numpy must be the version freeze C fixes (2.4.4), as for the runner and its merge (S6-D-12): the
analysis does float work no stream digest covers, and the map's bytes depend on every bit.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WORLDS = ("W", "W-d1")
#: What a results document holds beside the world its parts determine (``scripts.confirm.run``'s
#: ``document_for``): the attempt's head, checked against the inputs; the commit the merge ran on,
#: which the run checker ties to ``main``; freeze C's sums digest, checked against the sealed file;
#: and where the merge ran, the one field that may differ.
HEAD = ("attempt", "round", "signature")
RUN = ("commit", "freeze_c_sums_sha256")
MERGE_ONLY = ("merge_environment",)
COMMIT = re.compile(r"[0-9a-f]{40}")
_MISSING = object()


@dataclass(frozen=True)
class Inputs:
    """What the map is drawn from: ``docs/truth/proof/map-inputs.json``. After the round, this file
    alone changes, to point at the attempt."""

    label: str
    kind: str
    nonce: str
    parts: Path
    results: Path
    #: The run's own deviations, each with its number, date, what departs and its effect.
    deviations: tuple[dict[str, str], ...] = ()
    #: The run checker's archived report of the run; the inputs must name it.
    report: Path | None = None

    def checked(self) -> bool:
        """Whether the run checker passed the run in full, as its archived report says. The report
        must be of this run's mode and nonce, and say ok or not in so many words: a report of
        another run, or one that says neither, cannot speak for this one."""
        if self.report is None:
            raise SystemExit("map inputs: no archived report says whether the run checker passed")
        report = json.loads(self.report.read_text(encoding="utf-8"))
        mode, nonce = report.get("mode"), report.get("nonce")
        if mode != self.kind or nonce != self.nonce:
            raise SystemExit(
                f"map inputs: the archived report is of mode {mode!r} and nonce {nonce!r}, "
                f"not this run's {self.kind!r} and {self.nonce!r}"
            )
        ok = report.get("ok")
        if not isinstance(ok, bool):
            raise SystemExit("map inputs: the archived report says neither ok nor not ok")
        return ok

    @property
    def results_label(self) -> str:
        return self.nonce if self.kind == "attempt" else "dry-run"


def load_inputs(path: Path) -> Inputs:
    document = json.loads(path.read_text(encoding="utf-8"))
    kind = str(document["kind"])
    if kind not in ("dry-run", "attempt"):
        raise SystemExit(f"map inputs: kind {kind!r} is neither dry-run nor attempt")
    nonce = str(document.get("nonce") or "")
    if (kind == "attempt") != bool(nonce):
        raise SystemExit("map inputs: an attempt names its nonce, and only an attempt does")
    deviations = document.get("deviations", [])
    fields = {"number", "dated", "what", "effect"}
    if not isinstance(deviations, list) or any(
        not isinstance(d, dict)
        or set(d) != fields
        or not all(isinstance(v, str) for v in d.values())
        for d in deviations
    ):
        raise SystemExit(f"map inputs: each deviation has exactly {sorted(fields)}, as text")
    report = document.get("report")
    if not report:
        raise SystemExit("map inputs: name the run checker's archived report of the run")
    return Inputs(
        label=str(document["label"]),
        kind=kind,
        nonce=nonce,
        parts=ROOT / str(document["parts"]),
        results=ROOT / str(document["results"]),
        deviations=tuple(dict(d) for d in deviations),
        report=ROOT / str(report) if report else None,
    )


def check_signature(round_number: int, signature_hex: str) -> None:
    """Refuse a signature that is not drand quicknet's of ``round_number``, by PREREG-1's sealed
    key: the parts and results of an attempt are consistent with any signature, so the map
    verifies the one it says the seeds came from."""
    import synapse_beacon

    if not synapse_beacon.verify(round_number, signature_hex):
        raise SystemExit(f"the signature is not drand's of round {round_number}")


def part_bytes(path: Path) -> bytes:
    """A part's bytes as the run uploaded them (LF), from a ``.json`` or a ``.json.gz`` file."""
    data = path.read_bytes()
    if path.name.endswith(".gz"):
        data = gzip.decompress(data)
    return data.replace(b"\r\n", b"\n")


def load_parts(folder: Path) -> list[dict[str, Any]]:
    """Every part under ``folder``, each with the sha256 of its bytes, as the runner's own
    ``load_parts`` reads them."""
    parts = []
    for path in sorted(folder.glob("part-*.json*")):
        data = part_bytes(path)
        part: dict[str, Any] = json.loads(data.decode("utf-8"))
        part["_sha256"] = hashlib.sha256(data).hexdigest()
        parts.append(part)
    if not parts:
        raise SystemExit(f"no parts under {folder}")
    return parts


def differences(
    recomputed: dict[str, Any], committed: dict[str, Any], head: dict[str, Any], sums: str | None
) -> list[str]:
    """Every field in which ``committed`` is not its parts' own, by name; empty when it is.

    Each field the parts determine must equal the recomputation, as the results file stores it. The
    head must be the inputs' own, freeze C's sums digest the sealed one, and the commit a full
    hash. No other field may be present, so nothing the parts did not determine can reach the
    map."""
    out = []
    for key in sorted(set(recomputed) | set(committed)):
        if key in HEAD or key in RUN or key in MERGE_ONLY:
            continue
        if recomputed.get(key, _MISSING) != committed.get(key, _MISSING):
            out.append(key)
    out += [key for key in HEAD if committed.get(key, _MISSING) != head[key]]
    if sums is None or committed.get("freeze_c_sums_sha256") != sums:
        out.append("freeze_c_sums_sha256")
    if COMMIT.fullmatch(str(committed.get("commit"))) is None:
        out.append("commit")
    out += [key for key in MERGE_ONLY if key not in committed]
    return out


def recompute(inputs: Inputs) -> dict[str, dict[str, Any]]:
    """Both worlds, recomputed from the parts and checked equal to the committed results; returns
    the committed results, now shown to be the parts' own."""
    import numpy as np

    from scripts.confirm import run as runner

    if np.__version__ != runner.NUMPY:
        raise SystemExit(
            f"numpy {np.__version__}: the map is computed with freeze C's {runner.NUMPY}"
        )
    dry = inputs.kind == "dry-run"
    parts = load_parts(inputs.parts)
    power = json.loads((runner.COMPOSITION / "power.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    for world in WORLDS:
        name = f"{inputs.results_label}-{world}.json"
        committed: dict[str, Any] = json.loads((inputs.results / name).read_text(encoding="utf-8"))
        signature = runner.DRY_SIGNATURE if dry else bytes.fromhex(str(committed["signature"]))
        if not dry:
            check_signature(runner.ROUND, signature.hex())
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
        problems = differences(recomputed, committed, head, runner.sums_digest())
        if problems:
            raise SystemExit(f"{name}: not its parts' own in {', '.join(problems)}")
        out[world] = committed
    return out
