"""Single SKU-day human-facing Decision Card generator for Replenishment v2."""

from __future__ import annotations

import dataclasses
import json
import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    import numpy as np
    import numpy.typing as npt

    from synapse_replenishment.env import DecisionRecord
    from synapse_replenishment.manifest import StoreAssumptions
    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "CARD_ARM_ORDER",
    "SAFE_HUMAN_FALLBACK",
    "ItemMetadata",
    "build_decision_card",
    "render_decision_card_markdown",
    "write_decision_card",
]

HOURS_PER_DAY: Final[int] = 24
SAFE_HUMAN_FALLBACK: Final[str] = (
    "Verify physical shelf count before placing order; no live PO issued"
)
CARD_ARM_ORDER: Final[tuple[tuple[str, str], ...]] = (
    ("A", "A (static I2)"),
    ("B1", "B1 (causal LGBM)"),
    ("B-Opt", "B-Opt (stochastic opt)"),
    ("C-Residual", "C-Residual (learned)"),
)
_LABELS: Final[dict[str, str]] = dict(CARD_ARM_ORDER)


@dataclasses.dataclass(frozen=True)
class ItemMetadata:
    """Static SKU metadata when no ``ScenarioTape`` is passed."""

    item_index: int
    item_name: str
    store_id: int
    supplier_name: str
    lead_time_hours: int
    shelf_life_hours: int
    case_pack: int
    expected_daily_rate: float | None = None
    data_quality_ok: bool | None = None


def _fcc(pack: int, shelf_h: int | None, rate: float | None) -> float | None:
    if not shelf_h or shelf_h <= 0 or rate is None or not math.isfinite(rate) or rate <= 0.0:
        return None
    return float(pack) / (rate * (shelf_h / HOURS_PER_DAY))


def _rate(
    idx: int,
    tape: ScenarioTape | None,
    meta: Mapping[int, ItemMetadata] | None,
    rates: npt.NDArray[np.float64] | Mapping[int, float] | None,
    start_h: int,
) -> float | None:
    if rates is not None:
        return float(rates[idx]) if (not isinstance(rates, Mapping) or idx in rates) else None
    if meta and idx in meta and meta[idx].expected_daily_rate is not None:
        return float(meta[idx].expected_daily_rate)  # type: ignore[arg-type]
    if tape is not None and (mh := int(tape.demand.shape[0]) - start_h) > 0:
        return float(tape.demand[start_h:, idx].sum()) / (mh / HOURS_PER_DAY)
    return None


def _select_sku_day(
    indexed: Mapping[tuple[int, int], Mapping[str, DecisionRecord]],
    tape: ScenarioTape | None,
    meta: Mapping[int, ItemMetadata] | None,
    rates: npt.NDArray[np.float64] | Mapping[int, float] | None,
    assumptions: StoreAssumptions,
    start_h: int,
) -> tuple[int, int]:
    cands = (
        [k for k, v in indexed.items() if k[1] >= start_h and len(v) >= 2]
        or [k for k in indexed if k[1] >= start_h]
        or list(indexed)
    )
    if not cands:
        raise ValueError("decisions_by_arm contains no DecisionRecord entries")
    pool = [
        k for k in cands if "A" in indexed[k] and ("C-Residual" in indexed[k] or "B1" in indexed[k])
    ] or cands

    def _score(key: tuple[int, int]) -> tuple[int, int, int, int, int, int]:
        idx, hr = key
        arms = indexed[key]
        if "A" in arms:
            ap = arms["A"].projected_order
            ds = [abs(arms[n].projected_order - ap) for n in ("C-Residual", "B1") if n in arms]
            dis = max(ds) if ds else max(abs(r.projected_order - ap) for r in arms.values())
        else:
            ps = [r.projected_order for r in arms.values()]
            dis = max(ps) - min(ps)
        outd = int(any((r.expected_outdating or 0.0) > 0.0 for r in arms.values()))
        sh = (
            int(meta[idx].shelf_life_hours)
            if (meta and idx in meta)
            else (
                int(tape.shelf_life_hours[idx])
                if tape
                else int(assumptions.shelf_life_hours_grid[0])
            )
        )
        pk = (
            int(meta[idx].case_pack)
            if (meta and idx in meta)
            else (int(tape.case_pack[idx]) if tape else int(assumptions.case_pack))
        )
        f = _fcc(pk, sh, _rate(idx, tape, meta, rates, start_h))
        ef = int(
            outd == 1
            or (0 <= next(iter(arms.values())).oldest_hours_to_expiry <= sh)
            or (f is not None and f > 0.5)
        )
        return (int(dis > 0), ef, dis, outd, -idx, -hr)

    return max(pool, key=_score)


