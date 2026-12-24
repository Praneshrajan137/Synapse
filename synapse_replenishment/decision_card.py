"""Single SKU-day human-facing Decision Card generator for Replenishment v2.

Produces one concrete, inspectable Decision Card (canonical sorted JSON and crisp Markdown)
from :class:`~synapse_replenishment.env.DecisionRecord` streams or ``orders.csv.gz``,
:class:`~synapse_replenishment.manifest.StoreAssumptions`, and item metadata. Zero web server,
zero dashboard, zero live purchase orders.
"""

from __future__ import annotations

import csv
import dataclasses
import gzip
import json
import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final

from synapse_replenishment.env import DecisionRecord

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    import numpy as np
    import numpy.typing as npt

    from synapse_replenishment.contracts import DecisionRecord as DecisionRecordV3
    from synapse_replenishment.manifest import StoreAssumptions
    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "CARD_ARM_ORDER",
    "SAFE_HUMAN_FALLBACK",
    "ItemMetadata",
    "build_decision_card",
    "build_decision_card_from_orders_gz",
    "load_decisions_from_orders_gz",
    "render_decision_card_markdown",
    "render_decision_card_v3",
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
_ARM_LABELS: Final[dict[str, str]] = dict(CARD_ARM_ORDER)


@dataclasses.dataclass(frozen=True)
class ItemMetadata:
    """Static SKU metadata displayed on a Decision Card when no ``ScenarioTape`` is passed."""

    item_index: int
    item_name: str
    store_id: int
    supplier_name: str
    lead_time_hours: int
    shelf_life_hours: int
    case_pack: int
    expected_daily_rate: float | None = None
    data_quality_ok: bool | None = None


def _parse_opt_float(text: str) -> float | None:
    stripped = text.strip()
    if not stripped:
        return None
    value = float(stripped)
    return value if math.isfinite(value) else None


