"""Render the map from the recomputed results: Markdown, SVG, CSV and canonical JSON (A6).

Everything here is a deterministic function of its arguments: fixed order (worlds W then W-d1,
cells N, L, S1, S2, S3), fixed decimal formatting through Python's own correctly rounded repr, LF
line endings, and no date, path or machine in any output. So the same results give the same bytes
on any platform. The figures are hand-written SVG rather than a plotting library's, whose bytes
change between versions (truth session 7).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from scripts.proof_map import words as w

CELLS = w.CELLS
WORLDS = w.WORLDS
TOP_ITEMS = 10


def canonical(document: Any) -> bytes:
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def interval(
    numbers: dict[str, float], low: str = "low95", high: str = "high95", scale: float = 1.0
) -> str:
    mean = w.money(scale * numbers["mean"])
    return f"{mean} [{w.money(scale * numbers[low])}, {w.money(scale * numbers[high])}]"


def _yes(value: bool, yes: str, no: str) -> str:
    return yes if value else no


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _rule(columns: int) -> str:
    return "|" + "---|" * columns


# The forest plot ---------------------------------------------------------------------------------

WIDTH, LEFT, RIGHT, TOP, ROW = 760, 190, 610, 54, 46
#: A generous width of one character of 13px sans-serif, to lay out labels without measuring.
CHAR = 8.5
#: The least distance between two axis labels' centres, in pixels.
TICK_GAP = 48
DASHED = 'stroke="currentColor" stroke-dasharray="3 3"'


def _x(value: float, span: float) -> str:
    return f"{LEFT + (value + span) / (2 * span) * (RIGHT - LEFT):.2f}"


def _vertical(x: str, y1: float, y2: float, style: str) -> str:
    return f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" {style}/>'


def forest_svg(world: str, analysis: dict[str, Any], words: dict[str, Any]) -> str:
    """The cost difference of every cell with its 95% interval, against zero and each cell's
    margins either way. The axis spans every interval as well as the margins, so no outcome is
    drawn off the figure or over its labels, and the figure widens to fit the longest interval
    label."""
    cells = analysis["cells"]
    widest = max(cells[c]["margin"] for c in CELLS)
    reach = max(abs(cells[c]["delta"][k]) for c in CELLS for k in ("low95", "mean", "high95"))
    span = max(widest * 1.25, reach * 1.05)
    labels = {c: interval(cells[c]["delta"]) for c in CELLS}
    width = max(WIDTH, round(RIGHT + 14 + CHAR * max(len(t) for t in labels.values()) + 10))
    height = TOP + ROW * len(CELLS) + 40
    bottom = TOP + ROW * len(CELLS) - 12
    title = f"Cost difference, SYNAPSE minus the incumbent, by cell, on {world}"
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" font-family="sans-serif" font-size="13">',
        f"<title>{title}</title>",
        "<desc>Each row is a cell: the dot is the mean cost difference, SYNAPSE minus the "
        "incumbent, in money per store-day, and the line its two-sided 95% interval. The dashed "
        "marks are the cell's margin either way: an interval reaching the right mark fails C1; "
        "in the shock cells S1 to S3, C2 asks for a gain beyond the left mark.</desc>",
        f'<text x="{LEFT}" y="24" font-weight="bold">{title}</text>',
        _vertical(_x(0, span), TOP - 12, bottom, 'stroke="currentColor" stroke-width="1"'),
    ]
    for row, cell in enumerate(CELLS):
        data = cells[cell]
        delta, margin = data["delta"], data["margin"]
        y = TOP + ROW * row + 8
        low, high = _x(delta["low95"], span), _x(delta["high95"], span)
        lines += [
            f'<text x="10" y="{y + 4}">{words["cells"][cell]}</text>',
            _vertical(_x(-margin, span), y - 10, y + 10, DASHED),
            _vertical(_x(margin, span), y - 10, y + 10, DASHED),
            f'<line x1="{low}" y1="{y}" x2="{high}" y2="{y}" '
            'stroke="currentColor" stroke-width="3"/>',
            f'<circle cx="{_x(delta["mean"], span)}" cy="{y}" r="4" fill="currentColor"/>',
            f'<text x="{RIGHT + 14}" y="{y + 4}">{labels[cell]}</text>',
        ]
    axis_y = TOP + ROW * len(CELLS) + 6
    # Zero, the widest margin either way unless it would crowd zero's label, and the axis's
    # ends when it spans well beyond the margins.
    ticks = [0.0]
    if float(_x(widest, span)) - float(_x(0.0, span)) >= TICK_GAP:
        ticks += [-widest, widest]
    if span > widest * 1.6:
        ticks += [-span, span]
    for tick in sorted(ticks):
        x = _x(tick, span)
        lines.append(f'<text x="{x}" y="{axis_y}" text-anchor="middle">{w.money(tick)}</text>')
    lines.append(
        f'<text x="{_x(0, span)}" y="{axis_y + 18}" text-anchor="middle">'
        "money per store-day; left is cheaper for SYNAPSE</text>"
    )
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


# The tables --------------------------------------------------------------------------------------


def c1_table(analysis: dict[str, Any], words: dict[str, Any]) -> list[str]:
    header = [
        "Cell",
        "Cost, SYNAPSE minus incumbent, a store-day [95%]",
        "Margin",
        "Fill, points [95%]",
        "C1",
        "D-4(a) against the cell's incumbent",
        "D-4(a) against the lane incumbent",
        "Challenger decisions clipped",
    ]
    rows = [_row(header), _rule(len(header))]
    met, not_met = words["autonomy"]["met"], words["autonomy"]["not_met"]
    for cell in CELLS:
        data = analysis["cells"][cell]
        autonomy = data["autonomy"]
        decisions = data["decisions"]
        clipped = (
            f"{100 * data['clipped_share']:.1f}% of {decisions}" if decisions else "none acted"
        )
        rows.append(
            _row(
                [
                    words["cells"][cell],
                    interval(data["delta"]),
                    w.plain(data["margin"]),
                    interval(data["fill_difference"], scale=100),
                    _yes(data["c1"]["passes"], "passes", "fails"),
                    _yes(autonomy["against_cell_incumbent"], met, not_met),
                    _yes(autonomy["against_lane_incumbent"], met, not_met),
                    clipped,
                ]
            )
        )
    return rows


def holm_table(analysis: dict[str, Any]) -> list[str]:
    header = [
        "Step",
        "Hypotheses left",
        "One-sided level",
        "Gain bound S1",
        "Gain bound S2",
        "Gain bound S3",
        "C3 waste upper bound",
        "C3 fill lower bound (points)",
        "Rejected",
    ]
    rows = [_row(header), _rule(len(header))]
    for number, step in enumerate(analysis["holm"]["steps"], start=1):
        bounds = step["bounds"]
        rows.append(
            _row(
                [
                    str(number),
                    str(step["h"]),
                    f"{1 - step['gamma']:.5f}",
                    w.money(bounds["C2-S1"]),
                    w.money(bounds["C2-S2"]),
                    w.money(bounds["C2-S3"]),
                    w.money(bounds["C3-waste-upper"]),
                    w.points(bounds["C3-fill-lower"]),
                    ", ".join(step["rejected"]) or "none",
                ]
            )
        )
    hypotheses = analysis["holm"]["hypotheses"]
    margins = ", ".join(f"{name} {w.plain(h['margin'])}" for name, h in sorted(hypotheses.items()))
    rows += [
        "",
        f"Margins: {margins}. A gain bound must exceed its margin; "
        "C3's waste bound must fall below minus it.",
    ]
    return rows


def ablation_table(analysis: dict[str, Any], words: dict[str, Any]) -> list[str]:
    """Each component's 90% interval in every cell, and its class as its sentence states it: a
    measured effect only where an interval lies wholly outside the margin."""
    header = ["Component", *(words["cells"][c] for c in CELLS), "Verdict"]
    rows = [_row(header), _rule(len(header))]
    for component in sorted(analysis["ablations"]):
        cells = [
            interval(analysis["cells"][c]["ablations"][component], "low90", "high90") for c in CELLS
        ]
        verdict = words["short"]["ablation"][w.ablation(analysis, component)[0]]
        rows.append(_row([words["components"][component], *cells, verdict]))
    return rows


def band_lines(results: dict[str, dict[str, Any]], words: dict[str, Any]) -> list[str]:
    header = ["Cell"]
    for world in WORLDS:
        header += [f"{world}: means, lowest to highest", f"{world}: every 95% interval within"]
    rows = [_row(header), _rule(len(header))]
    for cell in CELLS:
        values = [words["cells"][cell]]
        for world in WORLDS:
            band = results[world]["analysis"]["cells"][cell]["band"]
            means = [b["mean"] for b in band]
            lowest = w.money(min(b["low95"] for b in band))
            highest = w.money(max(b["high95"] for b in band))
            values += [f"{w.money(min(means))} to {w.money(max(means))}", f"[{lowest}, {highest}]"]
        rows.append(_row(values))
    return rows


def did_lines(results: dict[str, dict[str, Any]], words: dict[str, Any]) -> list[str]:
    header = ["Cell", *(f"{world}: mean [95%]" for world in WORLDS)]
    rows = [_row(header), _rule(len(header))]
    for cell in w.SHOCKS:
        values = [words["cells"][cell]]
        for world in WORLDS:
            did = results[world]["shock_did"].get(cell)
            values.append(interval(did) if did else "not computed")
        rows.append(_row(values))
    return rows


def top_items(result: dict[str, Any], words: dict[str, Any]) -> list[str]:
    per_item = result["per_item"]
    items = per_item["items"]
    header = ["Cell", *(f"Item {k}" for k in range(1, TOP_ITEMS + 1))]
    rows = [_row(header), _rule(len(header))]
    for cell in CELLS:
        means = per_item["cells"][cell]
        pairs = zip(means["synapse"], means["incumbent"], items, strict=True)
        deltas = [(synapse - incumbent, name) for synapse, incumbent, name in pairs]
        ranked = sorted(deltas, key=lambda pair: (-abs(pair[0]), pair[1]))[:TOP_ITEMS]
        rows.append(_row([words["cells"][cell], *(f"{name}: {w.money(d)}" for d, name in ranked)]))
    return rows


def per_item_csv(result: dict[str, Any]) -> str:
    per_item = result["per_item"]
    lines = ["cell,item,incumbent,synapse,lane,synapse_minus_incumbent"]
    for cell in CELLS:
        means = per_item["cells"][cell]
        for k, item in enumerate(per_item["items"]):
            incumbent, synapse, lane = means["incumbent"][k], means["synapse"][k], means["lane"][k]
            lines.append(
                f"{cell},{item},{incumbent!r},{synapse!r},{lane!r},{synapse - incumbent!r}"
            )
    return "\n".join(lines) + "\n"


def dry_run_lines(
    results: dict[str, dict[str, Any]], frozen: dict[str, dict[str, Any]], words: dict[str, Any]
) -> list[str]:
    header = ["Cell"]
    for world in WORLDS:
        header += [f"{world}: frozen dry run (D3)", f"{world}: this map"]
    rows = [_row(header), _rule(len(header))]
    for cell in CELLS:
        values = [words["cells"][cell]]
        for world in WORLDS:
            values.append(interval(frozen[world]["analysis"]["cells"][cell]["delta"]))
            values.append(interval(results[world]["analysis"]["cells"][cell]["delta"]))
        rows.append(_row(values))
    return rows


def deviations_lines(
    kind: str,
    words: dict[str, Any],
    deviations: tuple[dict[str, str], ...] = (),
    checked: bool = True,
) -> list[str]:
    """PREREG-1's deviations, then the run's own, from the map's inputs; and the sentences that say
    which: none only for an attempt with no deviation listed that the run checker passed in full,
    and the checker's failure for any run it did not pass."""
    header = ["Deviation", "Dated", "What departs from PREREG-1", "Effect on this map"]
    said = words["deviations"]
    listed = [said["listed"]] if deviations else []
    sentences = [said["dry-run"]] if kind == "dry-run" else listed
    sentences += [said["unchecked"]] if not checked else []
    sentences = sentences or [said["none"]]
    own = [_row([d["number"], d["dated"], d["what"], d["effect"]]) for d in deviations]
    paragraphs = [line for sentence in sentences for line in ("", str(sentence))]
    return [
        _row(header),
        _rule(len(header)),
        _row(
            [
                "1, the calibration's other reading",
                "2026-11-24",
                "Section 2: the world recalibrated after freeze W, as a second world W-d1 "
                "beside the frozen one",
                "Every claim is judged on W, as sealed, and reported on W-d1 beside it",
            ]
        ),
        *own,
        *paragraphs,
    ]


