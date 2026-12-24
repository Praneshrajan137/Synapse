"""Order feasibility constraints, pack-aware guard wrapper, and physical cycle floors.

Wraps (never modifies) ``synapse_kernel.release.guard.guard`` to fix its three traps:
1. Case-pack and MOQ feasibility inside the guard interval ``[ceil(q_I / 2), 2 * q_I]``.
2. Optional ``shelf_cap_qty`` / ``max_qty`` ceiling enforcement.
3. Explicit bypass flags for infeasible-incumbent repair and bounded test-stocking exploration.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from synapse_kernel.release.guard import guard as _sealed_guard

__all__ = [
    "check_physical_cycle_feasibility",
    "enumerate_feasible_orders",
    "is_feasible_order",
    "nearest_feasible_order",
    "wrap_guard_pack_aware",
]


def _is_exact_int(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, np.integer))


def _validate_constraint_params(
    *,
    case_pack: int,
    moq: int,
    max_qty: int | None = None,
    open_slots_available: int = 1,
) -> None:
    if not _is_exact_int(case_pack) or int(case_pack) < 1:
        raise ValueError(f"case_pack must be an int >= 1, got {case_pack!r}")
    if not _is_exact_int(moq) or int(moq) < 0:
        raise ValueError(f"moq must be an int >= 0, got {moq!r}")
    if max_qty is not None and (not _is_exact_int(max_qty) or int(max_qty) < 0):
        raise ValueError(f"max_qty must be None or an int >= 0, got {max_qty!r}")
    if not _is_exact_int(open_slots_available) or int(open_slots_available) < 0:
        raise ValueError(f"open_slots_available must be an int >= 0, got {open_slots_available!r}")


def _first_positive_feasible(case_pack: int, moq: int) -> int:
    if moq <= 0:
        return case_pack
    return ((moq + case_pack - 1) // case_pack) * case_pack


def is_feasible_order(
    qty: int,
    *,
    case_pack: int,
    moq: int = 0,
    max_qty: int | None = None,
    open_slots_available: int = 1,
    cutoff_open: bool = True,
) -> tuple[bool, list[str]]:
    """Validate whether ``qty`` satisfies integer, cutoff, slot, MOQ, pack, and cap constraints.

    A zero order (no order placed) does not require an open order slot and is allowed when the
    cutoff is closed. Any positive order requires ``cutoff_open=True``,
    ``open_slots_available >= 1``, ``qty >= moq``, ``qty % case_pack == 0``, and
    ``qty <= max_qty`` (if provided).
    """
    _validate_constraint_params(
        case_pack=case_pack,
        moq=moq,
        max_qty=max_qty,
        open_slots_available=open_slots_available,
    )
    if not _is_exact_int(qty):
        return False, ["NON_INTEGER_QTY"]

    q = int(qty)
    pack = int(case_pack)
    min_q = int(moq)
    reasons: list[str] = []

    if q < 0:
        reasons.append("NEGATIVE_QTY")
    if not cutoff_open and q != 0:
        reasons.append("CUTOFF_CLOSED")
    if q > 0 and int(open_slots_available) < 1:
        reasons.append("NO_OPEN_SLOT")
    if 0 < q < min_q:
        reasons.append("BELOW_MOQ")
    if q >= 0 and q % pack != 0:
        reasons.append("NOT_PACK_MULTIPLE")
    if max_qty is not None and q > int(max_qty):
        reasons.append("EXCEEDS_MAX_QTY")

    return len(reasons) == 0, reasons


def enumerate_feasible_orders(
    *,
    max_qty: int,
    case_pack: int,
    moq: int = 0,
    allow_zero: bool = True,
) -> list[int]:
    """Return sorted distinct feasible order quantities in ``[0, max_qty]``."""
    _validate_constraint_params(case_pack=case_pack, moq=moq, max_qty=max_qty)
    cap = int(max_qty)
    pack = int(case_pack)
    min_q = int(moq)

    orders: list[int] = [0] if allow_zero else []
    first_pos = _first_positive_feasible(pack, min_q)
    if first_pos <= cap:
        orders.extend(range(first_pos, cap + 1, pack))
    return orders


def nearest_feasible_order(
    qty: int,
    *,
    max_qty: int,
    case_pack: int,
    moq: int = 0,
    allow_zero: bool = True,
) -> int:
    """Return the feasible order nearest to ``qty`` (ties round up) in ``O(1)`` time."""
    _validate_constraint_params(case_pack=case_pack, moq=moq, max_qty=max_qty)
    if not _is_exact_int(qty):
        raise ValueError(f"qty must be an int, got {qty!r}")

    q = int(qty)
    cap = int(max_qty)
    pack = int(case_pack)
    min_q = int(moq)
    first_pos = _first_positive_feasible(pack, min_q)
    last_pos = (cap // pack) * pack

    candidates: list[int] = []
    if allow_zero:
        candidates.append(0)
    if first_pos <= last_pos:
        candidates.append(first_pos)
        candidates.append(last_pos)
        clamped = min(max(q, first_pos), last_pos)
        floor_c = (clamped // pack) * pack
        ceil_c = ((clamped + pack - 1) // pack) * pack
        if first_pos <= floor_c <= last_pos:
            candidates.append(floor_c)
        if first_pos <= ceil_c <= last_pos:
            candidates.append(ceil_c)

    if not candidates:
        raise ValueError(
            f"no feasible order exists for max_qty={cap}, case_pack={pack}, "
            f"moq={min_q}, allow_zero={allow_zero}"
        )

    best = min(set(candidates), key=lambda c: (abs(c - q), -c))
    return int(best)


def wrap_guard_pack_aware(
    challenger: int,
    incumbent: int,
    *,
    case_pack: int,
    moq: int = 0,
    max_qty: int | None = None,
    shelf_cap_qty: int | None = None,
    bypass_for_repair: bool = False,
    bypass_for_exploration: bool = False,
) -> tuple[int, list[str]]:
    """Wrap sealed ``guard`` with pack/MOQ projection, shelf caps, and explicit bypass flags.

    Does not edit ``synapse_kernel/release/guard.py``. Always returns a quantity that is feasible
    under ``case_pack``, ``moq``, and ``min(max_qty, shelf_cap_qty)`` (when set), plus audit
    reason codes describing every intervention.
    """
    _validate_constraint_params(case_pack=case_pack, moq=moq, max_qty=max_qty)
    if shelf_cap_qty is not None and (not _is_exact_int(shelf_cap_qty) or int(shelf_cap_qty) < 0):
        raise ValueError(f"shelf_cap_qty must be None or an int >= 0, got {shelf_cap_qty!r}")
    if not _is_exact_int(challenger):
        raise ValueError(f"challenger must be an int, got {challenger!r}")
    if not _is_exact_int(incumbent):
        raise ValueError(f"incumbent must be an int, got {incumbent!r}")

    chal = int(challenger)
    inc = int(incumbent)
    pack = int(case_pack)
    min_q = int(moq)
    caps = [int(c) for c in (max_qty, shelf_cap_qty) if c is not None]
    eff_cap: int | None = min(caps) if caps else None
    first_pos = _first_positive_feasible(pack, min_q)
    reasons: list[str] = []

    if bypass_for_repair or (bypass_for_exploration and inc == 0):
        reasons.append(
            "GUARD_BYPASSED_FOR_REPAIR" if bypass_for_repair else "GUARD_BYPASSED_FOR_EXPLORATION"
        )
        target = max(0, chal)
        if target != chal:
            reasons.append("CLAMPED_NON_NEGATIVE")
        if eff_cap is not None and target > eff_cap:
            target = eff_cap
            reasons.append("CAPPED_AT_SHELF_OR_MAX")
        proj_cap = eff_cap if eff_cap is not None else max(target + pack, first_pos)
        projected = nearest_feasible_order(
            target,
            max_qty=proj_cap,
            case_pack=pack,
            moq=min_q,
            allow_zero=True,
        )
        if projected != target:
            reasons.append("PROJECTED_TO_PACK_FEASIBLE")
        return projected, reasons

    if inc < 0:
        reasons.append("INVALID_NEGATIVE_INCUMBENT")
        return 0, reasons

    # Invoke the sealed PREREG-1 guard directly without modifying it.
    guarded_arr = _sealed_guard(
        np.array([chal], dtype=np.int64),
        np.array([inc], dtype=np.int64),
    )
    clipped = int(guarded_arr[0])
    low = (inc + 1) // 2
    high = 2 * inc

    if inc == 0 and chal > 0:
        reasons.append("GUARD_ZERO_LOCK")
    elif clipped != chal:
        reasons.append("GUARD_CLIPPED")

    high_eff = high
    if eff_cap is not None and clipped > eff_cap:
        clipped = eff_cap
        high_eff = min(high, eff_cap)
        reasons.append("CAPPED_AT_SHELF_OR_MAX")
    elif eff_cap is not None:
        high_eff = min(high, eff_cap)

    interval_candidates: list[int] = []
    if low <= 0 <= high_eff:
        interval_candidates.append(0)
    lo_pos = max(low, first_pos)
    if lo_pos <= high_eff:
        start_mult = ((lo_pos + pack - 1) // pack) * pack
        if start_mult <= high_eff:
            interval_candidates.extend(range(start_mult, high_eff + 1, pack))

    if interval_candidates:
        projected = min(set(interval_candidates), key=lambda c: (abs(c - clipped), -c))
        if projected != clipped:
            reasons.append("PROJECTED_INSIDE_GUARD_INTERVAL")
    else:
        fallback_cap = eff_cap if eff_cap is not None else max(high_eff + pack, first_pos)
        projected = nearest_feasible_order(
            clipped,
            max_qty=fallback_cap,
            case_pack=pack,
            moq=min_q,
            allow_zero=True,
        )
        reasons.append("GUARD_INTERVAL_NO_FEASIBLE_FALLBACK")

    if eff_cap is not None and projected > eff_cap:
        projected = (eff_cap // pack) * pack
        if 0 < projected < min_q:
            projected = 0
        reasons.append("CAPPED_AT_SHELF_OR_MAX")

    return int(projected), reasons


def _single_pack_floor(
    demand_per_day: float,
    effective_shelf_days: int,
    case_pack: int,
) -> dict[str, Any]:
    max_sellable = demand_per_day * float(effective_shelf_days)
    if effective_shelf_days <= 0:
        return {
            "case_pack": case_pack,
            "max_sellable_per_case": 0.0,
            "fresh_case_cover": math.inf if case_pack > 0 else 0.0,
            "full_service_feasible": False,
            "full_service_waste_per_case": float(case_pack),
            "full_service_waste_per_day_floor": math.inf if demand_per_day > 0.0 else 0.0,
            "full_service_waste_share_floor": math.inf if demand_per_day > 0.0 else 0.0,
            "constraint_binding_flag": True,
        }
    waste_per_case = max(0.0, float(case_pack) - max_sellable)
    waste_per_day = waste_per_case / float(effective_shelf_days)
    waste_share = (waste_per_case / max_sellable) if max_sellable > 0.0 else math.inf
    fcc = (float(case_pack) / max_sellable) if max_sellable > 0.0 else math.inf
    return {
        "case_pack": case_pack,
        "max_sellable_per_case": max_sellable,
        "fresh_case_cover": fcc,
        "full_service_feasible": True,
        "full_service_waste_per_case": waste_per_case,
        "full_service_waste_per_day_floor": waste_per_day,
        "full_service_waste_share_floor": waste_share,
        "constraint_binding_flag": bool(float(case_pack) > max_sellable),
    }


def check_physical_cycle_feasibility(
    *,
    demand_per_day: float,
    shelf_days: int,
    case_pack: int,
    receipt_age_days: int = 0,
) -> dict[str, Any]:
    """Deterministic steady-state waste and lost-sales floor calculator.

    Computes exact selling capacity over ``effective_shelf_days = max(0, shelf_days -
    receipt_age_days)`` and evaluates full-service waste floors for ``case_pack`` as well as
    counterfactual smaller pack sizes and shelf-life / receipt-age levers.
    """
    if not math.isfinite(demand_per_day) or demand_per_day < 0.0:
        raise ValueError(f"demand_per_day must be finite and >= 0, got {demand_per_day!r}")
    if not _is_exact_int(shelf_days) or int(shelf_days) < 1:
        raise ValueError(f"shelf_days must be an int >= 1, got {shelf_days!r}")
    if not _is_exact_int(case_pack) or int(case_pack) < 1:
        raise ValueError(f"case_pack must be an int >= 1, got {case_pack!r}")
    if not _is_exact_int(receipt_age_days) or int(receipt_age_days) < 0:
        raise ValueError(f"receipt_age_days must be an int >= 0, got {receipt_age_days!r}")

    d = float(demand_per_day)
    shelf = int(shelf_days)
    pack = int(case_pack)
    age = int(receipt_age_days)
    eff_shelf = max(0, shelf - age)

    primary = _single_pack_floor(d, eff_shelf, pack)
    max_sellable = float(primary["max_sellable_per_case"])
    max_zero_waste_pack = int(math.floor(max_sellable + 1e-12)) if eff_shelf > 0 else 0
    min_shelf_for_zero_waste: int | None = (
        int(math.ceil(pack / d - 1e-12)) + age if d > 0.0 else None
    )
    max_age_for_zero_waste: int | None = (
        max(0, shelf - int(math.ceil(pack / d - 1e-12)))
        if d > 0.0 and shelf * d >= pack - 1e-12
        else None
    )

    candidate_set = {pack, 1}
    for cand in (12, 8, 6, 4, 3, 2):
        if cand <= pack:
            candidate_set.add(cand)
    if 1 <= max_zero_waste_pack <= pack:
        candidate_set.add(max_zero_waste_pack)
    candidate_floors = [
        _single_pack_floor(d, eff_shelf, cand_pack)
        for cand_pack in sorted(candidate_set, reverse=True)
    ]

    return {
        "demand_per_day": d,
        "shelf_days": shelf,
        "receipt_age_days": age,
        "effective_shelf_days": eff_shelf,
        "case_pack": pack,
        "max_sellable_per_case": max_sellable,
        "fresh_case_cover": primary["fresh_case_cover"],
        "full_service_feasible": primary["full_service_feasible"],
        "full_service_waste_per_case": primary["full_service_waste_per_case"],
        "full_service_waste_per_day_floor": primary["full_service_waste_per_day_floor"],
        "full_service_waste_share_floor": primary["full_service_waste_share_floor"],
        "lost_sales_per_day_floor_if_delisted": d,
        "constraint_binding_flag": primary["constraint_binding_flag"],
        "max_zero_waste_pack": max_zero_waste_pack,
        "min_shelf_days_for_zero_waste": min_shelf_for_zero_waste,
        "max_receipt_age_for_zero_waste": max_age_for_zero_waste,
        "candidate_pack_floors": candidate_floors,
    }
