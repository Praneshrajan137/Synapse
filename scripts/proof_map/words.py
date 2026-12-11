"""The words for each outcome, chosen by the computed verdicts alone (truth session 7, A6).

``docs/truth/proof/sentences.json`` holds a sentence for every outcome each claim can have, written
before the round. This module only decides which outcome the analysis shows and fills in its
numbers.
Each decision is a pure function of the analysis, so the same results always give the same words,
and the tests show that every outcome has words and that every placeholder is filled.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SENTENCES = ROOT / "docs" / "truth" / "proof" / "sentences.json"
CELLS = ("N", "L", "S1", "S2", "S3")
SHOCKS = ("S1", "S2", "S3")
WORLDS = ("W", "W-d1")
#: PREREG-1 section 7: fill may not fall by more than one point (a fraction of units demanded).
FILL_FLOOR = -0.01


def load() -> dict[str, Any]:
    words: dict[str, Any] = json.loads(SENTENCES.read_text(encoding="utf-8"))
    return words


def money(x: float) -> str:
    """Money per store-day: two decimals, three below a cent, a sign unless exactly zero."""
    if x == 0:
        return "0.00"
    return f"{x:+.3f}" if abs(x) < 0.01 else f"{x:+.2f}"


def points(x: float) -> str:
    """A fill-rate difference (a fraction) in percentage points, as :func:`money` rounds."""
    return money(100 * x)


def plain(x: float) -> str:
    return f"{x:.2f}"


def amount(x: float) -> str:
    """A gain the verb already signs ("lowered cost by"): no sign when positive, as
    :func:`money` otherwise."""
    return money(x).lstrip("+")


def listed(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def c1_cell(cell: dict[str, Any]) -> str:
    """C1 in one cell. C1 is a non-inferiority test, so failing it means SYNAPSE was not shown to
    stay within the margin; only an interval lying wholly beyond the margin shows it materially
    worse (``worse_*``)."""
    cost_worse = cell["delta"]["low95"] >= cell["margin"]
    fill_worse = cell["fill_difference"]["high95"] <= FILL_FLOOR
    if cost_worse and fill_worse:
        return "worse_both"
    if cost_worse or fill_worse:
        return "worse_cost" if cost_worse else "worse_fill"
    cost_ok = bool(cell["c1"]["cost_upper_below_margin"])
    fill_ok = bool(cell["c1"]["fill_lower_above_floor"])
    if cost_ok and fill_ok:
        return "passes"
    if fill_ok:
        return "fails_cost"
    return "fails_fill" if cost_ok else "fails_both"


def c2_cell(analysis: dict[str, Any], name: str) -> str:
    cell = analysis["cells"][name]
    delta = cell["delta"]
    if analysis["holm"]["C2_cells"][name]:
        return "passed"
    if (
        delta["mean"] == 0
        and delta["low95"] == 0
        and delta["high95"] == 0
        and cell["decisions"] == 0
    ):
        return "identical"
    if delta["high95"] < 0:
        # A gain shown above zero: below the margin when its whole interval is, else it
        # reaches the margin without its one-sided bound clearing it.
        return "below_margin" if -delta["low95"] < cell["margin"] else "better_not_by_margin"
    if delta["low95"] > 0:
        return "worse"
    return "no_difference_shown"


def last_bounds(analysis: dict[str, Any]) -> dict[str, float]:
    steps = analysis["holm"]["steps"]
    return dict(steps[-1]["bounds"]) if steps else {}


def deciding_bounds(analysis: dict[str, Any], hypothesis: str) -> dict[str, float]:
    """The bounds of the Holm step that rejected ``hypothesis``, which decided it; for one never
    rejected, the last step's, where it was last tested."""
    for step in analysis["holm"]["steps"]:
        if hypothesis in step.get("rejected", []):
            return dict(step["bounds"])
    return last_bounds(analysis)