def build_decision_card(
    decisions_by_arm: Mapping[str, Sequence[DecisionRecord]],
    assumptions: StoreAssumptions,
    *,
    tape: ScenarioTape | None = None,
    item_metadata: Mapping[int, ItemMetadata] | None = None,
    expected_daily_rate: npt.NDArray[np.float64] | Mapping[int, float] | None = None,
    item_index: int | None = None,
    hour: int | None = None,
    recommended_arm: str | None = None,
    measured_start_hour: int = 0,
) -> dict[str, Any]:
    """Build a structured single SKU-day Decision Card dict for JSON and Markdown."""
    indexed: dict[tuple[int, int], dict[str, DecisionRecord]] = {}
    for arm, records in decisions_by_arm.items():
        for rec in records:
            indexed.setdefault((rec.item_index, rec.hour), {})[arm] = rec
    if (item_index is None) != (hour is None):
        raise ValueError("pass both item_index and hour, or neither")
    if item_index is not None and hour is not None:
        key = (int(item_index), int(hour))
        if key not in indexed:
            raise KeyError(f"No DecisionRecord found for item_index={item_index}, hour={hour}")
    else:
        key = _select_sku_day(
            indexed, tape, item_metadata, expected_daily_rate, assumptions, measured_start_hour
        )
    i_sel, h_sel = key
    arms = indexed[key]
    ref_arm = "A" if "A" in arms else next(iter(arms))
    ref = arms[ref_arm]
    diff_states = (
        len({(r.on_hand, r.on_order, r.oldest_hours_to_expiry) for r in arms.values()}) > 1
    )
    m = item_metadata.get(i_sel) if item_metadata else None
    if m is not None:
        name, sid, sup, lead_h, shelf_h, pack = (
            m.item_name,
            m.store_id,
            m.supplier_name,
            m.lead_time_hours,
            m.shelf_life_hours,
            m.case_pack,
        )
        dq = (
            m.data_quality_ok
            if m.data_quality_ok is not None
            else (
                bool(tape.data_quality_ok[h_sel, i_sel])
                if tape is not None and 0 <= h_sel < tape.data_quality_ok.shape[0]
                else not any(r.used_fallback for r in arms.values())
            )
        )
    elif tape is not None:
        sp = tape.suppliers[int(tape.item_supplier[i_sel])]
        name, sid, sup, lead_h = (
            tape.item_names[i_sel],
            int(tape.store_ids[i_sel]),
            sp.name,
            sp.lead_time_hours,
        )
        shelf_h, pack, dq = (
            int(tape.shelf_life_hours[i_sel]),
            int(tape.case_pack[i_sel]),
            bool(tape.data_quality_ok[h_sel, i_sel]),
        )
    else:
        sp = assumptions.suppliers[0]
        name, sid, sup, lead_h = f"item-{i_sel}", 0, sp.name, sp.lead_time_hours
        shelf_h, pack = int(assumptions.shelf_life_hours_grid[0]), int(assumptions.case_pack)
        dq = not any(r.used_fallback for r in arms.values())
    rate = _rate(i_sel, tape, item_metadata, expected_daily_rate, measured_start_hour)
    fcc = _fcc(pack, shelf_h, rate)
    fcc_warn = (
        f"WARNING: Fresh Case Cover ({fcc:.2f}) > 1.0." if (fcc is not None and fcc > 1.0) else None
    )
    base_a = arms.get("A")
    keys = [k for k, _ in CARD_ARM_ORDER] + sorted(k for k in arms if k not in _LABELS)
    rows = [
        {
            "arm": k,
            "label": _LABELS.get(k, k),
            "available": (r := arms.get(k)) is not None,
            "on_hand": r.on_hand if r else None,
            "on_order": r.on_order if r else None,
            "oldest_hours_to_expiry": r.oldest_hours_to_expiry if r else None,
            "forecast_mu": r.forecast_mu if r else None,
            "expected_outdating": r.expected_outdating if r else None,
            "raw_order": r.raw_order if r else None,
            "projected_order": r.projected_order if r else None,
            "delta_vs_A": (r.projected_order - base_a.projected_order) if (r and base_a) else None,
            "used_fallback": r.used_fallback if r else None,
        }
        for k in keys
    ]
    if recommended_arm is not None and recommended_arm not in arms:
        raise ValueError(f"recommended_arm={recommended_arm!r} not in {sorted(arms)}")
    rec_arm = recommended_arm or next(
        (c for c in ("C-Residual", "B-Opt", "B1", "A") if c in arms), next(iter(arms))
    )
    rec = arms[rec_arm]
    why = (
        [f"{rec_arm} safe fallback (order=0): data_quality_ok=False."]
        if rec.used_fallback
        else [f"{rec_arm} orders {rec.projected_order} (raw={rec.raw_order})."]
        if (base_a is None or rec_arm == "A")
        else [
            f"{rec_arm} orders {rec.projected_order} vs A={base_a.projected_order} "
            f"({rec.projected_order - base_a.projected_order:+d})."
        ]
    )
    missing = [
        f"Shelf life ({shelf_h}h) is from StoreAssumptions, not lot-level batch timestamps.",
        (
            f"Economics (price={assumptions.price:.2f}, margin={assumptions.margin:.2f}, "
            f"carrying={assumptions.carrying:.2f}) are store-level assumptions."
        ),
        f"Book on-hand ({ref.on_hand} in {ref_arm}) is unverified (phantom stock unobserved).",
    ]
    if fcc_warn:
        missing.append(fcc_warn)
    if not dq:
        missing.append(f"data_quality_ok=False at cutoff hour {h_sel}.")
    return {
        "schema_version": "synapse.replenishment.decision_card.v2",
        "header": {
            "item_index": i_sel,
            "item_name": name,
            "store_id": sid,
            "cutoff_hour": h_sel,
            "cutoff_day": h_sel // HOURS_PER_DAY,
            "hour_of_day": h_sel % HOURS_PER_DAY,
            "supplier_name": sup,
            "lead_time_hours": lead_h,
            "shelf_life_hours": shelf_h,
            "case_pack": pack,
            "expected_daily_rate": rate,
            "fresh_case_cover": fcc,
            "fcc_gt_1_warning": fcc_warn,
        },
        "current_state": {
            "reference_arm": ref_arm,
            "states_differ_across_arms": diff_states,
            "on_hand_units": ref.on_hand,
            "oldest_batch_remaining_hours": ref.oldest_hours_to_expiry,
            "on_order_units": ref.on_order,
            "data_quality_ok": dq,
        },
        "recommended_arm": rec_arm,
        "recommended_projected_order": rec.projected_order,
        "comparison": rows,
        "explanation": {
            "why_differs_from_A": why,
            "missing_information": missing,
            "safe_human_fallback": SAFE_HUMAN_FALLBACK,
        },
    }


