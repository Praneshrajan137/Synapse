"""``python -m scripts.proof_map [--check]``: the map, one command, byte for byte (A6).

Reads ``docs/truth/proof/map-inputs.json``, recomputes both worlds from the committed parts with the
frozen runner's code (:mod:`scripts.proof_map.recompute`), chooses the pre-written words by the
verdicts (:mod:`scripts.proof_map.words`) and renders every file of ``docs/truth/proof/map/``
(:mod:`scripts.proof_map.render`). ``--check`` writes nothing: it rebuilds every file in memory and
compares it, byte for byte, with the committed one, and exits 1 on any difference. After the round,
only ``map-inputs.json`` changes, to point at the attempt's parts and results.
"""

from __future__ import annotations

import argparse
import json
import sys

from scripts.proof_map import recompute, render
from scripts.proof_map import words as w

ROOT = recompute.ROOT
INPUTS = ROOT / "docs" / "truth" / "proof" / "map-inputs.json"
OUT = ROOT / "docs" / "truth" / "proof" / "map"
FROZEN = ROOT / "docs" / "truth" / "composition"
ROUND = 34714612


def build() -> dict[str, bytes]:
    """Every file of the map, by its path under ``docs/truth/proof/map/``."""
    inputs = recompute.load_inputs(INPUTS)
    results = recompute.recompute(inputs)
    frozen = {
        world: json.loads((FROZEN / f"dry-run-{world}.json").read_text(encoding="utf-8"))
        for world in recompute.WORLDS
    }
    words = w.load()
    template = (ROOT / "docs" / "truth" / "proof" / "PROOF.template.md").read_text(encoding="utf-8")
    deviations, checked = inputs.deviations, inputs.checked()
    files = {
        "MAP.md": render.map_markdown(
            results, frozen, inputs.kind, ROUND, words, deviations, checked
        ).encode("utf-8"),
        "PROOF.md": render.proof_markdown(
            results, inputs.kind, ROUND, words, template, deviations, checked
        ).encode("utf-8"),
        "map.json": render.map_json(
            results, inputs.kind, inputs.label, ROUND, words, deviations, checked
        ),
    }
    for world in recompute.WORLDS:
        files[f"figures/forest-{world}.svg"] = render.forest_svg(
            world, results[world]["analysis"], words
        ).encode("utf-8")
        files[f"per-item-{world}.csv"] = render.per_item_csv(results[world]).encode("utf-8")
    files["SHA256SUMS-MAP"] = render.sums(files)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args()
    files = build()
    if args.check:
        differing = []
        for name, data in sorted(files.items()):
            path = OUT / name
            # Raw bytes: .gitattributes keeps the map's files out of line-ending conversion.
            if not path.is_file() or path.read_bytes() != data:
                differing.append(name)
        extra = sorted(p.relative_to(OUT).as_posix() for p in OUT.rglob("*") if p.is_file())
        extra = [name for name in extra if name not in files]
        for name in differing:
            print(f"differs: {name}")
        for name in extra:
            print(f"not generated: {name}")
        if differing or extra:
            return 1
        print(f"the map reproduces byte for byte: {len(files)} files")
        return 0
    for name, data in files.items():
        path = OUT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(f"written {len(files)} files under {OUT.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
