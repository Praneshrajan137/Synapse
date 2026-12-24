"""Bitemporal event replay and Square/ERPNext/canonical JSON adapters.

Enforces strict point-in-time visibility (``available_at <= as_of``), chronological replay by
``(occurred_at, event_seq)``, and immutability of existing batch ``use_by`` expiry dates.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from synapse_replenishment.contracts import (
    FACTOR_TAGS,
    AsOfEvent,
    AsOfSnapshot,
    BatchLot,
    EventType,
    ModelWorld,
    ModelWorldSet,
    parse_rfc3339,
    reject_nonfinite_json_constant,
    validate_finite_tree,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "from_erpnext_batch_export",
    "from_square_events",
    "load_snapshot_json",
    "replay_bitemporal_events",
]


def _iso_utc(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _parse_iso_date(value: str | None) -> date | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if "T" in text or " " in text:
        return parse_rfc3339(text).date()
    return date.fromisoformat(text)


def _as_int(value: Any, *, field_name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be an integer, not bool")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError(f"{field_name} must be a whole integer, got {value!r}")
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f"{field_name} must not be blank")
        try:
            return int(text)
        except ValueError:
            parsed = float(text)
            if not math.isfinite(parsed) or not parsed.is_integer():
                raise ValueError(f"{field_name} must be a whole integer, got {value!r}") from None
            return int(parsed)
    raise ValueError(f"{field_name} must be an integer, got {value!r}")


def _as_float(value: Any, *, field_name: str, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"{field_name} must be finite, got {value!r}")
    return parsed


def _as_opt_int(value: Any, *, field_name: str) -> int | None:
    if value is None:
        return None
    return _as_int(value, field_name=field_name)


def _as_opt_float(value: Any, *, field_name: str) -> float | None:
    if value is None:
        return None
    return _as_float(value, field_name=field_name)


def _normalize_use_by(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _parse_pending_receipts(raw: Any) -> tuple[tuple[int, int], ...]:
    if not raw:
        return ()
    out: list[tuple[int, int]] = []
    for entry in raw:
        if isinstance(entry, dict):
            due = _as_int(
                entry.get("days_until_arrival", entry.get("eta_days", 0)),
                field_name="pending_receipt.days_until_arrival",
            )
            qty = _as_int(entry.get("qty", 0), field_name="pending_receipt.qty")
        elif isinstance(entry, (list, tuple)) and len(entry) == 2:
            due = _as_int(entry[0], field_name="pending_receipt[0]")
            qty = _as_int(entry[1], field_name="pending_receipt[1]")
        else:
            raise ValueError(f"Invalid pending_receipt entry: {entry!r}")
        out.append((due, qty))
    return tuple(out)


def _parse_batch_lots(raw: Any) -> tuple[BatchLot, ...]:
    if not raw:
        return ()
    lots: list[BatchLot] = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            raise ValueError(f"Invalid batch_lot entry: {entry!r}")
        lots.append(
            BatchLot(
                batch_id=str(entry["batch_id"]),
                qty=_as_int(entry["qty"], field_name="batch_lot.qty"),
                remaining_life_days=_as_int(
                    entry["remaining_life_days"], field_name="batch_lot.remaining_life_days"
                ),
                use_by=_normalize_use_by(entry.get("use_by")),
                receipt_date=_normalize_use_by(entry.get("receipt_date")),
            )
        )
    return tuple(lots)


def _build_age_vector_from_batches(
    batches: Mapping[str, Mapping[str, Any]],
    *,
    as_of_dt: datetime,
    shelf_life_days: int,
) -> tuple[tuple[BatchLot, ...], tuple[int, ...], bool]:
    as_of_date = as_of_dt.date()
    lots: list[BatchLot] = []
    horizon = max(1, shelf_life_days)
    age_vec = [0] * horizon
    expired_any = False
    for batch_id in sorted(batches):
        info = batches[batch_id]
        qty = int(info["qty"])
        use_by_raw = info.get("use_by")
        use_by_str = str(use_by_raw) if use_by_raw is not None else None
        if use_by_str is not None:
            exp_date = _parse_iso_date(use_by_str)
            rem_days = (exp_date - as_of_date).days if exp_date is not None else horizon
        else:
            rem_days = horizon
        if qty > 0:
            lots.append(
                BatchLot(
                    batch_id=batch_id,
                    qty=qty,
                    remaining_life_days=rem_days,
                    use_by=use_by_str,
                    receipt_date=info.get("receipt_date"),
                )
            )
            if rem_days <= 0:
                expired_any = True
            else:
                slot = min(rem_days, horizon) - 1
                age_vec[slot] += qty
    return tuple(lots), tuple(age_vec), expired_any


def replay_bitemporal_events(
    events: Sequence[AsOfEvent],
    *,
    as_of: datetime | str,
    initial_on_hand: int = 0,
    strict_use_by: bool = True,
) -> dict[str, Any]:
    """Replay inventory events as of ``as_of`` without backwards knowledge leakage.

    Events with ``available_at > as_of`` are strictly ignored. Known events are sorted by
    ``(occurred_at, event_seq, event_id)`` so late-arriving offline sales that occurred before a
    ``PHYSICAL_COUNT`` apply before the count resets the baseline.

    For ``SALE`` and ``EXPIRY``, ``abs(qty_or_delta)`` units are subtracted so both signed
    (``-3``) and magnitude (``3``) conventions behave identically. ``DELTA_ADJUSTMENT`` and
    ``RECONCILIATION`` apply signed ``qty_or_delta``. ``PHYSICAL_COUNT`` resets ``on_hand`` to
    ``qty_or_delta``.
    """
    as_of_dt = parse_rfc3339(as_of, field_name="as_of")
    reason_codes: list[str] = []
    if isinstance(initial_on_hand, bool) or not isinstance(initial_on_hand, int):
        raise ValueError(f"initial_on_hand must be an int, got {initial_on_hand!r}")
    conservation_ok = initial_on_hand >= 0
    if initial_on_hand < 0:
        reason_codes.append("NEGATIVE_INITIAL_ON_HAND")

    known: list[AsOfEvent] = []
    ignored_future_ids: list[str] = []
    for event in events:
        if event.available_at > as_of_dt:
            ignored_future_ids.append(event.event_id)
        else:
            known.append(event)

    # Sort chronologically by occurred_at (never available_at) so late offline events sit in place.
    known.sort(key=lambda ev: (ev.occurred_at, ev.event_seq, ev.event_id))

    use_by_registry: dict[str, str] = {}
    use_by_mutation_detected = False
    batches: dict[str, dict[str, Any]] = {}
    reconciliation_deltas: list[dict[str, Any]] = []
    applied_event_ids: list[str] = []
    on_hand = initial_on_hand
    had_negative_intermediate = on_hand < 0
    last_event_at: datetime | None = None

    for ev in known:
        applied_event_ids.append(ev.event_id)
        if last_event_at is None or ev.occurred_at > last_event_at:
            last_event_at = ev.occurred_at

        if ev.batch_id is not None and ev.use_by is not None:
            existing = use_by_registry.get(ev.batch_id)
            if existing is not None and existing != ev.use_by:
                use_by_mutation_detected = True
                code = "USE_BY_MUTATION_FORBIDDEN"
                if code not in reason_codes:
                    reason_codes.append(code)
                if strict_use_by:
                    raise ValueError(
                        f"USE_BY_MUTATION_FORBIDDEN: batch {ev.batch_id!r} attempted to change "
                        f"use_by from {existing!r} to {ev.use_by!r}"
                    )
            else:
                use_by_registry[ev.batch_id] = ev.use_by

        if ev.batch_id is not None and ev.batch_id not in batches:
            batches[ev.batch_id] = {
                "qty": 0,
                "use_by": use_by_registry.get(ev.batch_id, ev.use_by),
                "receipt_date": None,
            }

        prev_oh = on_hand
        if ev.event_type == EventType.PHYSICAL_COUNT:
            if ev.qty_or_delta < 0:
                conservation_ok = False
                if "NEGATIVE_PHYSICAL_COUNT" not in reason_codes:
                    reason_codes.append("NEGATIVE_PHYSICAL_COUNT")
            on_hand = ev.qty_or_delta
            if ev.batch_id is not None:
                batches[ev.batch_id]["qty"] = ev.qty_or_delta
            elif batches:
                # Reconcile store-level physical count against tracked batch quantities so
                # sum(batch_lots) == on_hand holds downstream.
                batch_sum = sum(max(0, int(info["qty"])) for info in batches.values())
                if ev.qty_or_delta != batch_sum:
                    code = "BATCH_AGE_RECONCILED_FROM_STORE_COUNT"
                    if code not in reason_codes:
                        reason_codes.append(code)
                if ev.qty_or_delta < batch_sum:
                    deficit = batch_sum - ev.qty_or_delta
                    # Deplete oldest-expiry batches first (FEFO/FIFO); missing use_by goes last.
                    ordered_bids = sorted(
                        batches.keys(),
                        key=lambda bid: (
                            batches[bid].get("use_by") is None,
                            str(batches[bid].get("use_by") or ""),
                            bid,
                        ),
                    )
                    for bid in ordered_bids:
                        cur = max(0, int(batches[bid]["qty"]))
                        if deficit <= 0:
                            break
                        take = min(cur, deficit)
                        batches[bid]["qty"] = cur - take
                        deficit -= take
                elif ev.qty_or_delta > batch_sum:
                    surplus = ev.qty_or_delta - batch_sum
                    unrec_key = "__unreconciled_age__"
                    if unrec_key not in batches:
                        batches[unrec_key] = {
                            "qty": 0,
                            "use_by": None,
                            "receipt_date": ev.occurred_at.date().isoformat(),
                        }
                    batches[unrec_key]["qty"] = int(batches[unrec_key]["qty"]) + surplus
            reconciliation_deltas.append(
                {
                    "event_id": ev.event_id,
                    "occurred_at": _iso_utc(ev.occurred_at),
                    "available_at": _iso_utc(ev.available_at),
                    "prior_on_hand": prev_oh,
                    "counted_on_hand": ev.qty_or_delta,
                    "delta": ev.qty_or_delta - prev_oh,
                }
            )
        elif ev.event_type == EventType.RECEIPT:
            if ev.qty_or_delta < 0:
                conservation_ok = False
                if "NEGATIVE_RECEIPT_QTY" not in reason_codes:
                    reason_codes.append("NEGATIVE_RECEIPT_QTY")
            on_hand += ev.qty_or_delta
            if ev.batch_id is not None:
                batches[ev.batch_id]["qty"] += ev.qty_or_delta
                if batches[ev.batch_id]["receipt_date"] is None:
                    batches[ev.batch_id]["receipt_date"] = ev.occurred_at.date().isoformat()
        elif ev.event_type in (EventType.SALE, EventType.EXPIRY):
            units = abs(ev.qty_or_delta)
            on_hand -= units
            if ev.batch_id is not None:
                batches[ev.batch_id]["qty"] -= units
        elif ev.event_type in (EventType.DELTA_ADJUSTMENT, EventType.RECONCILIATION):
            on_hand += ev.qty_or_delta
            if ev.batch_id is not None:
                batches[ev.batch_id]["qty"] += ev.qty_or_delta
            if ev.event_type == EventType.RECONCILIATION:
                reconciliation_deltas.append(
                    {
                        "event_id": ev.event_id,
                        "occurred_at": _iso_utc(ev.occurred_at),
                        "available_at": _iso_utc(ev.available_at),
                        "prior_on_hand": prev_oh,
                        "counted_on_hand": on_hand,
                        "delta": ev.qty_or_delta,
                    }
                )

        if on_hand < 0:
            had_negative_intermediate = True

    if on_hand < 0:
        conservation_ok = False
        if "NEGATIVE_ON_HAND" not in reason_codes:
            reason_codes.append("NEGATIVE_ON_HAND")
    if use_by_mutation_detected:
        conservation_ok = False

    last_age_hours = (
        max(0.0, (as_of_dt - last_event_at).total_seconds() / 3600.0)
        if last_event_at is not None
        else 0.0
    )

    return {
        "as_of": _iso_utc(as_of_dt),
        "initial_on_hand": initial_on_hand,
        "on_hand": on_hand,
        "applied_events": applied_event_ids,
        "ignored_future_event_ids": ignored_future_ids,
        "ignored_future_count": len(ignored_future_ids),
        "reconciliation_deltas": reconciliation_deltas,
        "batches": batches,
        "use_by_registry": use_by_registry,
        "use_by_mutation_detected": use_by_mutation_detected,
        "conservation_ok": conservation_ok,
        "had_negative_intermediate": had_negative_intermediate,
        "last_event_at": None if last_event_at is None else _iso_utc(last_event_at),
        "last_event_age_hours": last_age_hours,
        "reason_codes": tuple(sorted(set(reason_codes))),
    }


def _extract_square_event(raw: Mapping[str, Any], idx: int) -> tuple[AsOfEvent | None, str | None]:
    ev_type_raw = str(raw.get("event_type") or raw.get("type") or "").upper()
    nested: Mapping[str, Any] = raw
    if ev_type_raw == "PHYSICAL_COUNT" and isinstance(raw.get("physical_count"), Mapping):
        nested = raw["physical_count"]
    elif ev_type_raw == "ADJUSTMENT" and isinstance(raw.get("adjustment"), Mapping):
        nested = raw["adjustment"]

    avail_raw = nested.get("available_at", raw.get("available_at"))
    if avail_raw is None:
        return None, "MISSING_AVAILABLE_AT_WATERMARK"
    occ_raw = nested.get("occurred_at", raw.get("occurred_at"))
    if occ_raw is None:
        return None, "MISSING_OCCURRED_AT"

    if ev_type_raw == "PHYSICAL_COUNT":
        ev_type = EventType.PHYSICAL_COUNT
        qty = _as_int(
            nested.get("quantity", nested.get("qty_or_delta", 0)),
            field_name="square.physical_count.quantity",
        )
    elif ev_type_raw in ("ADJUSTMENT", "DELTA_ADJUSTMENT"):
        ev_type = EventType.DELTA_ADJUSTMENT
        raw_qty = _as_int(
            nested.get("quantity", nested.get("qty_or_delta", 0)),
            field_name="square.adjustment.quantity",
        )
        to_state = str(nested.get("to_state", "")).upper()
        from_state = str(nested.get("from_state", "")).upper()
        subtractive_states = {
            "SOLD",
            "WASTE",
            "NONE",
            "DAMAGED",
            "EXPIRED",
            "LOST",
            "SHRINK",
        }
        if raw_qty > 0 and from_state == "IN_STOCK" and to_state in subtractive_states:
            qty = -raw_qty
        elif raw_qty > 0 and to_state == "IN_STOCK" and from_state in {"NONE", "ORDERED"}:
            qty = raw_qty
        else:
            qty = raw_qty
    else:
        ev_type = EventType(ev_type_raw)
        qty = _as_int(
            nested.get("quantity", nested.get("qty_or_delta", 0)),
            field_name="square.event.quantity",
        )

    return (
        AsOfEvent(
            event_id=str(raw.get("event_id") or nested.get("uid") or f"sq-{idx}"),
            event_seq=_as_int(raw.get("event_seq", idx), field_name="square.event_seq"),
            occurred_at=parse_rfc3339(occ_raw, field_name="square.occurred_at"),
            available_at=parse_rfc3339(avail_raw, field_name="square.available_at"),
            event_type=ev_type,
            qty_or_delta=qty,
            batch_id=_normalize_use_by(nested.get("batch_id", raw.get("batch_id"))),
            use_by=_normalize_use_by(nested.get("use_by", raw.get("use_by"))),
            sku_id=str(nested.get("catalog_object_id", raw.get("sku_id", ""))),
            store_id=str(nested.get("location_id", raw.get("store_id", ""))),
            source="square",
            note=str(raw.get("note", nested.get("note", ""))),
        ),
        None,
    )


def _snapshot_from_common_fields(
    payload: Mapping[str, Any],
    *,
    as_of_dt: datetime,
    on_hand: int,
    source_schema: str,
    batch_lots: tuple[BatchLot, ...],
    opening_age_vector: tuple[int, ...],
    data_quality_ok: bool,
    reasons: list[str],
    last_event_age_hours: float,
    conservation_ok: bool,
    use_by_mutation_detected: bool,
    expired_to_zero: bool,
    extra_notes: tuple[str, ...] = (),
) -> AsOfSnapshot:
    declared_x_max = _as_opt_int(payload.get("declared_x_max"), field_name="declared_x_max")
    x_max_source = _normalize_use_by(payload.get("x_max_source"))
    if declared_x_max is None:
        reasons.append("MISSING_DECLARED_X_MAX")
        data_quality_ok = False
    if x_max_source is None:
        reasons.append("MISSING_X_MAX_SOURCE")
        data_quality_ok = False
    return AsOfSnapshot(
        sku_id=str(payload.get("sku_id", payload.get("item_code", "unknown-sku"))),
        store_id=str(payload.get("store_id", payload.get("warehouse", "unknown-store"))),
        as_of=_iso_utc(as_of_dt),
        on_hand=on_hand,
        opening_age_vector=opening_age_vector,
        pending_receipts=_parse_pending_receipts(payload.get("pending_receipts")),
        incumbent_qty=_as_int(payload.get("incumbent_qty", 0), field_name="incumbent_qty"),
        case_pack=_as_int(payload.get("case_pack", 1), field_name="case_pack"),
        moq=_as_int(payload.get("moq", 0), field_name="moq"),
        max_qty=_as_opt_int(payload.get("max_qty"), field_name="max_qty"),
        shelf_life_days=_as_int(payload.get("shelf_life_days", 1), field_name="shelf_life_days"),
        receipt_age_days=_as_int(payload.get("receipt_age_days", 0), field_name="receipt_age_days"),
        lead_time_days=_as_int(payload.get("lead_time_days", 0), field_name="lead_time_days"),
        cutoff_open=bool(payload.get("cutoff_open", True)),
        open_slots_available=_as_int(
            payload.get("open_slots_available", 1), field_name="open_slots_available"
        ),
        cost_overage=_as_float(payload.get("cost_overage"), field_name="cost_overage", default=1.0),
        cost_underage=_as_float(
            payload.get("cost_underage"), field_name="cost_underage", default=4.0
        ),
        cost_holding_per_day=_as_float(
            payload.get("cost_holding_per_day"), field_name="cost_holding_per_day", default=0.0
        ),
        fixed_order_cost=_as_float(
            payload.get("fixed_order_cost"), field_name="fixed_order_cost", default=0.0
        ),
        cvar_alpha=_as_float(payload.get("cvar_alpha"), field_name="cvar_alpha", default=0.95),
        cvar_weight=_as_float(payload.get("cvar_weight"), field_name="cvar_weight", default=0.0),
        expected_daily_demand=_as_float(
            payload.get("expected_daily_demand"), field_name="expected_daily_demand", default=0.0
        ),
        zero_sales_demand_accum=_as_float(
            payload.get("zero_sales_demand_accum"),
            field_name="zero_sales_demand_accum",
            default=0.0,
        ),
        cap_staleness_days=_as_int(
            payload.get("cap_staleness_days", 0), field_name="cap_staleness_days"
        ),
        aisle_group=str(payload.get("aisle_group", "default")),
        stale_ttl_hours=_as_float(
            payload.get("stale_ttl_hours"), field_name="stale_ttl_hours", default=24.0
        ),
        last_event_age_hours=last_event_age_hours,
        data_quality_ok=data_quality_ok,
        data_quality_reasons=tuple(sorted(set(reasons))),
        source_schema=source_schema,
        declared_x_max=declared_x_max,
        x_max_source=x_max_source,
        t_so_fraction=_as_opt_float(payload.get("t_so_fraction"), field_name="t_so_fraction"),
        clearance_flag=bool(payload.get("clearance_flag", False)),
        censoring_cap=_as_opt_int(payload.get("censoring_cap"), field_name="censoring_cap"),
        intentional_zero_incumbent=bool(payload.get("intentional_zero_incumbent", False)),
        expired_to_zero=expired_to_zero or bool(payload.get("expired_to_zero", False)),
        batch_lots=batch_lots,
        conservation_ok=conservation_ok,
        use_by_mutation_detected=use_by_mutation_detected,
        item_name=str(payload.get("item_name", payload.get("sku_id", ""))),
        supplier_name=str(payload.get("supplier_name", "")),
        notes=extra_notes,
    )


def from_square_events(
    payload: Mapping[str, Any],
    *,
    as_of: str | datetime,
) -> AsOfSnapshot:
    """Adapt Square-style ``PHYSICAL_COUNT`` + ``ADJUSTMENT`` logs into an ``AsOfSnapshot``."""
    validate_finite_tree(dict(payload))
    as_of_dt = parse_rfc3339(as_of, field_name="as_of")
    raw_events = payload.get("events", payload.get("changes", []))
    if not isinstance(raw_events, list):
        raise ValueError("Square payload 'events'/'changes' must be a list")

    reasons: list[str] = []
    data_quality_ok = bool(payload.get("data_quality_ok", True))
    parsed_events: list[AsOfEvent] = []
    for idx, entry in enumerate(raw_events):
        if not isinstance(entry, Mapping):
            raise ValueError(f"Square event[{idx}] must be a mapping")
        ev, err = _extract_square_event(entry, idx)
        if err is not None:
            reasons.append(err)
            data_quality_ok = False
        elif ev is not None:
            parsed_events.append(ev)

    initial_oh = _as_int(payload.get("initial_on_hand", 0), field_name="initial_on_hand")
    replayed = replay_bitemporal_events(
        parsed_events,
        as_of=as_of_dt,
        initial_on_hand=initial_oh,
        strict_use_by=False,
    )
    reasons.extend(replayed["reason_codes"])
    if not replayed["conservation_ok"] or replayed["use_by_mutation_detected"]:
        data_quality_ok = False

    shelf_days = _as_int(payload.get("shelf_life_days", 1), field_name="shelf_life_days")
    lots, age_vec, expired_any = _build_age_vector_from_batches(
        replayed["batches"], as_of_dt=as_of_dt, shelf_life_days=shelf_days
    )
    last_age = _as_float(
        payload.get("last_event_age_hours", replayed["last_event_age_hours"]),
        field_name="last_event_age_hours",
        default=float(replayed["last_event_age_hours"]),
    )
    note = (
        f"square_replay: applied={len(replayed['applied_events'])} "
        f"ignored_future={replayed['ignored_future_count']}"
    )
    return _snapshot_from_common_fields(
        payload,
        as_of_dt=as_of_dt,
        on_hand=int(replayed["on_hand"]),
        source_schema="square",
        batch_lots=lots,
        opening_age_vector=age_vec,
        data_quality_ok=data_quality_ok,
        reasons=reasons,
        last_event_age_hours=last_age,
        conservation_ok=bool(replayed["conservation_ok"]),
        use_by_mutation_detected=bool(replayed["use_by_mutation_detected"]),
        expired_to_zero=expired_any and int(replayed["on_hand"]) == 0,
        extra_notes=(note,),
    )


def from_erpnext_batch_export(
    payload: Mapping[str, Any],
    *,
    as_of: str | datetime,
) -> AsOfSnapshot:
    """Adapt ERPNext-style batch/stock-ledger exports, flagging backdated conflicts honestly."""
    validate_finite_tree(dict(payload))
    as_of_dt = parse_rfc3339(as_of, field_name="as_of")
    records = payload.get("batches", payload.get("records", payload.get("ledger_entries", [])))
    if not isinstance(records, list):
        raise ValueError("ERPNext payload 'records'/'batches' must be a list")

    reasons: list[str] = []
    data_quality_ok = bool(payload.get("data_quality_ok", True))
    events: list[AsOfEvent] = []
    known_batch_records: list[tuple[str, datetime, datetime, str, str | None]] = []

    for idx, entry in enumerate(records):
        if not isinstance(entry, Mapping):
            raise ValueError(f"ERPNext record[{idx}] must be a mapping")
        batch_id = str(entry.get("batch_id", f"batch-{idx}"))
        posting_raw = entry.get("posting_date", entry.get("occurred_at"))
        avail_raw = entry.get("available_at", entry.get("modified", entry.get("creation")))
        if posting_raw is None:
            reasons.append("MISSING_POSTING_DATE")
            data_quality_ok = False
            continue
        if avail_raw is None:
            reasons.append("MISSING_AVAILABLE_AT_WATERMARK")
            data_quality_ok = False
            continue
        posting_text = str(posting_raw).strip()
        if "T" not in posting_text and " " not in posting_text:
            posting_text = f"{posting_text}T00:00:00Z"
        avail_text = str(avail_raw).strip()
        if "T" not in avail_text and " " not in avail_text:
            avail_text = f"{avail_text}T00:00:00Z"

        occ_dt = parse_rfc3339(posting_text, field_name="erpnext.posting_date")
        avail_dt = parse_rfc3339(avail_text, field_name="erpnext.available_at")
        expiry_str = _normalize_use_by(entry.get("expiry_date", entry.get("use_by")))
        voucher_raw = str(entry.get("voucher_type", entry.get("event_type", "RECEIPT"))).lower()
        qty = _as_int(
            entry.get("actual_qty", entry.get("qty", entry.get("qty_or_delta", 0))),
            field_name="erpnext.actual_qty",
        )

        if "reconcil" in voucher_raw or voucher_raw == "physical_count":
            ev_type = (
                EventType.RECONCILIATION
                if entry.get("qty_delta") is not None
                else EventType.PHYSICAL_COUNT
            )
            if ev_type == EventType.RECONCILIATION:
                qty = _as_int(entry["qty_delta"], field_name="erpnext.qty_delta")
        elif "sale" in voucher_raw or "delivery" in voucher_raw:
            ev_type = EventType.SALE
        elif "expir" in voucher_raw or "scrap" in voucher_raw:
            ev_type = EventType.EXPIRY
        elif "adjust" in voucher_raw:
            ev_type = EventType.DELTA_ADJUSTMENT
        else:
            ev_type = EventType.RECEIPT

        if avail_dt <= as_of_dt:
            known_batch_records.append((batch_id, occ_dt, avail_dt, voucher_raw, expiry_str))

        events.append(
            AsOfEvent(
                event_id=str(entry.get("event_id", entry.get("name", f"erp-{idx}"))),
                event_seq=_as_int(entry.get("event_seq", idx), field_name="erpnext.event_seq"),
                occurred_at=occ_dt,
                available_at=avail_dt,
                event_type=ev_type,
                qty_or_delta=qty,
                batch_id=batch_id,
                use_by=expiry_str,
                sku_id=str(entry.get("item_code", payload.get("sku_id", ""))),
                store_id=str(entry.get("warehouse", payload.get("store_id", ""))),
                source="erpnext",
                note=str(entry.get("voucher_type", "")),
            )
        )

    # Detect backdated reconciliation conflicts among known entries on the same batch_id.
    by_batch: dict[str, list[tuple[datetime, datetime, str, str | None]]] = {}
    for batch_id, occ_dt, avail_dt, voucher_raw, expiry_str in known_batch_records:
        by_batch.setdefault(batch_id, []).append((occ_dt, avail_dt, voucher_raw, expiry_str))

    for rows in by_batch.values():
        expiry_vals = {r[3] for r in rows if r[3] is not None}
        if len(expiry_vals) > 1:
            reasons.append("ERPNEXT_BACKDATED_BATCH_CONFLICT")
            reasons.append("USE_BY_MUTATION_FORBIDDEN")
            data_quality_ok = False
        recons = [r for r in rows if "reconcil" in r[2] or r[2] == "physical_count"]
        for r_occ, r_avail, _, _ in recons:
            for o_occ, o_avail, _, _ in rows:
                if o_occ > r_occ and o_avail < r_avail:
                    reasons.append("ERPNEXT_BACKDATED_BATCH_CONFLICT")
                    data_quality_ok = False
                    break

    initial_oh = _as_int(payload.get("initial_on_hand", 0), field_name="initial_on_hand")
    replayed = replay_bitemporal_events(
        events,
        as_of=as_of_dt,
        initial_on_hand=initial_oh,
        strict_use_by=False,
    )
    reasons.extend(replayed["reason_codes"])
    if not replayed["conservation_ok"] or replayed["use_by_mutation_detected"]:
        data_quality_ok = False

    shelf_days = _as_int(payload.get("shelf_life_days", 1), field_name="shelf_life_days")
    lots, age_vec, expired_any = _build_age_vector_from_batches(
        replayed["batches"], as_of_dt=as_of_dt, shelf_life_days=shelf_days
    )
    last_age = _as_float(
        payload.get("last_event_age_hours", replayed["last_event_age_hours"]),
        field_name="last_event_age_hours",
        default=float(replayed["last_event_age_hours"]),
    )
    note = (
        f"erpnext_replay: applied={len(replayed['applied_events'])} "
        f"ignored_future={replayed['ignored_future_count']}"
    )
    return _snapshot_from_common_fields(
        payload,
        as_of_dt=as_of_dt,
        on_hand=int(replayed["on_hand"]),
        source_schema="erpnext",
        batch_lots=lots,
        opening_age_vector=age_vec,
        data_quality_ok=data_quality_ok,
        reasons=reasons,
        last_event_age_hours=last_age,
        conservation_ok=bool(replayed["conservation_ok"]),
        use_by_mutation_detected=bool(replayed["use_by_mutation_detected"]),
        expired_to_zero=expired_any and int(replayed["on_hand"]) == 0,
        extra_notes=(note,),
    )


def _parse_pmf(raw: Any) -> tuple[tuple[int, float], ...]:
    if isinstance(raw, Mapping):
        items = [( _as_int(k, field_name="pmf.demand"), _as_float(v, field_name="pmf.prob"))
                 for k, v in raw.items()]
        items.sort(key=lambda pair: pair[0])
        return tuple(items)
    if isinstance(raw, list):
        out: list[tuple[int, float]] = []
        for entry in raw:
            if isinstance(entry, Mapping):
                out.append(
                    (
                        _as_int(entry["demand"], field_name="pmf.demand"),
                        _as_float(entry["prob"], field_name="pmf.prob"),
                    )
                )
            elif isinstance(entry, (list, tuple)) and len(entry) == 2:
                out.append(
                    (
                        _as_int(entry[0], field_name="pmf.demand"),
                        _as_float(entry[1], field_name="pmf.prob"),
                    )
                )
            else:
                raise ValueError(f"Invalid PMF entry: {entry!r}")
        return tuple(out)
    raise ValueError(f"Invalid demand_pmf specification: {raw!r}")


def _parse_world_dict(raw: Mapping[str, Any], idx: int) -> ModelWorld:
    factor_tag = str(raw.get("factor_tag", "id"))
    if "demand_pmf" in raw:
        pmf = _parse_pmf(raw["demand_pmf"])
    elif "demand" in raw:
        pmf = ((_as_int(raw["demand"], field_name="world.demand"), 1.0),)
    else:
        raise ValueError(f"world[{idx}] requires 'demand_pmf' or 'demand'")
    age_override = raw.get("opening_age_vector_override")
    return ModelWorld(
        world_id=str(raw.get("world_id", f"W{idx}")),
        factor_tag=factor_tag,
        demand_pmf=pmf,
        prob=_as_float(raw.get("prob"), field_name="world.prob", default=1.0),
        weight_multiplier=_as_float(
            raw.get("weight_multiplier"), field_name="world.weight_multiplier", default=1.0
        ),
        cost_overage=_as_opt_float(raw.get("cost_overage"), field_name="world.cost_overage"),
        cost_underage=_as_opt_float(raw.get("cost_underage"), field_name="world.cost_underage"),
        cost_holding_per_day=_as_opt_float(
            raw.get("cost_holding_per_day"), field_name="world.cost_holding_per_day"
        ),
        fixed_order_cost=_as_opt_float(
            raw.get("fixed_order_cost"), field_name="world.fixed_order_cost"
        ),
        on_hand_override=_as_opt_int(
            raw.get("on_hand_override"), field_name="world.on_hand_override"
        ),
        opening_age_vector_override=(
            None if age_override is None else tuple(int(x) for x in age_override)
        ),
        pending_receipts_override=(
            None
            if raw.get("pending_receipts_override") is None
            else _parse_pending_receipts(raw.get("pending_receipts_override"))
        ),
        shelf_life_days_override=_as_opt_int(
            raw.get("shelf_life_days_override"), field_name="world.shelf_life_days_override"
        ),
        stockout_flag_valid=(
            None
            if raw.get("stockout_flag_valid") is None
            else bool(raw.get("stockout_flag_valid"))
        ),
        promo_active=(
            None if raw.get("promo_active") is None else bool(raw.get("promo_active"))
        ),
        description=str(raw.get("description", "")),
    )


def _build_factorized_worlds(
    spec: Mapping[str, Any],
    snapshot: AsOfSnapshot,
) -> ModelWorldSet:
    """Build a bounded factorized ``ModelWorldSet`` across declared uncertainty factors."""
    declared_x_max = snapshot.declared_x_max
    x_max_source = snapshot.x_max_source
    if declared_x_max is None:
        return ModelWorldSet(
            worlds=(),
            declared_x_max=None,
            x_max_source=x_max_source,
            is_bounded=False,
        )

    base_d = max(0, min(declared_x_max, round(max(0.0, snapshot.expected_daily_demand))))
    low_d = max(0, min(declared_x_max, _as_int(spec.get("x_min", base_d), field_name="x_min")))
    high_d = max(
        low_d, min(declared_x_max, _as_int(spec.get("x_max", declared_x_max), field_name="x_max"))
    )
    factors = [str(f) for f in spec.get("factors", ("stat", "id"))]
    for tag in factors:
        if tag not in FACTOR_TAGS:
            raise ValueError(f"Unsupported factor tag in world_spec: {tag!r}")

    worlds: list[ModelWorld] = []
    if "stat" in factors:
        low_stat = max(0, low_d - 1)
        high_stat = min(declared_x_max, high_d)
        worlds.append(
            ModelWorld(
                world_id="stat_low",
                factor_tag="stat",
                demand_pmf=((low_stat, 1.0),),
                prob=1.0,
                description="Lower statistical demand realization bounded by declared_x_max",
            )
        )
        worlds.append(
            ModelWorld(
                world_id="stat_high",
                factor_tag="stat",
                demand_pmf=((high_stat, 1.0),),
                prob=1.0,
                description="Upper statistical demand realization bounded by declared_x_max",
            )
        )
    if "id" in factors:
        worlds.append(
            ModelWorld(
                world_id="id_lower",
                factor_tag="id",
                demand_pmf=((low_d, 1.0),),
                prob=1.0,
                description="Partial-ID lower censoring bound",
            )
        )
        worlds.append(
            ModelWorld(
                world_id="id_upper",
                factor_tag="id",
                demand_pmf=((high_d, 1.0),),
                prob=1.0,
                description="Partial-ID upper censoring bound capped at declared_x_max",
            )
        )
    if "age" in factors and snapshot.on_hand > 0 and snapshot.shelf_life_days > 1:
        horizon = snapshot.shelf_life_days
        oldest_vec = (snapshot.on_hand,) + (0,) * (horizon - 1)
        freshest_vec = (0,) * (horizon - 1) + (snapshot.on_hand,)
        worlds.append(
            ModelWorld(
                world_id="age_oldest",
                factor_tag="age",
                demand_pmf=((base_d, 1.0),),
                prob=1.0,
                opening_age_vector_override=oldest_vec,
                description="Conservative age split: all opening stock expires in 1 day",
            )
        )
        worlds.append(
            ModelWorld(
                world_id="age_freshest",
                factor_tag="age",
                demand_pmf=((base_d, 1.0),),
                prob=1.0,
                opening_age_vector_override=freshest_vec,
                description="Optimistic age split: all opening stock has full shelf life",
            )
        )
    if "ira" in factors and snapshot.on_hand > 0:
        phantom_drop = _as_int(
            spec.get("ira_error_units", snapshot.on_hand), field_name="ira_error_units"
        )
        worlds.append(
            ModelWorld(
                world_id="ira_book",
                factor_tag="ira",
                demand_pmf=((base_d, 1.0),),
                prob=1.0,
                on_hand_override=snapshot.on_hand,
                description="Book on-hand matches physical shelf stock",
            )
        )
        worlds.append(
            ModelWorld(
                world_id="ira_phantom",
                factor_tag="ira",
                demand_pmf=((base_d, 1.0),),
                prob=1.0,
                on_hand_override=max(0, snapshot.on_hand - max(0, phantom_drop)),
                description="Phantom stock scenario: missing physical units on shelf",
            )
        )
    if "so_flag" in factors:
        worlds.append(
            ModelWorld(
                world_id="so_flag_true",
                factor_tag="so_flag",
                demand_pmf=((high_d, 1.0),),
                prob=1.0,
                stockout_flag_valid=True,
                description="Stockout flag reflects genuine censoring",
            )
        )
        worlds.append(
            ModelWorld(
                world_id="so_flag_false",
                factor_tag="so_flag",
                demand_pmf=((low_d, 1.0),),
                prob=1.0,
                stockout_flag_valid=False,
                description="Stockout flag is a false alarm; demand stayed at observed lower bound",
            )
        )
    if "yield" in factors and snapshot.pending_receipts:
        worlds.append(
            ModelWorld(
                world_id="yield_full",
                factor_tag="yield",
                demand_pmf=((base_d, 1.0),),
                prob=1.0,
                pending_receipts_override=snapshot.pending_receipts,
                description="Pending supplier dispatch arrives in full",
            )
        )
        short_ratio = max(0.0, min(1.0, _as_float(spec.get("yield_short_ratio"), field_name="r")))
        short_receipts = tuple(
            (due, int(math.floor(qty * short_ratio))) for due, qty in snapshot.pending_receipts
        )
        worlds.append(
            ModelWorld(
                world_id="yield_short",
                factor_tag="yield",
                demand_pmf=((base_d, 1.0),),
                prob=1.0,
                pending_receipts_override=short_receipts,
                description="Short-shipment / partial yield on pending supplier dispatch",
            )
        )

    norm_prob = 1.0 / len(worlds) if worlds else 0.0
    normalized = tuple(
        ModelWorld(
            world_id=w.world_id,
            factor_tag=w.factor_tag,
            demand_pmf=w.demand_pmf,
            prob=norm_prob,
            weight_multiplier=w.weight_multiplier,
            on_hand_override=w.on_hand_override,
            opening_age_vector_override=w.opening_age_vector_override,
            pending_receipts_override=w.pending_receipts_override,
            stockout_flag_valid=w.stockout_flag_valid,
            description=w.description,
        )
        for w in worlds
    )
    return ModelWorldSet(
        worlds=normalized,
        declared_x_max=declared_x_max,
        x_max_source=x_max_source,
        is_bounded=True,
        horizon_cycles=_as_int(spec.get("horizon_cycles", 1), field_name="horizon_cycles"),
        notes=("factorized_from_world_spec",),
    )


def load_snapshot_json(
    path_or_dict: str | Path | Mapping[str, Any],
    *,
    as_of: str | datetime | None = None,
    allow_data_blocked: bool = False,
) -> tuple[AsOfSnapshot, ModelWorldSet]:
    """Load and strictly validate a canonical snapshot + ``ModelWorldSet`` JSON input.

    Always rejects ``NaN`` / ``Infinity`` / ``-Infinity``. Unless ``allow_data_blocked=True``,
    also raises ``ValueError`` on negative on-hand or missing ``declared_x_max`` /
    ``x_max_source``.
    """
    if isinstance(path_or_dict, (str, Path)):
        text = Path(path_or_dict).read_text(encoding="utf-8")
        doc = json.loads(text, parse_constant=reject_nonfinite_json_constant)
        if not isinstance(doc, dict):
            raise ValueError("Snapshot JSON root must be an object")
    else:
        doc = dict(path_or_dict)
        validate_finite_tree(doc)

    snap_raw = doc.get("snapshot", doc)
    if not isinstance(snap_raw, Mapping):
        raise ValueError("'snapshot' section must be an object")

    effective_as_of = as_of if as_of is not None else snap_raw.get("as_of")
    if effective_as_of is None:
        raise ValueError("Missing 'as_of' RFC3339 timestamp")
    as_of_dt = parse_rfc3339(effective_as_of, field_name="as_of")

    on_hand = _as_int(snap_raw.get("on_hand", 0), field_name="on_hand")
    declared_x_max = _as_opt_int(snap_raw.get("declared_x_max"), field_name="declared_x_max")
    x_max_source = _normalize_use_by(snap_raw.get("x_max_source"))

    reasons: list[str] = [str(r) for r in snap_raw.get("data_quality_reasons", ())]
    data_quality_ok = bool(snap_raw.get("data_quality_ok", True))

    if on_hand < 0:
        if not allow_data_blocked:
            raise ValueError(f"Negative on_hand forbidden: {on_hand}")
        reasons.append("NEGATIVE_ON_HAND")
        data_quality_ok = False
    if declared_x_max is None or declared_x_max < 0:
        if not allow_data_blocked:
            raise ValueError("Missing or negative declared_x_max")
        reasons.append("MISSING_DECLARED_X_MAX")
        data_quality_ok = False
    if x_max_source is None:
        if not allow_data_blocked:
            raise ValueError("Missing x_max_source")
        reasons.append("MISSING_X_MAX_SOURCE")
        data_quality_ok = False

    case_pack = _as_int(snap_raw.get("case_pack", 1), field_name="case_pack")
    moq = _as_int(snap_raw.get("moq", 0), field_name="moq")
    shelf_life_days = _as_int(snap_raw.get("shelf_life_days", 1), field_name="shelf_life_days")
    if case_pack < 1:
        if not allow_data_blocked:
            raise ValueError(f"case_pack must be >= 1, got {case_pack}")
        reasons.append("INVALID_CASE_PACK")
        data_quality_ok = False
    if moq < 0:
        if not allow_data_blocked:
            raise ValueError(f"moq must be >= 0, got {moq}")
        reasons.append("INVALID_MOQ")
        data_quality_ok = False
    if shelf_life_days < 1:
        if not allow_data_blocked:
            raise ValueError(f"shelf_life_days must be >= 1, got {shelf_life_days}")
        reasons.append("INVALID_SHELF_LIFE_DAYS")
        data_quality_ok = False

    opening_age_raw = snap_raw.get("opening_age_vector", ())
    opening_age_vector = tuple(_as_int(v, field_name="opening_age_vector") for v in opening_age_raw)
    snapshot = AsOfSnapshot(
        sku_id=str(snap_raw.get("sku_id", "unknown-sku")),
        store_id=str(snap_raw.get("store_id", "unknown-store")),
        as_of=_iso_utc(as_of_dt),
        on_hand=on_hand,
        opening_age_vector=opening_age_vector,
        pending_receipts=_parse_pending_receipts(snap_raw.get("pending_receipts")),
        incumbent_qty=_as_int(snap_raw.get("incumbent_qty", 0), field_name="incumbent_qty"),
        case_pack=case_pack,
        moq=moq,
        max_qty=_as_opt_int(snap_raw.get("max_qty"), field_name="max_qty"),
        shelf_life_days=shelf_life_days,
        receipt_age_days=_as_int(
            snap_raw.get("receipt_age_days", 0), field_name="receipt_age_days"
        ),
        lead_time_days=_as_int(snap_raw.get("lead_time_days", 0), field_name="lead_time_days"),
        cutoff_open=bool(snap_raw.get("cutoff_open", True)),
        open_slots_available=_as_int(
            snap_raw.get("open_slots_available", 1), field_name="open_slots_available"
        ),
        cost_overage=_as_float(
            snap_raw.get("cost_overage"), field_name="cost_overage", default=1.0
        ),
        cost_underage=_as_float(
            snap_raw.get("cost_underage"), field_name="cost_underage", default=4.0
        ),
        cost_holding_per_day=_as_float(
            snap_raw.get("cost_holding_per_day"), field_name="cost_holding_per_day", default=0.0
        ),
        fixed_order_cost=_as_float(
            snap_raw.get("fixed_order_cost"), field_name="fixed_order_cost", default=0.0
        ),
        cvar_alpha=_as_float(snap_raw.get("cvar_alpha"), field_name="cvar_alpha", default=0.95),
        cvar_weight=_as_float(snap_raw.get("cvar_weight"), field_name="cvar_weight", default=0.0),
        expected_daily_demand=_as_float(
            snap_raw.get("expected_daily_demand"),
            field_name="expected_daily_demand",
            default=0.0,
        ),
        zero_sales_demand_accum=_as_float(
            snap_raw.get("zero_sales_demand_accum"),
            field_name="zero_sales_demand_accum",
            default=0.0,
        ),
        cap_staleness_days=_as_int(
            snap_raw.get("cap_staleness_days", 0), field_name="cap_staleness_days"
        ),
        aisle_group=str(snap_raw.get("aisle_group", "default")),
        stale_ttl_hours=_as_float(
            snap_raw.get("stale_ttl_hours"), field_name="stale_ttl_hours", default=24.0
        ),
        last_event_age_hours=_as_float(
            snap_raw.get("last_event_age_hours"), field_name="last_event_age_hours", default=0.0
        ),
        data_quality_ok=data_quality_ok,
        data_quality_reasons=tuple(sorted(set(reasons))),
        source_schema=str(snap_raw.get("source_schema", "canonical")),
        declared_x_max=declared_x_max,
        x_max_source=x_max_source,
        t_so_fraction=_as_opt_float(snap_raw.get("t_so_fraction"), field_name="t_so_fraction"),
        clearance_flag=bool(snap_raw.get("clearance_flag", False)),
        censoring_cap=_as_opt_int(snap_raw.get("censoring_cap"), field_name="censoring_cap"),
        intentional_zero_incumbent=bool(snap_raw.get("intentional_zero_incumbent", False)),
        expired_to_zero=bool(snap_raw.get("expired_to_zero", False)),
        batch_lots=_parse_batch_lots(snap_raw.get("batch_lots")),
        conservation_ok=bool(snap_raw.get("conservation_ok", True)),
        use_by_mutation_detected=bool(snap_raw.get("use_by_mutation_detected", False)),
        item_name=str(snap_raw.get("item_name", snap_raw.get("sku_id", ""))),
        supplier_name=str(snap_raw.get("supplier_name", "")),
        notes=tuple(str(n) for n in snap_raw.get("notes", ())),
    )

    if "worlds" in doc:
        worlds_raw = doc["worlds"]
        if not isinstance(worlds_raw, list):
            raise ValueError("'worlds' must be a list")
        worlds = tuple(
            _parse_world_dict(entry, idx) for idx, entry in enumerate(worlds_raw)
        )
        world_set = ModelWorldSet(
            worlds=worlds,
            declared_x_max=_as_opt_int(
                doc.get("declared_x_max", declared_x_max), field_name="declared_x_max"
            ),
            x_max_source=_normalize_use_by(doc.get("x_max_source", x_max_source)),
            is_bounded=bool(doc.get("is_bounded", True)),
            horizon_cycles=_as_int(doc.get("horizon_cycles", 1), field_name="horizon_cycles"),
            notes=tuple(str(n) for n in doc.get("world_notes", ())),
        )
    elif "world_spec" in doc:
        spec = doc["world_spec"]
        if not isinstance(spec, Mapping):
            raise ValueError("'world_spec' must be an object")
        world_set = _build_factorized_worlds(spec, snapshot)
    else:
        world_set = ModelWorldSet(
            worlds=(),
            declared_x_max=declared_x_max,
            x_max_source=x_max_source,
            is_bounded=True,
        )

    return snapshot, world_set