def c3(analysis: dict[str, Any]) -> str:
    if analysis["holm"]["C3"]:
        return "holds"
    bounds = last_bounds(analysis)
    waste_ok = bounds["C3-waste-upper"] < -analysis["cells"]["L"]["margin"]
    fill_ok = bounds["C3-fill-lower"] > FILL_FLOOR
    if fill_ok and not waste_ok:
        return "fails_waste"
    return "fails_fill" if waste_ok else "fails_both"


def ablation(analysis: dict[str, Any], component: str) -> tuple[str, str]:
    """The outcome for a component, and the cell whose numbers the sentence shows (the largest
    change among the cells that decide it). PREREG-1 defines one verdict, no measured effect
    (every cell's 90% interval inside the margin), and not its opposite: a measured effect is
    said only where an interval lies wholly outside the margin; otherwise an interval crosses
    the margin, and the words say so."""
    cells = analysis["cells"]

    def outside(c: str) -> bool:
        numbers, margin = cells[c]["ablations"][component], cells[c]["margin"]
        return bool(numbers["low90"] >= margin or numbers["high90"] <= -margin)

    if analysis["ablations"][component]["no_measured_effect"]:
        key, candidates = "no_measured_effect", list(CELLS)
    elif any(outside(c) for c in CELLS):
        key, candidates = "effect", [c for c in CELLS if outside(c)]
    else:
        key = "crosses_margin"
        candidates = [c for c in CELLS if not cells[c]["ablations"][component]["inside"]]
        candidates = candidates or list(CELLS)
    cell = max(
        candidates,
        key=lambda c: (abs(analysis["cells"][c]["ablations"][component]["mean"]), -CELLS.index(c)),
    )
    return key, cell


def headline_key(analysis: dict[str, Any]) -> str:
    c1 = "holds" if analysis["C1"] else "fails"
    c2 = "some" if analysis["holm"]["C2"] else "none"
    c3_key = "holds" if analysis["holm"]["C3"] else "fails"
    return f"C1-{c1}_C2-{c2}_C3-{c3_key}"


def cell_numbers(analysis: dict[str, Any], name: str, words: dict[str, Any]) -> dict[str, str]:
    cell = analysis["cells"][name]
    delta, fill = cell["delta"], cell["fill_difference"]
    bound = deciding_bounds(analysis, f"C2-{name}").get(f"C2-{name}")
    return {
        "cell_name": words["cells"][name],
        "mean": money(delta["mean"]),
        "lo": money(delta["low95"]),
        "hi": money(delta["high95"]),
        "gain": amount(-delta["mean"]),
        "gain_lo": amount(-delta["high95"]),
        "gain_hi": amount(-delta["low95"]),
        "margin": plain(cell["margin"]),
        "fill": points(fill["mean"]),
        "fill_lo": points(fill["low95"]),
        "fill_hi": points(fill["high95"]),
        "bound": money(bound) if bound is not None else "",
    }


def verdicts(analysis: dict[str, Any]) -> dict[str, str]:
    """Every outcome the map reports, as outcome keys, cell by cell (map.json)."""
    out = {"C1": "holds" if analysis["C1"] else "fails"}
    for name in SHOCKS:
        out[f"C2 {name}"] = c2_cell(analysis, name)
    out["C3"] = c3(analysis)
    for component in sorted(analysis["ablations"]):
        out[f"ablation {component}"] = ablation(analysis, component)[0]
    return out


def claim_verdicts(analysis: dict[str, Any]) -> dict[str, tuple[str, str, str]]:
    """The verdicts the two worlds are compared on: C1, C2 in each shock cell, C3 and each named
    component's class. Not the outcomes beneath them: a cell where no challenger acted and one where
    a challenger acted without a gain both leave C2 not shown there. Each is its words' section, the
    verdict and the cell or component it names."""
    out = {"C1": ("C1", "holds" if analysis["C1"] else "fails", "")}
    for name in SHOCKS:
        shown = analysis["holm"]["C2_cells"][name]
        out[f"C2 {name}"] = ("C2", "passed" if shown else "not_passed", name)
    out["C3"] = ("C3", "holds" if analysis["holm"]["C3"] else "fails", "")
    for component in sorted(analysis["ablations"]):
        out[f"ablation {component}"] = ("ablation", ablation(analysis, component)[0], component)
    return out