def load_decisions_from_orders_gz(
    path: Path,
    *,
    censoring_mode: str | None = None,
    case_pack: int | None = None,
) -> tuple[dict[str, list[DecisionRecord]], dict[int, tuple[str, int, int]]]:
    """Load per-arm :class:`DecisionRecord` lists and item metadata from ``orders.csv.gz``.

    Returns ``(decisions_by_arm, item_info)`` where ``item_info[item_index]`` holds
    ``(item_name, store_id, case_pack)``. If the file holds multiple ``(censoring_mode,
    case_pack)`` slices and filters are omitted, raises ``ValueError`` rather than mixing slices.
    """
    available_slices: set[tuple[str, int]] = set()
    by_arm: dict[str, list[DecisionRecord]] = {}
    item_info: dict[int, tuple[str, int, int]] = {}

    with gzip.open(path, mode="rt", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            row_mode = row["censoring_mode"]
            row_pack = int(row["case_pack"])
            if censoring_mode is not None and row_mode != censoring_mode:
                continue
            if case_pack is not None and row_pack != case_pack:
                continue
            available_slices.add((row_mode, row_pack))
            if len(available_slices) > 1:
                raise ValueError(
                    f"{path} contains multiple slices {sorted(available_slices)}; "
                    "pass censoring_mode and case_pack explicitly"
                )
            arm = row["arm"]
            idx = int(row["item_index"])
            item_info[idx] = (row["item_name"], int(row["store_id"]), row_pack)
            by_arm.setdefault(arm, []).append(
                DecisionRecord(
                    hour=int(row["hour"]),
                    item_index=idx,
                    on_hand=int(row["on_hand"]),
                    on_order=int(row["on_order"]),
                    oldest_hours_to_expiry=int(row["oldest_hours_to_expiry"]),
                    raw_order=int(row["raw_order"]),
                    projected_order=int(row["projected_order"]),
                    used_fallback=bool(int(row["used_fallback"])),
                    forecast_mu=_parse_opt_float(row.get("forecast_mu", "")),
                    forecast_q=_parse_opt_float(row.get("forecast_q", "")),
                    expected_outdating=_parse_opt_float(row.get("expected_outdating", "")),
                )
            )

    if not by_arm:
        raise ValueError(
            f"No decision records matched in {path} "
            f"(censoring_mode={censoring_mode!r}, case_pack={case_pack!r})"
        )
    return by_arm, item_info


def _index_records(
    decisions_by_arm: Mapping[str, Sequence[DecisionRecord]],
) -> dict[tuple[int, int], dict[str, DecisionRecord]]:
    indexed: dict[tuple[int, int], dict[str, DecisionRecord]] = {}
    for arm, records in decisions_by_arm.items():
        for rec in records:
            indexed.setdefault((rec.item_index, rec.hour), {})[arm] = rec
    return indexed


def _compute_fcc(
    case_pack: int,
    shelf_life_hours: int | None,
    daily_rate: float | None,
) -> float | None:
    if shelf_life_hours is None or shelf_life_hours <= 0:
        return None
    if daily_rate is None or not math.isfinite(daily_rate) or daily_rate <= 0.0:
        return None
    shelf_days = shelf_life_hours / HOURS_PER_DAY
    return float(case_pack) / (daily_rate * shelf_days)


def _lookup_daily_rate(
    item_idx: int,
    *,
    tape: ScenarioTape | None,
    item_metadata: Mapping[int, ItemMetadata] | None,
    expected_daily_rate: npt.NDArray[np.float64] | Mapping[int, float] | None,
    measured_start_hour: int,
) -> float | None:
    if expected_daily_rate is not None:
        if isinstance(expected_daily_rate, Mapping):
            return float(expected_daily_rate[item_idx]) if item_idx in expected_daily_rate else None
        return float(expected_daily_rate[item_idx])
    if item_metadata is not None and item_idx in item_metadata:
        meta_rate = item_metadata[item_idx].expected_daily_rate
        if meta_rate is not None:
            return float(meta_rate)
    if tape is not None:
        measured_hours = int(tape.demand.shape[0]) - measured_start_hour
        if measured_hours > 0:
            measured_days = measured_hours / HOURS_PER_DAY
            return float(tape.demand[measured_start_hour:, item_idx].sum()) / measured_days
    return None


def _lookup_shelf_life(
    item_idx: int,
    *,
    tape: ScenarioTape | None,
    item_metadata: Mapping[int, ItemMetadata] | None,
    assumptions: StoreAssumptions,
) -> int:
    if item_metadata is not None and item_idx in item_metadata:
        return int(item_metadata[item_idx].shelf_life_hours)
    if tape is not None:
        return int(tape.shelf_life_hours[item_idx])
    return int(assumptions.shelf_life_hours_grid[0])


def _lookup_case_pack(
    item_idx: int,
    *,
    tape: ScenarioTape | None,
    item_metadata: Mapping[int, ItemMetadata] | None,
    assumptions: StoreAssumptions,
) -> int:
    if item_metadata is not None and item_idx in item_metadata:
        return int(item_metadata[item_idx].case_pack)
    if tape is not None:
        return int(tape.case_pack[item_idx])
    return int(assumptions.case_pack)


def _select_best_sku_day(
    indexed: Mapping[tuple[int, int], Mapping[str, DecisionRecord]],
    *,
    tape: ScenarioTape | None,
    item_metadata: Mapping[int, ItemMetadata] | None,
    expected_daily_rate: npt.NDArray[np.float64] | Mapping[int, float] | None,
    assumptions: StoreAssumptions,
    measured_start_hour: int,
) -> tuple[int, int]:
    candidates = [
        key for key, arms in indexed.items() if key[1] >= measured_start_hour and len(arms) >= 2
    ]
    if not candidates:
        candidates = [key for key in indexed if key[1] >= measured_start_hour]
    if not candidates:
        candidates = list(indexed.keys())
    if not candidates:
        raise ValueError("decisions_by_arm contains no DecisionRecord entries")

    # Prefer pairs where baseline A and learned/ML arm (C-Residual or B1) both exist.
    preferred_pool = [
        key
        for key in candidates
        if "A" in indexed[key] and ("C-Residual" in indexed[key] or "B1" in indexed[key])
    ]
    pool = preferred_pool if preferred_pool else candidates

    def _score(key: tuple[int, int]) -> tuple[int, int, int, int, int, int]:
        idx, hr = key
        arms = indexed[key]
        if "A" in arms:
            a_proj = arms["A"].projected_order
            diffs = [
                abs(arms[name].projected_order - a_proj)
                for name in ("C-Residual", "B1")
                if name in arms
            ]
            if not diffs:
                diffs = [abs(rec.projected_order - a_proj) for rec in arms.values()]
            disagreement = max(diffs)
        else:
            projs = [rec.projected_order for rec in arms.values()]
            disagreement = max(projs) - min(projs)

        has_outdating = int(
            any(
                rec.expected_outdating is not None and rec.expected_outdating > 0.0
                for rec in arms.values()
            )
        )
        sample_rec = next(iter(arms.values()))
        shelf_h = _lookup_shelf_life(
            idx, tape=tape, item_metadata=item_metadata, assumptions=assumptions
        )
        pack = _lookup_case_pack(
            idx, tape=tape, item_metadata=item_metadata, assumptions=assumptions
        )
        rate = _lookup_daily_rate(
            idx,
            tape=tape,
            item_metadata=item_metadata,
            expected_daily_rate=expected_daily_rate,
            measured_start_hour=measured_start_hour,
        )
        fcc = _compute_fcc(pack, shelf_h, rate)
        has_expiry_or_fcc = int(
            has_outdating == 1
            or (0 <= sample_rec.oldest_hours_to_expiry <= shelf_h)
            or (fcc is not None and fcc > 0.5)
        )
        return (
            int(disagreement > 0),
            has_expiry_or_fcc,
            disagreement,
            has_outdating,
            -idx,
            -hr,
        )

    return max(pool, key=_score)


def _choose_recommended_arm(
    present_arms: Mapping[str, DecisionRecord],
    requested: str | None,
) -> str:
    if requested is not None:
        if requested not in present_arms:
            raise ValueError(
                f"recommended_arm={requested!r} not present at selected SKU-day; "
                f"available={sorted(present_arms)}"
            )
        return requested
    for candidate in ("C-Residual", "B-Opt", "B1", "A"):
        if candidate in present_arms:
            return candidate
    return next(iter(present_arms))


def _explain_difference(
    rec_arm: str,
    rec: DecisionRecord,
    base_a: DecisionRecord | None,
) -> list[str]:
    reasons: list[str] = []
    if rec.used_fallback:
        reasons.append(
            f"{rec_arm} triggered safe fallback (order set to 0) because data_quality_ok=False."
        )
        return reasons
    if base_a is None:
        reasons.append(
            f"Baseline arm A is absent at this SKU-day; showing standalone {rec_arm} order "
            f"{rec.projected_order} units (raw={rec.raw_order})."
        )
        return reasons

    delta = rec.projected_order - base_a.projected_order
    if rec_arm == "A":
        reasons.append(
            f"Recommended arm is baseline A (static I2), ordering {rec.projected_order} units."
        )
        return reasons

    if delta == 0:
        reasons.append(f"{rec_arm} matches A at {rec.projected_order} units (delta=0).")
    else:
        direction = "higher" if delta > 0 else "lower"
        reasons.append(
            f"{rec_arm} orders {rec.projected_order} units vs A's {base_a.projected_order} "
            f"({delta:+d} units, {direction})."
        )

    if rec.forecast_mu is not None and base_a.forecast_mu is not None:
        mu_shift = rec.forecast_mu - base_a.forecast_mu
        if abs(mu_shift) > 1e-6:
            reasons.append(
                f"Forecast shift: protection-interval mean moved from {base_a.forecast_mu:.2f} "
                f"to {rec.forecast_mu:.2f} ({mu_shift:+.2f} units)."
            )
        else:
            reasons.append(
                f"Forecast shift: identical protection-interval mean ({rec.forecast_mu:.2f} units)."
            )

    if rec.expected_outdating is not None and base_a.expected_outdating is not None:
        out_shift = rec.expected_outdating - base_a.expected_outdating
        if abs(out_shift) > 1e-6:
            reasons.append(
                f"Expiry subtraction (expected outdating): moved from "
                f"{base_a.expected_outdating:.2f} to {rec.expected_outdating:.2f} "
                f"({out_shift:+.2f} units)."
            )

    if rec_arm == "B-Opt":
        reasons.append(
            "Stochastic optimization: B-Opt trades off overdispersion-adjusted lost-sale risk "
            "against FIFO expiry waste rather than using a static service factor."
        )
    elif rec_arm == "C-Residual":
        reasons.append(
            "Learned residual: C-Residual adjusts the base-stock order using its trained "
            "state-dependent residual policy over B1."
        )

    raw_delta = rec.raw_order - base_a.raw_order
    if rec.projected_order != rec.raw_order:
        reasons.append(
            f"Case-pack projection: raw order {rec.raw_order} rounded to pack multiple "
            f"{rec.projected_order} (raw delta vs A: {raw_delta:+d})."
        )
    return reasons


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
    """Build a single structured SKU-day Decision Card dict ready for JSON and Markdown."""
    indexed = _index_records(decisions_by_arm)
    if (item_index is None) != (hour is None):
        raise ValueError("pass both item_index and hour, or neither for automatic selection")
    if item_index is not None and hour is not None:
        key = (int(item_index), int(hour))
        if key not in indexed:
            raise KeyError(f"No DecisionRecord found for item_index={item_index}, hour={hour}")
    else:
        key = _select_best_sku_day(
            indexed,
            tape=tape,
            item_metadata=item_metadata,
            expected_daily_rate=expected_daily_rate,
            assumptions=assumptions,
            measured_start_hour=measured_start_hour,
        )

    sel_item, sel_hour = key
    present_arms = indexed[key]
    ref_arm = "A" if "A" in present_arms else next(iter(present_arms))
    ref_rec = present_arms[ref_arm]
    unique_states = {
        (rec.on_hand, rec.on_order, rec.oldest_hours_to_expiry) for rec in present_arms.values()
    }
    states_differ_across_arms = len(unique_states) > 1

    meta_entry = item_metadata.get(sel_item) if item_metadata is not None else None
    if meta_entry is not None:
        item_name = meta_entry.item_name
        store_id = meta_entry.store_id
        supplier_name = meta_entry.supplier_name
        lead_time_hours = meta_entry.lead_time_hours
        shelf_life_hours = meta_entry.shelf_life_hours
        case_pack = meta_entry.case_pack
        if meta_entry.data_quality_ok is not None:
            dq_ok = meta_entry.data_quality_ok
        elif tape is not None and 0 <= sel_hour < tape.data_quality_ok.shape[0]:
            dq_ok = bool(tape.data_quality_ok[sel_hour, sel_item])
        else:
            dq_ok = not any(r.used_fallback for r in present_arms.values())
    elif tape is not None:
        sup_idx = int(tape.item_supplier[sel_item])
        spec = tape.suppliers[sup_idx]
        item_name = tape.item_names[sel_item]
        store_id = int(tape.store_ids[sel_item])
        supplier_name = spec.name
        lead_time_hours = spec.lead_time_hours
        shelf_life_hours = int(tape.shelf_life_hours[sel_item])
        case_pack = int(tape.case_pack[sel_item])
        dq_ok = bool(tape.data_quality_ok[sel_hour, sel_item])
    else:
        spec = assumptions.suppliers[0]
        item_name = f"item-{sel_item}"
        store_id = 0
        supplier_name = spec.name
        lead_time_hours = spec.lead_time_hours
        shelf_life_hours = int(assumptions.shelf_life_hours_grid[0])
        case_pack = int(assumptions.case_pack)
        dq_ok = not any(r.used_fallback for r in present_arms.values())

    daily_rate = _lookup_daily_rate(
        sel_item,
        tape=tape,
        item_metadata=item_metadata,
        expected_daily_rate=expected_daily_rate,
        measured_start_hour=measured_start_hour,
    )
    fcc = _compute_fcc(case_pack, shelf_life_hours, daily_rate)
    fcc_warning = (
        f"WARNING: Fresh Case Cover ({fcc:.2f}) > 1.0 — one case ({case_pack} units) exceeds "
        f"expected demand over the {shelf_life_hours / HOURS_PER_DAY:.1f}-day shelf life."
        if fcc is not None and fcc > 1.0
        else None
    )

    canonical_keys = [arm for arm, _ in CARD_ARM_ORDER]
    extra_keys = sorted(k for k in present_arms if k not in _ARM_LABELS)
    table_keys = canonical_keys + extra_keys

    base_a = present_arms.get("A")
    comparison_rows: list[dict[str, Any]] = []
    for arm_key in table_keys:
        label = _ARM_LABELS.get(arm_key, arm_key)
        rec = present_arms.get(arm_key)
        if rec is None:
            comparison_rows.append(
                {
                    "arm": arm_key,
                    "label": label,
                    "available": False,
                    "on_hand": None,
                    "on_order": None,
                    "oldest_hours_to_expiry": None,
                    "forecast_mu": None,
                    "expected_outdating": None,
                    "raw_order": None,
                    "projected_order": None,
                    "delta_vs_A": None,
                    "used_fallback": None,
                }
            )
        else:
            comparison_rows.append(
                {
                    "arm": arm_key,
                    "label": label,
                    "available": True,
                    "on_hand": rec.on_hand,
                    "on_order": rec.on_order,
                    "oldest_hours_to_expiry": rec.oldest_hours_to_expiry,
                    "forecast_mu": rec.forecast_mu,
                    "expected_outdating": rec.expected_outdating,
                    "raw_order": rec.raw_order,
                    "projected_order": rec.projected_order,
                    "delta_vs_A": (
                        rec.projected_order - base_a.projected_order if base_a is not None else None
                    ),
                    "used_fallback": rec.used_fallback,
                }
            )

    rec_arm = _choose_recommended_arm(present_arms, recommended_arm)
    rec_record = present_arms[rec_arm]
    why_reasons = _explain_difference(rec_arm, rec_record, base_a)

    missing_info: list[str] = [
        (
            f"Shelf life ({shelf_life_hours}h) is taken from StoreAssumptions grid rather than "
            "lot-level batch timestamps or cold-chain sensor readings."
        ),
        (
            f"Unit economics (price={assumptions.price:.2f}, margin={assumptions.margin:.2f}, "
            f"beyond={assumptions.beyond:.2f}, carrying={assumptions.carrying:.2f}) are "
            "store-level assumptions, not realized SKU-level invoice costs."
        ),
        (
            "Pre-cutoff promo, discount, and activity timestamps are absent in history_only "
            "mode; sudden promotions may cause unmodeled demand spikes."
        ),
        (
            f"Book on-hand ({ref_rec.on_hand} units in reference arm {ref_arm}) has not been "
            "physically verified; phantom stock, shrinkage, and unrecorded waste are unobserved."
            if states_differ_across_arms
            else (
                f"Book on-hand ({ref_rec.on_hand} units) has not been physically verified; "
                "phantom stock, shrinkage, and unrecorded waste are unobserved."
            )
        ),
    ]
    if fcc_warning is not None:
        missing_info.append(fcc_warning)
    if not dq_ok:
        missing_info.append(
            f"data_quality_ok=False at cutoff hour {sel_hour}: automated orders were suppressed "
            "by safe fallback."
        )

    return {
        "schema_version": "synapse.replenishment.decision_card.v2",
        "header": {
            "item_index": sel_item,
            "item_name": item_name,
            "store_id": store_id,
            "cutoff_hour": sel_hour,
            "cutoff_day": sel_hour // HOURS_PER_DAY,
            "hour_of_day": sel_hour % HOURS_PER_DAY,
            "supplier_name": supplier_name,
            "lead_time_hours": lead_time_hours,
            "shelf_life_hours": shelf_life_hours,
            "case_pack": case_pack,
            "expected_daily_rate": daily_rate,
            "fresh_case_cover": fcc,
            "fcc_gt_1_warning": fcc_warning,
        },
        "current_state": {
            "reference_arm": ref_arm,
            "states_differ_across_arms": states_differ_across_arms,
            "on_hand_units": ref_rec.on_hand,
            "oldest_batch_remaining_hours": ref_rec.oldest_hours_to_expiry,
            "on_order_units": ref_rec.on_order,
            "data_quality_ok": dq_ok,
        },
        "recommended_arm": rec_arm,
        "recommended_projected_order": rec_record.projected_order,
        "comparison": comparison_rows,
        "explanation": {
            "why_differs_from_A": why_reasons,
            "missing_information": missing_info,
            "safe_human_fallback": SAFE_HUMAN_FALLBACK,
        },
    }


def build_decision_card_from_orders_gz(
    orders_gz_path: Path,
    assumptions: StoreAssumptions,
    *,
    censoring_mode: str | None = None,
    case_pack: int | None = None,
    tape: ScenarioTape | None = None,
    item_index: int | None = None,
    hour: int | None = None,
    recommended_arm: str | None = None,
    measured_start_hour: int = 0,
) -> dict[str, Any]:
    """Convenience wrapper loading ``orders.csv.gz`` and building a single Decision Card."""
    by_arm, item_info = load_decisions_from_orders_gz(
        orders_gz_path,
        censoring_mode=censoring_mode,
        case_pack=case_pack,
    )
    meta_map: dict[int, ItemMetadata] = {}
    for idx, (name, store_id, pack) in item_info.items():
        if tape is not None:
            sup_idx = int(tape.item_supplier[idx])
            spec = tape.suppliers[sup_idx]
            shelf_h = int(tape.shelf_life_hours[idx])
            dq_ok: bool | None = (
                bool(tape.data_quality_ok[hour, idx])
                if hour is not None and 0 <= hour < tape.data_quality_ok.shape[0]
                else None
            )
        else:
            spec = assumptions.suppliers[0]
            shelf_h = int(assumptions.shelf_life_hours_grid[0])
            dq_ok = None
        meta_map[idx] = ItemMetadata(
            item_index=idx,
            item_name=name,
            store_id=store_id,
            supplier_name=spec.name,
            lead_time_hours=spec.lead_time_hours,
            shelf_life_hours=shelf_h,
            case_pack=pack,
            data_quality_ok=dq_ok,
        )
    return build_decision_card(
        by_arm,
        assumptions,
        tape=tape,
        item_metadata=meta_map,
        item_index=item_index,
        hour=hour,
        recommended_arm=recommended_arm,
        measured_start_hour=measured_start_hour,
    )


def _fmt_opt_float(value: float | None, fmt: str = ".2f") -> str:
    return "n/a" if value is None else format(value, fmt)


def _fmt_opt_int(value: int | None, *, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    return f"{value:+d}" if signed else f"{value}"


def render_decision_card_markdown(card: Mapping[str, Any]) -> str:
    """Render a Decision Card dictionary as crisp human-review Markdown."""
    hdr = card["header"]
    state = card["current_state"]
    expl = card["explanation"]
    fcc_str = _fmt_opt_float(hdr["fresh_case_cover"], ".3f")
    oldest = state["oldest_batch_remaining_hours"]
    oldest_str = "empty (-1)" if oldest < 0 else f"{oldest}h"

    lines: list[str] = [
        f"# Decision Card — `{hdr['item_name']}` (store {hdr['store_id']}, "
        f"hour {hdr['cutoff_hour']})",
        "",
        "> **Review only** — no live purchase order issued.",
        "",
        "## Header",
        f"- **Item**: `{hdr['item_name']}` (index `{hdr['item_index']}`)",
        f"- **Store**: `{hdr['store_id']}`",
        f"- **Cutoff Hour**: `{hdr['cutoff_hour']}` "
        f"(day `{hdr['cutoff_day']}`, `{hdr['hour_of_day']:02d}:00`)",
        f"- **Supplier / Lead Time**: `{hdr['supplier_name']}` / `{hdr['lead_time_hours']}h`",
        f"- **Shelf Life**: `{hdr['shelf_life_hours']}h`",
        f"- **Case Pack**: `{hdr['case_pack']}`",
        f"- **Fresh Case Cover (FCC)**: `{fcc_str}`",
    ]
    if hdr.get("fcc_gt_1_warning"):
        lines.append(f"- **FCC Warning**: {hdr['fcc_gt_1_warning']}")

    ref_arm_label = state.get("reference_arm", "A")
    lines.extend(
        [
            "",
            f"## Current State (reference arm: `{ref_arm_label}`)",
            f"- **On-Hand Units**: `{state['on_hand_units']}`",
            f"- **Oldest Batch Remaining**: `{oldest_str}`",
            f"- **On-Order Units**: `{state['on_order_units']}`",
            f"- **Data Quality OK**: `{state['data_quality_ok']}`",
        ]
    )
    if state.get("states_differ_across_arms"):
        lines.extend(
            [
                "",
                "> **Note**: Simulated inventory trajectories differ across arms at this cutoff; "
                "see per-arm `on_hand`, `on_order`, and `oldest_hte` columns below.",
            ]
        )
    lines.extend(
        [
            "",
            "## Policy Comparison",
            "",
            f"Recommended arm: **`{card['recommended_arm']}`** "
            f"(`{card['recommended_projected_order']}` units)",
            "",
            "| Arm | on_hand | on_order | oldest_hte | forecast_mu | expected_outdating | "
            "raw_order | projected_order | delta_vs_A | used_fallback |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
    )
    for row in card["comparison"]:
        if not row["available"]:
            lines.append(
                f"| {row['label']} | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |"
            )
            continue
        fb = "yes" if row["used_fallback"] else "no"
        row_hte = row.get("oldest_hours_to_expiry")
        row_hte_str = "n/a" if row_hte is None else ("empty (-1)" if row_hte < 0 else f"{row_hte}h")
        lines.append(
            f"| {row['label']} | {_fmt_opt_int(row.get('on_hand'))} | "
            f"{_fmt_opt_int(row.get('on_order'))} | {row_hte_str} | "
            f"{_fmt_opt_float(row['forecast_mu'])} | "
            f"{_fmt_opt_float(row['expected_outdating'])} | "
            f"{_fmt_opt_int(row['raw_order'])} | "
            f"{_fmt_opt_int(row['projected_order'])} | "
            f"{_fmt_opt_int(row['delta_vs_A'], signed=True)} | {fb} |"
        )

    lines.extend(["", "## Why Recommended Order Differs From A"])
    for item in expl["why_differs_from_A"]:
        lines.append(f"- {item}")

    lines.extend(["", "## Missing Information & Warnings"])
    for item in expl["missing_information"]:
        lines.append(f"- {item}")

    lines.extend(
        [
            "",
            "## Safe Human Fallback",
            f"> {expl['safe_human_fallback']}",
            "",
        ]
    )
    return "\n".join(lines)


def write_decision_card(card: Mapping[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Write ``decision_card.json`` (canonical sorted compact LF) and ``decision_card.md``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "decision_card.json"
    md_path = out_dir / "decision_card.md"
    payload = json.dumps(card, sort_keys=True, separators=(",", ":")) + "\n"
    json_path.write_text(payload, encoding="utf-8", newline="\n")
    md_path.write_text(render_decision_card_markdown(card), encoding="utf-8", newline="\n")
    return json_path, md_path


def render_decision_card_v3(record: DecisionRecordV3) -> tuple[dict[str, Any], str]:
    """Render Decision Card v3 ``(card_dict, markdown)`` from a v3 ``DecisionRecord``.

    Advisory-only: never issues live purchase orders, never alters ``use_by`` expiry dates, and
    never falls back to hardcoded boilerplate bullets or blind arm priority.
    """
    top_voi = record.voi_recommendations[0] if record.voi_recommendations else None
    override_codes = tuple(record.override_slot_codes)

    world_rows: list[dict[str, Any]] = []
    factor_by_world: dict[str, str] = {}
    for share in record.factor_regret_share:
        factor_by_world[share.worst_world_id] = share.factor_tag
        factor_by_world[share.best_world_id] = share.factor_tag
    if record.strongest_counterexample:
        ce_wid = str(record.strongest_counterexample.get("world_id", ""))
        ce_tag = str(record.strongest_counterexample.get("factor_tag", ""))
        if ce_wid and ce_tag:
            factor_by_world[ce_wid] = ce_tag

    for world_id in sorted(record.cost_by_world):
        world_rows.append(
            {
                "world_id": world_id,
                "factor_tag": factor_by_world.get(world_id, ""),
                "incumbent_cost": record.incumbent_cost_by_world.get(world_id),
                "proposed_cost": record.cost_by_world.get(world_id),
                "delta_vs_incumbent": record.delta_vs_incumbent_by_world.get(world_id),
                "regret": record.regret_by_world.get(world_id),
                "fill_rate": record.fill_rate_by_world.get(world_id),
                "waste_cvar95": record.waste_cvar95_by_world.get(world_id),
            }
        )

    levers_json = [
        {
            "lever_type": lv.lever_type,
            "current_value": lv.current_value,
            "candidate_value": lv.candidate_value,
            "waste_per_day_current": lv.waste_per_day_current,
            "waste_per_day_candidate": lv.waste_per_day_candidate,
            "waste_reduction_per_day": lv.waste_reduction_per_day,
            "binding": lv.binding,
            "note": lv.note,
        }
        for lv in record.counterfactual_levers
    ]
    factor_json = [
        {
            "factor_tag": fs.factor_tag,
            "regret_spread": fs.regret_spread,
            "share": fs.share,
            "worst_world_id": fs.worst_world_id,
            "best_world_id": fs.best_world_id,
        }
        for fs in record.factor_regret_share
    ]
    top_voi_json: dict[str, Any] | None = (
        {
            "channel": top_voi.channel,
            "aisle_group": top_voi.aisle_group,
            "batch_key": top_voi.batch_key,
            "voi_1day": top_voi.voi_1day,
            "voi_horizon": top_voi.voi_horizon,
            "evsi_bayes": top_voi.evsi_bayes,
            "voi_mmr": top_voi.voi_mmr,
            "c_meas": top_voi.c_meas,
            "net_value": top_voi.net_value,
            "triggered": top_voi.triggered,
            "reason": top_voi.reason,
        }
        if top_voi is not None
        else None
    )

    disclaimer = (
        "Advisory only — no live purchase order issued. Existing batch use_by expiry dates "
        "are immutable food-safety floors and must never be extended or altered."
    )
    card_dict: dict[str, Any] = {
        "schema_version": "synapse.replenishment.decision_card.v3",
        "advisory_only": True,
        "disclaimer": disclaimer,
        "sku_id": record.sku_id,
        "store_id": record.store_id,
        "item_name": record.item_name,
        "supplier_name": record.supplier_name,
        "as_of": record.as_of,
        "decision_status": record.decision_status.value,
        "review_disposition": record.review_disposition.value,
        "constraint_binding_flag": record.constraint_binding_flag,
        "counterfactual_levers": levers_json,
        "incumbent_qty": record.incumbent_qty,
        "proposed_qty": record.proposed_qty,
        "guard_projected_qty": record.guard_projected_qty,
        "guard_reasons": list(record.guard_reasons),
        "case_pack": record.case_pack,
        "moq": record.moq,
        "max_qty": record.max_qty,
        "safe_interval": list(record.safe_interval) if record.safe_interval is not None else None,
        "mmr_qty": record.mmr_qty,
        "max_regret_at_mmr": record.max_regret_at_mmr,
        "worst_case_improvement": record.worst_case_improvement,
        "x_max_source": record.x_max_source,
        "declared_x_max": record.declared_x_max,
        "x_max_sensitivity": record.x_max_sensitivity,
        "world_comparison": world_rows,
        "factor_regret_share": factor_json,
        "strongest_counterexample": record.strongest_counterexample,
        "voi_request": top_voi_json,
        "test_stocking_recommended": record.test_stocking_recommended,
        "test_stocking_note": record.test_stocking_note,
        "cap_staleness_logged": record.cap_staleness_logged,
        "reason_codes": list(record.reason_codes),
        "override_slot": {
            "required_when_overriding": True,
            "allowed_reason_codes": list(override_codes),
            "selected_reason_code": None,
            "override_qty": None,
            "note": "",
        },
        "provenance": {
            "as_of_hash": record.as_of_hash,
            "replay_hash": record.replay_hash,
            "policy_version": record.policy_version,
            "record_schema_version": record.schema_version,
        },
    }

    safe_iv_str = (
        f"[{record.safe_interval[0]}, {record.safe_interval[1]}]"
        if record.safe_interval is not None
        else "empty"
    )
    lines: list[str] = [
        f"# Decision Card v3 — `{record.sku_id}` "
        f"(store `{record.store_id}`, as of `{record.as_of}`)",
        "",
        f"> **{disclaimer}**",
        "",
        "## Decision Summary",
        f"- **Decision Status**: `{record.decision_status.value}`",
        f"- **Review Disposition**: `{record.review_disposition.value}`",
        f"- **Proposed vs Incumbent Qty**: `{record.proposed_qty}` vs `{record.incumbent_qty}` "
        f"(pack `{record.case_pack}`, MOQ `{record.moq}`, max `{record.max_qty}`)",
        f"- **Safe Improvement Interval (`S_strict`)**: `{safe_iv_str}`",
        f"- **Minimax-Regret Qty (`Q_MMR`)**: `{_fmt_opt_int(record.mmr_qty)}` "
        f"(max regret `{_fmt_opt_float(record.max_regret_at_mmr)}`)",
        f"- **Worst-Case Improvement**: `{_fmt_opt_float(record.worst_case_improvement)}`",
        "- **Reason Codes**: "
        f"`{', '.join(record.reason_codes) if record.reason_codes else 'none'}`",
        f"- **Guard Projection**: `{_fmt_opt_int(record.guard_projected_qty)}` "
        f"({', '.join(record.guard_reasons) if record.guard_reasons else 'none'})",
        "",
        "## Structural Constraint Diagnostics (Orthogonal)",
        f"- **Constraint Binding**: `{record.constraint_binding_flag}`",
    ]
    if record.counterfactual_levers:
        for lv in record.counterfactual_levers:
            lines.append(
                f"- Lever `{lv.lever_type}`: `{lv.current_value}` -> "
                f"`{lv.candidate_value}` "
                f"(waste/day `{_fmt_opt_float(lv.waste_per_day_current)}` -> "
                f"`{_fmt_opt_float(lv.waste_per_day_candidate)}`, "
                f"delta `{_fmt_opt_float(lv.waste_reduction_per_day)}`): {lv.note}"
            )
    else:
        lines.append("- No counterfactual constraint levers triggered.")

    lines.extend(
        [
            "",
            "## Identification Cap Provenance",
            f"- **x_max_source**: `{record.x_max_source}`",
            f"- **declared_x_max**: `{_fmt_opt_int(record.declared_x_max)}`",
        ]
    )
    if record.x_max_sensitivity:
        sens_parts = [
            f"{k}: worst_delta={_fmt_opt_float(v.get('worst_case_improvement'))} "
            f"(stable={v.get('stable')})"
            for k, v in sorted(record.x_max_sensitivity.items())
        ]
        lines.append(f"- **x_max Sensitivity**: {'; '.join(sens_parts)}")

    lines.extend(
        [
            "",
            "## Per-World Cost & Regret Comparison",
            "",
            "| World | Incumbent Cost | Proposed Cost | Delta (Q0 - Q) | Regret | "
            "Fill Rate | Waste CVaR95 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    if world_rows:
        for row in world_rows:
            lines.append(
                f"| `{row['world_id']}` | {_fmt_opt_float(row['incumbent_cost'])} | "
                f"{_fmt_opt_float(row['proposed_cost'])} | "
                f"{_fmt_opt_float(row['delta_vs_incumbent'])} | "
                f"{_fmt_opt_float(row['regret'])} | "
                f"{_fmt_opt_float(row['fill_rate'], '.3f')} | "
                f"{_fmt_opt_float(row['waste_cvar95'])} |"
            )
    else:
        lines.append("| none | n/a | n/a | n/a | n/a | n/a | n/a |")

    lines.extend(["", "## Factor Regret Attribution"])
    if factor_json:
        for fs in factor_json:
            lines.append(
                f"- `{fs['factor_tag']}`: share=`{fs['share']:.3f}`, "
                f"spread=`{fs['regret_spread']:.2f}` "
                f"(worst=`{fs['worst_world_id']}`, best=`{fs['best_world_id']}`)"
            )
    else:
        lines.append("- No factor regret attribution available.")

    lines.extend(["", "## Strongest Counterexample"])
    if record.strongest_counterexample:
        ce = record.strongest_counterexample
        lines.append(
            f"- World `{ce.get('world_id')}` (`{ce.get('factor_tag')}`): "
            f"incumbent={_fmt_opt_float(ce.get('incumbent_cost'))}, "
            f"proposed={_fmt_opt_float(ce.get('proposed_cost'))}, "
            f"delta={_fmt_opt_float(ce.get('delta_vs_incumbent'))}, "
            f"regret={_fmt_opt_float(ce.get('regret'))}."
        )
    else:
        lines.append("- None.")

    lines.extend(["", "## Single Ranked VOI Observation Request"])
    if top_voi is not None:
        lines.append(
            f"- **Channel**: `{top_voi.channel}` (aisle=`{top_voi.aisle_group}`, "
            f"batch_key=`{top_voi.batch_key}`)"
        )
        lines.append(
            f"- **Value**: `VOI_1d={top_voi.voi_1day:.2f}`, "
            f"`VOI_horizon={top_voi.voi_horizon:.2f}`, `c_meas={top_voi.c_meas:.2f}`, "
            f"`net={top_voi.net_value:.2f}`, `triggered={top_voi.triggered}` "
            f"({top_voi.reason})"
        )
    else:
        lines.append("- None.")

    if record.test_stocking_recommended and record.test_stocking_note:
        lines.extend(["", "## Bounded Exploration Note", f"- {record.test_stocking_note}"])

    lines.extend(
        [
            "",
            "## Mandatory Override Reason-Code Slot",
            f"- Allowed codes: `{', '.join(override_codes)}`",
            "- Selected reason code: `________________` | Override qty: `________`",
            "",
            "## Replay Provenance",
            f"- **as_of_hash**: `{record.as_of_hash}`",
            f"- **replay_hash**: `{record.replay_hash}`",
            f"- **policy_version**: `{record.policy_version}` | "
            f"**schema**: `{record.schema_version}`",
            "",
        ]
    )
    return card_dict, "\n".join(lines)
