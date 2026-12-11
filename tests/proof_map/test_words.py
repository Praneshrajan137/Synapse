"""The blind words (truth session 7, A6): every outcome has words, every number is filled, no phrase
overclaims, and the same results always render the same bytes.

The words were committed before the confirmatory round. These tests are why they can be trusted to
report any result: each claim's every possible outcome is constructed, and each must find its words
with every placeholder filled.
"""

from __future__ import annotations

import copy
import itertools
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.proof_map import render
from scripts.proof_map import words as w

ROOT = Path(__file__).resolve().parents[2]
WORDS = w.load()
TEMPLATE = (ROOT / "docs" / "truth" / "proof" / "PROOF.template.md").read_text(encoding="utf-8")
FROZEN = {
    world: json.loads(
        (ROOT / "docs" / "truth" / "composition" / f"dry-run-{world}.json").read_text(
            encoding="utf-8"
        )
    )
    for world in w.WORLDS
}
COMPONENTS = ("freshness_guardian", "surge_today@P/surge")


def _numbers(mean: float, low: float, high: float) -> dict[str, float]:
    return {"mean": mean, "low95": low, "high95": high, "low90": low, "high90": high}


def analysis(
    c1_cells: dict[str, str] | None = None,
    c2: dict[str, str] | None = None,
    c3: str = "fails_waste",
    ablations: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """A synthetic analysis with the given outcome in every claim."""
    c1_cells = c1_cells or {}
    c2 = c2 or {}
    ablations = ablations or {component: True for component in COMPONENTS}
    deltas = {
        "passed": (-20.0, -22.0, -18.0),
        "identical": (0.0, 0.0, 0.0),
        "below_margin": (-2.0, -2.5, -1.5),
        "better_not_by_margin": (-15.0, -18.0, -12.0),
        "no_difference_shown": (0.5, -0.5, 1.5),
        "worse": (3.0, 2.0, 4.0),
    }
    cells: dict[str, dict[str, Any]] = {}
    for cell in w.CELLS:
        outcome = c2.get(cell, "no_difference_shown") if cell in w.SHOCKS else "no_difference_shown"
        mean, low, high = deltas[outcome]
        c1 = c1_cells.get(cell, "passes")
        cells[cell] = {
            "margin": 16.0 if cell == "S1" else 14.5,
            "delta": _numbers(mean, low, high),
            "fill_difference": _numbers(0.001, -0.002, 0.004),
            "c1": {
                "cost_upper_below_margin": c1 in ("passes", "fails_fill"),
                "fill_lower_above_floor": c1 in ("passes", "fails_cost"),
                "passes": c1 == "passes",
            },
            "decisions": 0 if outcome == "identical" else 10,
            "clipped_share": 0.1,
            "autonomy": {"against_cell_incumbent": True, "against_lane_incumbent": False},
            "ablations": {
                component: {**_numbers(1.0, 0.5, 1.5), "inside": ablations[component]}
                for component in COMPONENTS
            },
            "band": [{"mean": 1.0, "low95": 0.0, "high95": 2.0}],
        }
    c3_bounds = {
        "holds": (-20.0, 0.0),
        "fails_waste": (0.5, 0.0),
        "fails_fill": (-20.0, -0.05),
        "fails_both": (0.5, -0.05),
    }[c3]
    bounds = {
        "C2-S1": 1.0,
        "C2-S2": 0.0,
        "C2-S3": -1.0,
        "C3-waste-upper": c3_bounds[0],
        "C3-fill-lower": c3_bounds[1],
    }
    passed = {cell: c2.get(cell) == "passed" for cell in w.SHOCKS}
    return {
        "C1": all(cells[c]["c1"]["passes"] for c in w.CELLS),
        "cells": cells,
        "holm": {
            "C2": any(passed.values()),
            "C2_cells": passed,
            "C3": c3 == "holds",
            "steps": [{"bounds": bounds, "gamma": 0.00625, "h": 4, "rejected": []}],
            "hypotheses": {
                "C3": {"waste_difference_mean": -0.5, "fill_difference_mean": 0.0, "margin": 14.5}
            },
        },
        "ablations": {
            component: {"no_measured_effect": ablations[component]} for component in COMPONENTS
        },
    }


BRACES = re.compile(r"\{[a-z_0-9]+\}|\{\{")


def _texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _texts(v)]
    return []