# The documents ---------------------------------------------------------------------------------

HOW_TO_CHECK = [
    "## How to check this map",
    "",
    "1. `python -m scripts.proof_map --check` recomputes both worlds from the committed parts "
    "with the frozen runner's own code (numpy 2.4.4), refuses unless they equal the committed "
    "results, and compares every file here byte for byte.",
    "2. `scripts/beacon/` verifies the round's signature and re-derives every replicate's seed, "
    "in JavaScript and in Go, independently of the runner.",
    "3. `SHA256SUMS-MAP` lists every file of this map with its sha256.",
    "",
]


def world_section(
    world: str, analysis: dict[str, Any], primary: dict[str, Any], words: dict[str, Any]
) -> list[str]:
    said = w.claim_sentences(analysis, world, words)
    if world == "W":
        title = "W, the sealed world (primary)"
    else:
        title = "W-d1, the calibration's other reading (beside W)"
    out = [f"## On {title}", "", f"![{world}](figures/forest-{world}.svg)", ""]
    if world == "W-d1":
        out += [w.world_compare(primary, analysis, words), ""]
    out += ["### C1: never materially worse", "", said["C1"], "", *c1_table(analysis, words), ""]
    out += [f"- {said['C1 cells'][c]}" for c in CELLS]
    out += ["", "### C2: materially better where shocks arrive unannounced", "", said["C2"], ""]
    out += [f"- {said['C2 cells'][c]}" for c in w.SHOCKS]
    out += ["", "### C3: less waste at equal fill where shelf lives are short", "", said["C3"], ""]
    out += ["### Holm's procedure over C2's three cells and C3", "", *holm_table(analysis), ""]
    out += ["### What each named component did (ablations, 90% intervals)", ""]
    out += [f"- {said['components'][c]}" for c in sorted(said["components"])]
    out += ["", *ablation_table(analysis, words), "", words["autonomy"]["about"], ""]
    return out


