"""Write freeze C's ``freeze-c.json`` and ``SHA256SUMS-C`` from the committed tree.

    python -m scripts.truth.make_freeze_c --date YYYY-MM-DD

Run once, from the repository root, on the commit freeze C is taken from (``main`` after the
composition's and the runner's pull requests merged, with ``FREEZE-C.md`` and ``check_freeze_c.py``
in place and committed); then run ``python -I docs/truth/sealed/check_freeze_c.py``. It refuses
unless all of these hold:
- every frozen file is committed unchanged (the sums are of the bytes git stores);
- no untracked file sits in a code tree the freeze closes;
- the power run's composition commit holds this commit's whole frozen arm (``git diff``): the
  kernel, the challenger harness, power itself, the parameters, and the world's and the
  challengers' records.
  The power record names that commit and not a code digest, so this is how it is checked.

The frozen set is truth session 6's (gate, stage E):

- every tracked file of the challengers and the composition (``synapse_kernel/challengers/``), the
  analysis (``synapse_kernel/proof/``), the challenger harness and the fit
  (``scripts/challengers/``) and the runner (``scripts/confirm/``), which are also closed trees;
- the records of the components and of the composition (``docs/truth/challengers/``,
  ``docs/truth/composition/``): thresholds, kappa tables, trust maps and their looks, parameters,
  power and the dry run, for both worlds;
- the tests that define a defect (PREREG-1 section 5: "a failure of a test committed before freeze
  C"): ``tests/kernel/challengers/``, ``tests/kernel/proof/``, ``tests/confirm/``, and the package
  marker ``tests/kernel/__init__.py``. The digests of the shared test context (the root
  ``conftest.py`` and ``pyproject.toml``, not frozen) and the invocation are recorded;
- the beacon verifier the runner uses and its requirement, the two ADRs, the PREREG-1 seal's and
  freeze W's and deviation 1's sums (the chain), and the freeze's own document, JSON and checker.

It is not a check: only the checker judges the freeze.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SEALED = ROOT / "docs" / "truth" / "sealed"
CLOSED = [
    "synapse_kernel/challengers",
    "synapse_kernel/proof",
    "scripts/challengers",
    "scripts/confirm",
]
TREES = [
    *CLOSED,
    "docs/truth/challengers",
    "docs/truth/composition",
    "tests/kernel/challengers",
    "tests/kernel/proof",
    "tests/confirm",
]
SINGLE = [
    "tests/kernel/__init__.py",
    "synapse_beacon/__init__.py",
    "synapse_beacon/requirements.txt",
    "docs/adr/ADR-063-the-composition.md",
    "docs/adr/ADR-064-the-analysis-and-the-runner.md",
    "docs/truth/sealed/SHA256SUMS",
    "docs/truth/sealed/SHA256SUMS-W",
    "docs/truth/sealed/SHA256SUMS-D1",
]
OWN = [
    "docs/truth/sealed/FREEZE-C.md",
    "docs/truth/sealed/freeze-c.json",
    "docs/truth/sealed/check_freeze_c.py",
]
CHAIN = ("SHA256SUMS", "SHA256SUMS-W", "SHA256SUMS-D1")
TESTS = ("tests/kernel/challengers", "tests/kernel/proof", "tests/confirm")
INVOCATION = (
    'python -m pytest tests/kernel/challengers tests/kernel/proof tests/confirm -q -o addopts="'
    '--strict-markers" -p no:cacheprovider'
)
WORLDS = ("W", "W-d1")
CELLS = ("N", "L", "S1", "S2", "S3")


def canonical_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    )
    return done.stdout


def load(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def tracked(tree: str) -> list[str]:
    return sorted(name for name in git("ls-files", tree).split() if not name.endswith(".pyc"))


def refuse_unless_ready(power_commit: str) -> None:
    """The frozen files are committed unchanged, the closed trees hold nothing untracked, and the
    power run's commit holds this commit's challenger code and parameters."""
    paths = [*TREES, *SINGLE, *OWN[::2]]  # FREEZE-C.md and check_freeze_c.py
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", *paths).strip()
    if dirty:
        raise SystemExit(f"frozen paths are not committed as they stand:\n{dirty}")
    code = [
        "synapse_kernel",
        "scripts/challengers",
        "scripts/confirm/power.py",
        "scripts/confirm/outputs.py",
        "docs/truth/composition/params-W.json",
        "docs/truth/composition/params-W-d1.json",
        "docs/truth/world",
        "docs/truth/challengers",
    ]
    changed = git("diff", "--name-only", power_commit, "HEAD", "--", *code).strip()
    if changed:
        raise SystemExit(f"the power run's commit {power_commit[:7]} differs here:\n{changed}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    from scripts.challengers.measure import code_digest  # noqa: PLC0415 - after the path
    from synapse_kernel.proof.analysis import GOLDEN_DIGEST  # noqa: PLC0415

    power = load("docs/truth/composition/power.json")
    refuse_unless_ready(power["composition_commit"])
    base = git("rev-parse", "HEAD").strip()
    worlds: dict[str, Any] = {}
    for world in WORLDS:
        params = load(f"docs/truth/composition/params-{world}.json")
        trust = load(f"docs/truth/composition/trust-{world}.json")
        worlds[world] = {
            "trust": params["trust"],
            "named_components": [
                "lane rule (Freshness Guardian)",
                *sorted(set(params["trust"].values())),
            ],
            "surge_threshold": params["surge_threshold"],
            "n_c": {c: power["worlds"][world][c]["n_c"] for c in CELLS},
            "s_c": {c: power["worlds"][world][c]["s_c"] for c in CELLS},
            "trust_run_files": len(trust["run_files"]),
        }
    kappa = sorted(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "docs/truth/composition").glob("kappa-*.json")
    )
    freeze = {
        "freeze": "C",
        "prereg": "PREREG-1 section 5",
        "date": args.date,
        "base_commit": base,
        "hashing": "sha256 of each file's bytes as git stores them (CRLF read as LF)",
        "chain": {name: canonical_sha256(SEALED / name) for name in CHAIN},
        "closed_trees": CLOSED,
        "code_digest": code_digest()["all"],
        "power_composition_commit": power["composition_commit"],
        "files": {
            "composition": "synapse_kernel/challengers/composition.py",
            "threshold_record": "docs/truth/challengers/surge-threshold.json",
            "params": [f"docs/truth/composition/params-{w}.json" for w in WORLDS],
            "trust": [f"docs/truth/composition/trust-{w}.json" for w in WORLDS],
            "kappa": kappa,
            "power": "docs/truth/composition/power.json",
            "analysis": "synapse_kernel/proof/analysis.py",
            "runner": [
                "scripts/confirm/launch.py",
                "scripts/confirm/run.py",
                "scripts/confirm/attempt.py",
                "scripts/confirm/power.py",
                "scripts/confirm/outputs.py",
                "scripts/challengers/child.py",
                "scripts/challengers/isolate.py",
                "synapse_beacon/__init__.py",
                "synapse_beacon/requirements.txt",
            ],
            "dry_run": [f"docs/truth/composition/dry-run-{w}.json" for w in WORLDS],
            "measurements": [f"docs/truth/challengers/measure-d1-{w}.json" for w in WORLDS],
            "instruments": "docs/truth/challengers/instruments.json",
        },
        "defect_tests": sorted(name for tree in TESTS for name in tracked(tree)),
        "test_context": {
            "invocation": INVOCATION,
            "not frozen, recorded": {
                name: canonical_sha256(ROOT / name) for name in ("conftest.py", "pyproject.toml")
            },
        },
        "incumbent_reports": {
            "W": "docs/truth/world/incumbent-report.json",
            "W-d1": "docs/truth/world/incumbent-report-d1.json",
        },
        "worlds": worlds,
        "numpy": {"version": "2.4.4", "stream_digest": GOLDEN_DIGEST},
        "python": "3.11",
        "round": 34714612,
        "round_time": "2026-12-11T00:00:00Z",
        "seeds": {
            "tuning": [0, 31],
            "validation": [32, 63],
            "D1": [64, 191],
            "D2": [192, 319],
            "D3": [448, 647],
            "D4": [648, 775],
            "scoping": [1000, 1063],
            "smoke tests": "k 2000 and above, never a protected range",
        },
        "beacon": {
            "verifier": "synapse_beacon.verify (py_ecc, synapse_beacon/requirements.txt)",
            "second_implementation": "reported beside the run by session 7, not a trigger "
            "(PREREG-1 section 5)",
        },
        "run_time_check": (
            "Every part and merge of an attempt is started with exactly python -I -u "
            "scripts/confirm/launch.py and the runner's arguments, checked in the run's log "
            "before a number is published. The launcher keeps the repository's root off the "
            "import path and serves the run's three packages from files a freeze lists, each "
            "checked against its digest and compiled from those bytes, never from a bytecode "
            "cache; spawned processes re-run it. run.py refuses an attempt whose process does not "
            "import that way, which cannot tell which script started it; each part and merge "
            "records whether it does and the digest of the modules the sums allow. Before it "
            "asks for the round, the runner "
            "refuses unless check_freeze_c.py passes, run isolated (-I), which also re-hashes "
            "every file of the chained sums and runs the earlier seals' checkers; it refuses "
            "another numpy and records the interpreter without refusing another. Every "
            "challenger process imports synapse_kernel.release.integrity first and asserts "
            "freeze W (and deviation 1 on W-d1)"
        ),
        "rules": [
            "A later change to any frozen file or choice, or a file added to a closed tree, is a "
            "deviation: dated, with its reason and effect, in DEVIATIONS.md (PREREG-1 sections 5 "
            "and 11).",
            "No confirmatory seed was fetched, derived or used before this freeze was pushed.",
            "An attempt is any execution that reads R_C's signature; each is logged by a pushed "
            "attempt record before it runs (scripts/confirm/attempt.py).",
        ],
    }
    (SEALED / "freeze-c.json").write_text(
        json.dumps(freeze, sort_keys=True, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    names: list[str] = []
    for tree in TREES:
        names.extend(tracked(tree))
    names.extend(SINGLE)
    names.extend(OWN)
    if len(set(names)) != len(names):
        raise SystemExit("a file is listed twice")
    lines = [f"{canonical_sha256(ROOT / n)} *{n}" for n in names]
    (SEALED / "SHA256SUMS-C").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"freeze-c.json and SHA256SUMS-C written: {len(names)} files, base {base[:7]}")


if __name__ == "__main__":
    main()