def _fmt(val: float | int | None, fmt: str = "") -> str:
    return "n/a" if val is None else (format(val, fmt) if fmt else str(val))


def render_decision_card_markdown(card: Mapping[str, Any]) -> str:
    """Render a Decision Card dict as compact human-review Markdown."""
    h, st, ex = card["header"], card["current_state"], card["explanation"]
    old = st["oldest_batch_remaining_hours"]
    old_str = "empty (-1)" if old < 0 else f"{old}h"
    lines = [
        f"# Decision Card — `{h['item_name']}` (store {h['store_id']}, hour {h['cutoff_hour']})",
        "",
        "> **Review only** — no live purchase order issued.",
        "",
        (
            f"- **Supplier / Lead / Shelf / Pack**: `{h['supplier_name']}` / "
            f"`{h['lead_time_hours']}h` / `{h['shelf_life_hours']}h` / `{h['case_pack']}`"
        ),
        (
            f"- **FCC**: `{_fmt(h['fresh_case_cover'], '.3f')}` | "
            f"**On-Hand (reference arm: `{st['reference_arm']}`)**: `{st['on_hand_units']}` | "
            f"**Oldest**: `{old_str}` | **On-Order**: `{st['on_order_units']}`"
        ),
    ]
    if st.get("states_differ_across_arms"):
        lines.extend(["", "> Simulated inventory trajectories differ across arms at this cutoff."])
    lines.extend(
        [
            "",
            (
                "| Arm | on_hand | on_order | oldest_hte | forecast_mu | outdating | "
                "raw | proj | delta_A | fb |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
    )
    for r in card["comparison"]:
        if not r["available"]:
            lines.append(f"| {r['label']} | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |")
            continue
        rh = r["oldest_hours_to_expiry"]
        hs = "n/a" if rh is None else ("empty (-1)" if rh < 0 else f"{rh}h")
        lines.append(
            f"| {r['label']} | {_fmt(r['on_hand'])} | {_fmt(r['on_order'])} | {hs} | "
            f"{_fmt(r['forecast_mu'], '.2f')} | {_fmt(r['expected_outdating'], '.2f')} | "
            f"{_fmt(r['raw_order'])} | {_fmt(r['projected_order'])} | "
            f"{_fmt(r['delta_vs_A'], '+d')} | {'yes' if r['used_fallback'] else 'no'} |"
        )
    lines.extend(
        [
            "",
            "## Why Differs From A",
            *(f"- {x}" for x in ex["why_differs_from_A"]),
            "",
            "## Missing Information",
            *(f"- {x}" for x in ex["missing_information"]),
            "",
            f"> {ex['safe_human_fallback']}",
            "",
        ]
    )
    return "\n".join(lines)


def write_decision_card(card: Mapping[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Write canonical ``decision_card.json`` and ``decision_card.md``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    jp, mp = out_dir / "decision_card.json", out_dir / "decision_card.md"
    jp.write_text(
        json.dumps(card, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    mp.write_text(render_decision_card_markdown(card), encoding="utf-8", newline="\n")
    return jp, mp