def map_markdown(
    results: dict[str, dict[str, Any]],
    frozen: dict[str, dict[str, Any]],
    kind: str,
    round_number: int,
    words: dict[str, Any],
    deviations: tuple[dict[str, str], ...] = (),
    checked: bool = True,
) -> str:
    primary = results["W"]["analysis"]
    head = w.headline(primary, kind, words, round_number, bool(deviations), checked)
    out = [
        "# The map: PREREG-1's claims, cell by cell",
        "",
        "<!-- Generated by `python -m scripts.proof_map` from docs/truth/proof/map-inputs.json. "
        "Do not edit. -->",
        "",
        head["run_kind"],
        "",
        "## In four sentences",
        "",
        head["claimed"],
        "",
        head["found"],
        "",
        head["expected"],
        "",
        head["check"],
        "",
    ]
    for world in WORLDS:
        out += world_section(world, results[world]["analysis"], primary, words)
    out += [
        "## Description, not claims",
        "",
        "### The band: the cost difference re-priced 27 ways",
        "",
        *band_lines(results, words),
        "",
        "### Each shock cell's difference in differences against N",
        "",
        *did_lines(results, words),
        "",
        "### The items with the largest differences on W (every item in per-item-W.csv)",
        "",
        *top_items(results["W"], words),
        "",
        "### The frozen dry run beside this map",
        "",
        *dry_run_lines(results, frozen, words),
        "",
        "## Deviations",
        "",
        *deviations_lines(kind, words, deviations, checked),
        "",
        *HOW_TO_CHECK,
    ]
    return "\n".join(out)