def claim_sentences(analysis: dict[str, Any], world: str, words: dict[str, Any]) -> dict[str, Any]:
    """The words for one world: C1 and each cell, C2 and each shock cell, C3, each component."""
    failing = [words["cells"][c] for c in CELLS if c1_cell(analysis["cells"][c]) != "passes"]
    c1 = words["c1"]["holds" if analysis["C1"] else "fails"].format(
        world=world, cells=listed(failing)
    )
    cells = {
        c: words["c1_cell"][c1_cell(analysis["cells"][c])].format_map(
            cell_numbers(analysis, c, words)
        )
        for c in CELLS
    }
    shocks = {
        c: words["c2_cell"][c2_cell(analysis, c)].format_map(cell_numbers(analysis, c, words))
        for c in SHOCKS
    }
    passed = [words["cells"][c] for c in SHOCKS if analysis["holm"]["C2_cells"][c]]
    c2 = words["c2"]["supported" if passed else "not_supported"].format(
        world=world, cells=listed(passed)
    )
    bounds = deciding_bounds(analysis, "C3")
    fill_l = analysis["cells"]["L"]["fill_difference"]["mean"]
    c3_text = words["c3"][c3(analysis)].format(
        world=world,
        waste=money(analysis["holm"]["hypotheses"]["C3"]["waste_difference_mean"]),
        waste_bound=money(bounds.get("C3-waste-upper", 0.0)),
        margin=plain(analysis["cells"]["L"]["margin"]),
        fill=points(fill_l),
        fill_bound=points(bounds.get("C3-fill-lower", 0.0)),
    )
    components = {}
    for component in sorted(analysis["ablations"]):
        key, cell = ablation(analysis, component)
        numbers = analysis["cells"][cell]["ablations"][component]
        components[component] = words["ablation"][key].format(
            component=words["components"][component],
            cell_name=words["cells"][cell],
            direction=words["direction"]["raises" if numbers["mean"] > 0 else "lowers"],
            ab_size=amount(abs(numbers["mean"])),
            ab_mean=money(numbers["mean"]),
            ab_lo=money(numbers["low90"]),
            ab_hi=money(numbers["high90"]),
            margin=plain(analysis["cells"][cell]["margin"]),
        )
    return {
        "C1": c1,
        "C1 cells": cells,
        "C2": c2,
        "C2 cells": shocks,
        "C3": c3_text,
        "components": components,
    }


def headline(
    primary: dict[str, Any],
    kind: str,
    words: dict[str, Any],
    round_number: int,
    deviations: bool = False,
    checked: bool = True,
) -> dict[str, str]:
    """The sentences a stranger reads first: what the run is, what was claimed, found and expected,
    and how to check it. What was found is qualified when the run's own deviations are listed (by
    PREREG-1 section 5, a claim is supported only if it passes in a corrected run too) and when the
    run checker did not pass the run in full."""
    failing = [words["cells"][c] for c in CELLS if c1_cell(primary["cells"][c]) != "passes"]
    worse = [words["cells"][c] for c in CELLS if c1_cell(primary["cells"][c]).startswith("worse")]
    passed = [words["cells"][c] for c in SHOCKS if primary["holm"]["C2_cells"][c]]
    found = words["headline"]["found"][headline_key(primary)].format(
        c1_cells=listed(failing), c2_cells=listed(passed)
    )
    if worse:
        found += " " + words["headline"]["c1_worse"].format(cells=listed(worse))
    qualified = words["headline"]["qualified"]
    if kind == "attempt" and deviations:
        found += " " + qualified["deviations"]
    if not checked:
        found += " " + qualified["unchecked"]
    said = words["expected"]
    expected = " ".join(
        [
            said["C2"]["some" if passed else "none"].format(c2_cells=listed(passed)),
            said["C3"]["holds" if primary["holm"]["C3"] else "fails"],
            said["source"],
        ]
    )
    return {
        "run_kind": words["run_kind"][kind].format(round=round_number),
        "claimed": words["headline"]["claimed"],
        "found": found,
        "expected": expected,
        "check": words["headline"]["check"][kind].format(round=round_number),
    }