#: Every state a run can be reported in: its kind, whether it lists deviations of its own, and
#: whether the run checker passed it.
RUN_STATES = list(itertools.product(("dry-run", "attempt"), (False, True), (True, False)))
ONE = ({"number": "2", "dated": "2026-12-11", "what": "a corrected run", "effect": "beside"},)


def _render_everything(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    out = []
    for world, analysis_ in (("W", a), ("W-d1", b)):
        out += _texts(w.claim_sentences(analysis_, world, WORDS))
        out += _texts(w.short_claims(analysis_, WORDS))
    for kind, listed, checked in RUN_STATES:
        out += _texts(w.headline(a, kind, WORDS, 34714612, listed, checked))
    for kind in ("dry-run", "attempt"):
        out.append(w.seed_check(kind, "ab" * 48, WORDS, 34714612))
    out += [w.world_compare(a, b, WORDS), w.world_compare(b, a, WORDS)]
    return out


C1_OUTCOMES = ("passes", "fails_cost", "fails_fill", "fails_both")
C2_OUTCOMES = (
    "passed",
    "identical",
    "below_margin",
    "better_not_by_margin",
    "no_difference_shown",
    "worse",
)
C3_OUTCOMES = ("holds", "fails_waste", "fails_fill", "fails_both")


@pytest.mark.parametrize("c2_s1", C2_OUTCOMES)
@pytest.mark.parametrize("c3", C3_OUTCOMES)
def test_every_outcome_has_words_and_every_number_is_filled(c2_s1: str, c3: str) -> None:
    for c1, s2, ablation in itertools.product(C1_OUTCOMES, C2_OUTCOMES, (True, False)):
        a = analysis(
            {"N": c1},
            {"S1": c2_s1, "S2": s2, "S3": "identical"},
            c3,
            {c: ablation for c in COMPONENTS},
        )
        b = analysis(c2={"S1": "worse", "S2": "passed", "S3": "passed"}, c3="holds")
        for text in _render_everything(a, b):
            assert BRACES.search(text) is None, text
        assert w.c1_cell(a["cells"]["N"]) == c1
        assert w.c2_cell(a, "S1") == c2_s1
        assert w.c3(a) == c3


def test_every_headline_has_its_own_words() -> None:
    keys = {
        f"C1-{c1}_C2-{c2}_C3-{c3}"
        for c1 in ("holds", "fails")
        for c2 in ("some", "none")
        for c3 in ("holds", "fails")
    }
    assert set(WORDS["headline"]["found"]) == keys


def test_every_cell_sentence_shows_its_interval() -> None:
    intervals = (
        ("{lo}", "{hi}"),
        ("{gain_lo}", "{gain_hi}"),
        ("{fill_lo}", "{fill_hi}"),
        ("{ab_lo}", "{ab_hi}"),
    )
    for section in ("c1_cell", "c2_cell", "ablation"):
        for key, text in WORDS[section].items():
            assert any(low in text and high in text for low, high in intervals), (section, key)
    for key, text in WORDS["short"]["c2_cell"].items():
        assert any(low in text and high in text for low, high in intervals), ("short", key)


FORBIDDEN = (
    re.compile(r"(?<!measured )\bno effect\b", re.I),
    re.compile(r"\bdoes nothing\b|\bdid nothing\b(?! :)", re.I),
    re.compile(r"\bprove[sd]?\b|\bproof that\b", re.I),
    re.compile(r"\bsignifican", re.I),
    re.compile(r"\bfail(ed|s)? to work\b|\buseless\b", re.I),
)


def test_no_phrase_overclaims_a_null_or_a_success() -> None:
    texts = _texts(WORDS) + [TEMPLATE]
    allowed = "It does not mean SYNAPSE did nothing"
    for text in texts:
        cleaned = text.replace(allowed, "")
        for pattern in FORBIDDEN:
            assert pattern.search(cleaned) is None, (pattern.pattern, text[:120])
    assert "not shown better by the margin" in json.dumps(WORDS)


@pytest.mark.parametrize(("mean", "verb"), [(552.0, "raises"), (-552.0, "lowers")])
def test_a_measured_effect_says_which_way_removing_it_moves_cost(mean: float, verb: str) -> None:
    a = analysis(ablations={c: False for c in COMPONENTS})
    for cell in w.CELLS:
        for component in COMPONENTS:
            numbers = a["cells"][cell]["ablations"][component]
            numbers.update(mean=mean, low90=mean - 5.0, high90=mean + 5.0)
    text = w.claim_sentences(a, "W", WORDS)["components"]["freshness_guardian"]
    assert f"removing it {verb} SYNAPSE's own cost by 552.00 a store-day" in text
    assert ("[90%: +547.00, +557.00]" if mean > 0 else "[90%: -557.00, -547.00]") in text


def test_every_component_the_runs_name_has_a_name() -> None:
    for world in w.WORLDS:
        assert set(FROZEN[world]["analysis"]["ablations"]) <= set(WORDS["components"])


def test_numbers_are_formatted_one_way() -> None:
    assert w.money(0.0) == "0.00"
    assert w.money(-0.0) == "0.00"
    assert w.money(2.271) == "+2.27"
    assert w.money(-0.0041) == "-0.004"
    assert w.money(-552.125) == "-552.12" or w.money(-552.125) == "-552.13"
    assert w.amount(2.09) == "2.09"
    assert w.amount(-0.5) == "-0.50"
    assert w.points(0.0018) == "+0.18"


def _shuffled(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _shuffled(value[k]) for k in reversed(list(value))}
    if isinstance(value, list):
        return [_shuffled(v) for v in value]
    return value


def test_the_same_results_render_the_same_bytes_whatever_their_key_order() -> None:
    first = render.map_markdown(FROZEN, FROZEN, "dry-run", 34714612, WORDS)
    again = render.map_markdown(copy.deepcopy(FROZEN), FROZEN, "dry-run", 34714612, WORDS)
    shuffled = render.map_markdown(_shuffled(FROZEN), _shuffled(FROZEN), "dry-run", 34714612, WORDS)
    assert first == again == shuffled
    page = render.proof_markdown(FROZEN, "dry-run", 34714612, WORDS, TEMPLATE)
    assert page == render.proof_markdown(_shuffled(FROZEN), "dry-run", 34714612, WORDS, TEMPLATE)
    assert "{{" not in page
    for world in w.WORLDS:
        svg = render.forest_svg(world, FROZEN[world]["analysis"], WORDS)
        assert svg == render.forest_svg(world, _shuffled(FROZEN)[world]["analysis"], WORDS)
        assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")


# The A7 review's repairs (truth session 7).

NOT_WORSE = ("fails_cost", "fails_fill", "fails_both")


def test_a_failed_c1_is_not_called_worse_unless_the_whole_interval_is_beyond() -> None:
    for key in NOT_WORSE:
        assert "materially worse" not in WORDS["c1_cell"][key], key
    for key in ("worse_cost", "worse_fill", "worse_both"):
        assert "materially worse" in WORDS["c1_cell"][key], key
    for key, text in WORDS["headline"]["found"].items():
        if key.startswith("C1-fails"):
            assert "materially worse" not in text and "not shown to stay within" in text, key


def _cell_c1(
    a: dict[str, Any], cell: str, delta: tuple[float, float, float], fill_hi: float
) -> None:
    mean, low, high = delta
    data = a["cells"][cell]
    data["delta"] = _numbers(mean, low, high)
    data["fill_difference"] = _numbers(fill_hi - 0.002, fill_hi - 0.004, fill_hi)
    cost_ok, fill_ok = high < data["margin"], fill_hi - 0.004 > w.FILL_FLOOR
    data["c1"] = {
        "cost_upper_below_margin": cost_ok,
        "fill_lower_above_floor": fill_ok,
        "passes": cost_ok and fill_ok,
    }
    a["C1"] = all(c["c1"]["passes"] for c in a["cells"].values())


@pytest.mark.parametrize(
    ("delta", "fill_hi", "outcome"),
    [
        ((3.0, -1.0, 15.0), 0.004, "fails_cost"),  # the interval includes zero: not shown within
        ((20.0, 16.0, 24.0), 0.004, "worse_cost"),  # the whole interval beyond the margin of 14.5
        ((1.0, 0.0, 2.0), -0.012, "worse_fill"),  # the whole fill interval below minus one point
        ((20.0, 16.0, 24.0), -0.012, "worse_both"),
    ],
)
def test_c1_s_outcome_follows_the_interval(
    delta: tuple[float, float, float], fill_hi: float, outcome: str
) -> None:
    a = analysis()
    _cell_c1(a, "N", delta, fill_hi)
    assert w.c1_cell(a["cells"]["N"]) == outcome
    found = w.headline(a, "attempt", WORDS, 34714612)["found"]
    assert "N (no shock)" in found
    assert ("materially worse" in found) == outcome.startswith("worse")
    sentence = w.claim_sentences(a, "W", WORDS)["C1 cells"]["N"]
    assert BRACES.search(sentence) is None


def test_c3_s_fill_failure_names_the_bound_not_a_fall() -> None:
    for key in ("fails_fill", "fails_both"):
        assert (
            "{fill_bound}" in WORDS["c3"][key] and "not shown to fall by less" in WORDS["c3"][key]
        )
        assert "{fill_bound}" in WORDS["short"]["c3"][key]
    for key, text in WORDS["headline"]["found"].items():
        if key.endswith("C3-fails"):
            assert "at equal fill" in text, key


def _ablate(a: dict[str, Any], low: float, high: float) -> None:
    for cell in w.CELLS:
        for component in COMPONENTS:
            numbers = a["cells"][cell]["ablations"][component]
            numbers.update(mean=(low + high) / 2, low90=low, high90=high, inside=False)


@pytest.mark.parametrize(
    ("low", "high", "outcome", "phrase"),
    [
        (16.0, 20.0, "effect", "wholly outside the margin"),
        (10.0, 20.0, "crosses_margin", "crosses the margin"),
        (-20.0, -10.0, "crosses_margin", "crosses the margin"),
    ],
)
def test_an_effect_is_said_only_for_an_interval_wholly_outside_the_margin(
    low: float, high: float, outcome: str, phrase: str
) -> None:
    a = analysis(ablations={c: False for c in COMPONENTS})
    _ablate(a, low, high)
    assert w.ablation(a, "freshness_guardian")[0] == outcome
    text = w.claim_sentences(a, "W", WORDS)["components"]["freshness_guardian"]
    assert phrase in text and BRACES.search(text) is None


def test_a_passed_cell_shows_the_bound_of_the_step_that_rejected_it() -> None:
    a = analysis(c2={"S1": "passed"})
    first = {
        "C2-S1": 17.0,
        "C2-S2": 0.0,
        "C2-S3": -1.0,
        "C3-waste-upper": 0.5,
        "C3-fill-lower": 0.0,
    }
    a["holm"]["steps"] = [
        {"bounds": first, "gamma": 0.00625, "h": 4, "rejected": ["C2-S1"]},
        {"bounds": {**first, "C2-S1": 19.5}, "gamma": 0.00833, "h": 3, "rejected": []},
    ]
    text = w.claim_sentences(a, "W", WORDS)["C2 cells"]["S1"]
    assert "+17.00" in text and "+19.50" not in text


def test_the_deviations_say_none_only_for_a_checked_run_without_any() -> None:
    def said(deviations: tuple[dict[str, str], ...], checked: bool) -> str:
        return "\n".join(render.deviations_lines("attempt", WORDS, deviations, checked))

    assert WORDS["deviations"]["none"] in said((), True)
    for deviations, checked in ((ONE, True), ((), False), (ONE, False)):
        text = said(deviations, checked)
        assert WORDS["deviations"]["none"] not in text
        assert (WORDS["deviations"]["unchecked"] in text) == (not checked)
        assert ("a corrected run" in text) == bool(deviations)
    page = render.proof_markdown(FROZEN, "attempt", 34714612, WORDS, TEMPLATE, ONE)
    assert WORDS["run_itself"]["listed"] in page and WORDS["run_itself"]["none"] not in page


# The second A7 review's repairs (truth session 7).


@pytest.mark.parametrize(("kind", "listed", "checked"), RUN_STATES)
def test_the_proof_page_says_what_the_map_says_about_the_run(
    kind: str, listed: bool, checked: bool
) -> None:
    """A failed run check and the run's own deviations reach the page a stranger reads, not only
    MAP.md: in what was found, in the attestation step and in a section of their own."""
    deviations = ONE if listed else ()
    page = render.proof_markdown(FROZEN, kind, 34714612, WORDS, TEMPLATE, deviations, checked)
    mapped = render.map_markdown(FROZEN, FROZEN, kind, 34714612, WORDS, deviations, checked)
    found = w.headline(FROZEN["W"]["analysis"], kind, WORDS, 34714612, listed, checked)["found"]
    assert found in page and found in mapped
    attempt = kind == "attempt"
    qualified = WORDS["headline"]["qualified"]
    assert (qualified["deviations"] in found) == (attempt and listed)
    assert (qualified["unchecked"] in found) == (not checked)
    chosen = "unchecked" if not checked else ("dry-run" if not attempt else "checked")
    for key, text in WORDS["attested"].items():
        assert (text in page) == (key == chosen), key
    said = WORDS["deviations"]
    assert (said["none"] in page) == (attempt and not listed and checked)
    assert (said["listed"] in page) == (attempt and listed)
    assert (said["unchecked"] in page) == (not checked)
    assert (said["dry-run"] in page) == (not attempt)
    for text in said.values():
        assert (text in page) == (text in mapped)
    assert (WORDS["run_itself"]["listed"] in page) == (attempt and listed)
    assert "\n## Deviations\n" in page and ("a corrected run" in page) == listed


def test_map_json_carries_whether_the_run_was_checked_and_its_deviations() -> None:
    document = json.loads(render.map_json(FROZEN, "attempt", "x", 34714612, WORDS, ONE, False))
    assert document["checked"] is False
    assert document["deviations"] == [dict(ONE[0])]
    assert WORDS["headline"]["qualified"]["unchecked"] in document["headline"]["found"]
    clean = json.loads(render.map_json(FROZEN, "attempt", "x", 34714612, WORDS))
    assert clean["checked"] is True and clean["deviations"] == []


@pytest.mark.parametrize(
    ("low", "high", "outcome"),
    [(-1.0, 1.0, "no_measured_effect"), (16.0, 20.0, "effect"), (10.0, 20.0, "crosses_margin")],
)
def test_the_ablation_table_gives_each_component_its_sentence_s_class(
    low: float, high: float, outcome: str
) -> None:
    a = analysis(ablations={c: outcome == "no_measured_effect" for c in COMPONENTS})
    if outcome != "no_measured_effect":
        _ablate(a, low, high)
    label = WORDS["short"]["ablation"][outcome]
    rows = render.ablation_table(a, WORDS)
    for component in COMPONENTS:
        assert w.ablation(a, component)[0] == outcome
        row = next(r for r in rows if r.startswith(f"| {WORDS['components'][component]} |"))
        assert row.endswith(f"| {label} |"), row


def test_the_worlds_are_compared_on_claims_not_on_the_outcomes_beneath_them() -> None:
    on_w = analysis(c2={"S2": "identical"})
    on_d1 = analysis(c2={"S2": "no_difference_shown"})
    assert w.c2_cell(on_w, "S2") != w.c2_cell(on_d1, "S2")
    assert w.world_compare(on_w, on_d1, WORDS) == WORDS["world_compare"]["same"]
    shown = analysis(
        c2={"S2": "passed"},
        ablations={"freshness_guardian": True, "surge_today@P/surge": False},
    )
    for cell in w.CELLS:
        shown["cells"][cell]["ablations"]["surge_today@P/surge"].update(
            mean=18.0, low90=16.0, high90=20.0, inside=False
        )
    text = w.world_compare(on_w, shown, WORDS)
    assert "C2 in S2 (a supplier's delay) is shown on W-d1 but is not shown on W." in text
    assert (
        "The surge response (Disruption Shield) has a measured effect on W-d1 but has an effect "
        "too small to count on W." in text
    )
    assert not re.search(r"[_@]|surge_today|freshness_guardian|C1 |C3 ", text), text
    assert BRACES.search(text) is None


def test_a_failed_c1_shows_the_bound_farthest_past_its_limit() -> None:
    a = analysis()
    _cell_c1(a, "N", (3.0, -1.0, 15.0), 0.004)
    _cell_c1(a, "L", (3.0, -1.0, 16.0), 0.004)
    text = w.short_claims(a, WORDS)["C1"]
    assert text.startswith("fails in N (no shock) and L (shelf lives halved);"), text
    assert "farthest in L (shelf lives halved): cost's upper bound +16.00" in text
    assert "against a margin of 14.50" in text
    b = analysis()
    _cell_c1(b, "S3", (1.0, 0.0, 2.0), -0.009)
    text = w.short_claims(b, WORDS)["C1"]
    assert "farthest in S3 (a supplier's outage): fill's lower bound -1.30 points" in text


def test_every_outcome_and_state_has_its_label() -> None:
    classes = {"effect", "no_measured_effect", "crosses_margin"}
    compare = WORDS["world_compare"]
    assert set(WORDS["ablation"]) == set(WORDS["short"]["ablation"]) == classes
    assert set(compare["verdict"]["ablation"]) == classes
    assert set(compare["subject"]) == set(compare["verdict"]) == {"C1", "C2", "C3", "ablation"}
    assert set(WORDS["short"]["c1"]) == {"holds", "fails_cost", "fails_fill"}
    assert set(WORDS["attested"]) == {"checked", "dry-run", "unchecked"}
    assert set(WORDS["headline"]["qualified"]) == {"deviations", "unchecked"}
    assert set(WORDS["run_itself"]) == {"dry-run", "none", "listed"}


def test_each_expected_sentence_reads_on_its_own() -> None:
    """C3's expectation follows C2's whichever way C2 went, so it leans on nothing before it."""
    for key, text in WORDS["expected"]["C3"].items():
        assert re.search(r"\btoo\b|\bas well\b|\balso\b", text) is None, key


def test_the_forest_plot_fits_any_outcome() -> None:
    a = analysis()
    a["cells"]["N"]["delta"] = _numbers(400.0, 350.0, 450.0)
    a["cells"]["S1"]["delta"] = _numbers(-123.45, -140.0, -110.0)
    svg = render.forest_svg("W", a, WORDS)
    width = float(re.search(r'<svg [^>]*width="(\d+)"', svg).group(1))  # type: ignore[union-attr]
    marks = [float(x) for x in re.findall(r'<circle cx="([-\d.]+)"', svg)]
    marks += [
        float(x)
        for line in re.findall(r"<line ([^>]*stroke-width=\"3\"[^>]*)/>", svg)
        for x in re.findall(r'x[12]="([-\d.]+)"', line)
    ]
    assert marks and all(render.LEFT <= x <= render.RIGHT for x in marks), marks
    for label in re.findall(r'<text x="(?:\d+)" y="\d+">([^<]*\[[^<]*)</text>', svg):
        assert render.RIGHT + 14 + render.CHAR * len(label) <= width, label
    centred = re.findall(r'<text x="([-\d.]+)" y="(\d+)" text-anchor', svg)
    row = min(int(y) for _, y in centred)  # the tick labels; the caption sits below them
    ticks = sorted(float(x) for x, y in centred if int(y) == row)
    assert len(ticks) >= 3
    assert all(b - a >= render.TICK_GAP for a, b in zip(ticks, ticks[1:], strict=False))