def map_json(
    results: dict[str, dict[str, Any]],
    kind: str,
    label: str,
    round_number: int,
    words: dict[str, Any],
    deviations: tuple[dict[str, str], ...] = (),
    checked: bool = True,
) -> bytes:
    """The map as data: the run, whether the run checker passed it, its own deviations, and every
    world's verdicts, words and analysis."""
    primary = results["W"]["analysis"]
    document: dict[str, Any] = {
        "kind": kind,
        "label": label,
        "round": round_number if kind == "attempt" else None,
        "checked": checked,
        "deviations": [dict(d) for d in deviations],
        "headline": w.headline(primary, kind, words, round_number, bool(deviations), checked),
        "headline_key": w.headline_key(primary),
        "world_compare": w.world_compare(primary, results["W-d1"]["analysis"], words),
        "worlds": {},
    }
    for world in WORLDS:
        analysis = results[world]["analysis"]
        document["worlds"][world] = {
            "verdicts": w.verdicts(analysis),
            "sentences": w.claim_sentences(analysis, world, words),
            "analysis": analysis,
            "shock_did": results[world]["shock_did"],
            "orders_digest_by_cell": results[world]["orders_digest_by_cell"],
        }
    return canonical(document)


CLAIM_ROWS = (
    ("C1", "C1, never materially worse"),
    ("C2 S1", "C2 in S1, a demand surge"),
    ("C2 S2", "C2 in S2, a supplier's delay"),
    ("C2 S3", "C2 in S3, a supplier's outage"),
    ("C3", "C3, less waste at equal fill (L)"),
)