def c1_farthest(analysis: dict[str, Any]) -> tuple[str, str]:
    """For a failed C1, the failing cell whose bound lies farthest past C1's limit, and which limit
    that is: cost, when any cell's upper cost bound reaches its margin, else fill."""
    cells = analysis["cells"]
    cost = [c for c in CELLS if not cells[c]["c1"]["cost_upper_below_margin"]]
    if cost:
        excess = {c: cells[c]["delta"]["high95"] - cells[c]["margin"] for c in cost}
        return max(cost, key=lambda c: (excess[c], -CELLS.index(c))), "cost"
    fill = [c for c in CELLS if not cells[c]["c1"]["fill_lower_above_floor"]] or list(CELLS)
    low = {c: cells[c]["fill_difference"]["low95"] for c in fill}
    return min(fill, key=lambda c: (low[c], CELLS.index(c))), "fill"


def short_claims(analysis: dict[str, Any], words: dict[str, Any]) -> dict[str, str]:
    """The proof page's table: one short verdict per claim and shock cell, with its numbers. A
    failed C1 shows the bound that lies farthest past its limit."""
    short = words["short"]
    failing = [words["cells"][c] for c in CELLS if c1_cell(analysis["cells"][c]) != "passes"]
    cells = analysis["cells"]
    closest = min(CELLS, key=lambda c: (cells[c]["margin"] - cells[c]["delta"]["high95"], c))
    key, farthest = "holds", closest
    if not analysis["C1"]:
        farthest, limit = c1_farthest(analysis)
        key = f"fails_{limit}"
    out = {
        "C1": short["c1"][key].format(
            cells=listed(failing),
            closest=words["cells"][closest],
            closest_hi=money(cells[closest]["delta"]["high95"]),
            closest_margin=plain(cells[closest]["margin"]),
            farthest=words["cells"][farthest],
            farthest_hi=money(cells[farthest]["delta"]["high95"]),
            farthest_margin=plain(cells[farthest]["margin"]),
            farthest_fill_lo=points(cells[farthest]["fill_difference"]["low95"]),
        )
    }
    for name in SHOCKS:
        out[f"C2 {name}"] = short["c2_cell"][c2_cell(analysis, name)].format_map(
            cell_numbers(analysis, name, words)
        )
    bounds = deciding_bounds(analysis, "C3")
    out["C3"] = short["c3"][c3(analysis)].format(
        waste=money(analysis["holm"]["hypotheses"]["C3"]["waste_difference_mean"]),
        waste_bound=money(bounds.get("C3-waste-upper", 0.0)),
        margin=plain(analysis["cells"]["L"]["margin"]),
        fill_bound=points(bounds.get("C3-fill-lower", 0.0)),
    )
    return out


def seed_check(kind: str, signature: str | None, words: dict[str, Any], round_number: int) -> str:
    head = (signature or "")[:16]
    return str(words["seed_check"][kind].format(round=round_number, signature_head=head))


def world_compare(primary: dict[str, Any], secondary: dict[str, Any], words: dict[str, Any]) -> str:
    """W-d1's verdicts against W's, claim by claim (:func:`claim_verdicts`), each difference in
    words, cells and components named as the rest of the page names them."""
    said = words["world_compare"]
    on_w, on_d1 = claim_verdicts(primary), claim_verdicts(secondary)
    if set(on_w) != set(on_d1):
        raise SystemExit("the two worlds do not report the same claims and components")
    differences = []
    for key, (section, verdict, name) in on_w.items():
        other = on_d1[key][1]
        if other == verdict:
            continue
        subject = said["subject"][section].format(
            cell_name=words["cells"][name] if section == "C2" else "",
            component=words["components"][name] if section == "ablation" else "",
        )
        differences.append(
            said["difference"].format(
                subject=subject,
                on_d1=said["verdict"][section][other],
                on_w=said["verdict"][section][verdict],
            )
        )
    if not differences:
        return str(said["same"])
    return str(said["differs"].format(differences=" ".join(differences)))