def proof_markdown(
    results: dict[str, dict[str, Any]],
    kind: str,
    round_number: int,
    words: dict[str, Any],
    template: str,
    deviations: tuple[dict[str, str], ...] = (),
    checked: bool = True,
) -> str:
    """The proof page's content: the template, written before the round, filled with the chosen
    words and the numbers. Whether the run checker passed the run, and the run's own deviations,
    choose words as the verdicts do, so the page says what MAP.md says."""
    primary = results["W"]["analysis"]
    head = w.headline(primary, kind, words, round_number, bool(deviations), checked)
    short = {world: w.short_claims(results[world]["analysis"], words) for world in WORLDS}
    table = "\n".join(
        _row([label, short["W"][key], short["W-d1"][key]]) for key, label in CLAIM_ROWS
    )
    said = w.claim_sentences(primary, "W", words)
    components = [f"- {said['components'][c]}" for c in sorted(said["components"])]
    components.append("- " + w.world_compare(primary, results["W-d1"]["analysis"], words))
    signature = results["W"].get("signature")
    fills = {
        "run_kind": head["run_kind"],
        "claimed": head["claimed"],
        "found": head["found"],
        "expected": head["expected"],
        "check": head["check"],
        "claims_table": table,
        "components": "\n".join(components),
        "seed_source_sentence": w.seed_check(kind, signature, words, round_number),
        "c2_margin": w.plain(primary["cells"]["S1"]["margin"]),
        "run_itself": words["run_itself"][
            "dry-run" if kind == "dry-run" else ("listed" if deviations else "none")
        ],
        "attested": words["attested"][
            "unchecked" if not checked else ("dry-run" if kind == "dry-run" else "checked")
        ],
        "deviations": "\n".join(deviations_lines(kind, words, deviations, checked)),
    }
    text = template
    for key, value in fills.items():
        text = text.replace("{{" + key + "}}", value)
    if "{{" in text:
        raise SystemExit("the proof page's template has a placeholder nothing fills")
    return text


def sums(files: dict[str, bytes]) -> bytes:
    lines = (
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    )
    return "".join(lines).encode("utf-8")
