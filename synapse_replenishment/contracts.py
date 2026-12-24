"""Bitemporal contracts and canonical replay hashing for Replenishment v2 decisions.

All decision outputs are advisory-only and strictly deterministic. Existing ``use_by`` expiry
dates are immutable food-safety floors (EU Reg 1169/2011 Art. 24, FSSAI, FDA).
"""

from __future__ import annotations

import dataclasses
import json
import math
import tempfile
from datetime import UTC, datetime
from enum import Enum, StrEnum
from pathlib import Path
from typing import Any, Final

from synapse_kernel.release.integrity import canonical_sha256

__all__ = [
    "DEFAULT_POLICY_VERSION",
    "FACTOR_TAGS",
    "OVERRIDE_REASON_CODES",
    "SCHEMA_VERSION",
    "AsOfEvent",
    "AsOfSnapshot",
    "BatchLot",
    "ConstraintLever",
    "DecisionRecord",
    "DecisionStatus",
    "EventType",
    "FactorRegretShare",
    "ModelWorld",
    "ModelWorldSet",
    "OverrideReasonCode",
    "OverrideRecord",
    "ReviewDisposition",
    "VOIResult",
    "canonical_json_bytes",
    "canonical_json_text",
    "compute_record_replay_hash",
    "compute_replay_hash",
    "decision_record_from_dict",
    "decision_record_to_dict",
    "ensure_utc_datetime",
    "parse_rfc3339",
    "reject_nonfinite_json_constant",
    "to_jsonable",
    "validate_finite_tree",
]

SCHEMA_VERSION: Final[str] = "v3"
DEFAULT_POLICY_VERSION: Final[str] = "synapse.replenishment.decide.v3"
FACTOR_TAGS: Final[frozenset[str]] = frozenset({"stat", "id", "age", "ira", "so_flag", "yield"})


class DecisionStatus(StrEnum):
    """Strictly mutually exclusive primary decision states."""

    DATA_BLOCKED = "DATA_BLOCKED"
    INFEASIBLE_INCUMBENT = "INFEASIBLE_INCUMBENT"
    SUPPORTED_PROPOSAL = "SUPPORTED_PROPOSAL"
    NO_CHANGE_CONFIRMED = "NO_CHANGE_CONFIRMED"
    AMBIGUOUS_REVIEW = "AMBIGUOUS_REVIEW"


class ReviewDisposition(StrEnum):
    """Operational review routing disposition."""

    NOT_APPLICABLE = "NOT_APPLICABLE"
    SAFETY_ESCALATE = "SAFETY_ESCALATE"
    FLAG_HIGH_EVSI = "FLAG_HIGH_EVSI"
    AUTO_SAFE_DEFER = "AUTO_SAFE_DEFER"


class EventType(StrEnum):
    """Canonical inventory event types for bitemporal replay."""

    PHYSICAL_COUNT = "PHYSICAL_COUNT"
    DELTA_ADJUSTMENT = "DELTA_ADJUSTMENT"
    RECEIPT = "RECEIPT"
    SALE = "SALE"
    EXPIRY = "EXPIRY"
    RECONCILIATION = "RECONCILIATION"


class OverrideReasonCode(StrEnum):
    """Mandatory Solvoyo UAR-style human override reason-code taxonomy."""

    SUPPLIER_NOTICE = "SUPPLIER_NOTICE"
    LOCAL_PROMO = "LOCAL_PROMO"
    SHELF_CHECK = "SHELF_CHECK"
    LABOR_SMOOTHING = "LABOR_SMOOTHING"
    WEATHER_EVENT = "WEATHER_EVENT"
    QUALITY_ISSUE = "QUALITY_ISSUE"
    OTHER = "OTHER"


OVERRIDE_REASON_CODES: Final[tuple[str, ...]] = tuple(code.value for code in OverrideReasonCode)


def reject_nonfinite_json_constant(token: str) -> Any:
    """``json.loads(..., parse_constant=...)`` callback forbidding NaN/Infinity."""
    raise ValueError(f"Non-finite JSON constant forbidden: {token!r}")


def ensure_utc_datetime(value: datetime, *, field_name: str = "timestamp") -> datetime:
    """Require a timezone-aware ``datetime`` and normalize it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware (RFC3339 with offset or Z)")
    return value.astimezone(UTC)


def parse_rfc3339(value: str | datetime, *, field_name: str = "timestamp") -> datetime:
    """Parse an RFC3339 timestamp string (or aware datetime) into UTC."""
    if isinstance(value, datetime):
        return ensure_utc_datetime(value, field_name=field_name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty RFC3339 string")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    return ensure_utc_datetime(parsed, field_name=field_name)


def validate_finite_tree(value: Any, *, path: str = "$") -> None:
    """Recursively reject NaN/Infinity floats inside nested Python containers."""
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite float at {path}: {value!r}")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            validate_finite_tree(item, path=f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for idx, item in enumerate(value):
            validate_finite_tree(item, path=f"{path}[{idx}]")
        return


def to_jsonable(value: Any) -> Any:
    """Convert dataclasses, Enums, and datetimes into canonical JSON-safe primitives."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return ensure_utc_datetime(value).isoformat().replace("+00:00", "Z")
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: to_jsonable(getattr(value, field.name))
            for field in dataclasses.fields(value)
        }
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"Cannot serialize non-finite float: {value!r}")
    return value


def canonical_json_text(payload: Any) -> str:
    """Serialize payload as canonical sorted compact LF JSON (strictly finite)."""
    jsonable = to_jsonable(payload)
    validate_finite_tree(jsonable)
    return json.dumps(jsonable, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"


def canonical_json_bytes(payload: Any) -> bytes:
    """Encode payload as canonical UTF-8 LF JSON bytes."""
    return canonical_json_text(payload).encode("utf-8")


def compute_replay_hash(payload: Any) -> str:
    """Compute canonical SHA-256 via ``synapse_kernel.release.integrity.canonical_sha256``.

    Accepts a ``Path`` directly or any JSON-serializable payload / dataclass.
    """
    if isinstance(payload, Path):
        return canonical_sha256(payload)
    data = canonical_json_bytes(payload)
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir) / "canonical.json"
        tmp_path.write_bytes(data)
        return canonical_sha256(tmp_path)


@dataclasses.dataclass(frozen=True)
class AsOfEvent:
    """Immutable bitemporal inventory event separating ``occurred_at`` from ``available_at``."""

    event_id: str
    occurred_at: datetime
    available_at: datetime
    event_type: EventType
    qty_or_delta: int
    event_seq: int = 0
    batch_id: str | None = None
    use_by: str | None = None
    sku_id: str = ""
    store_id: str = ""
    source: str = "canonical"
    note: str = ""

    def __post_init__(self) -> None:
        if not self.event_id or not self.event_id.strip():
            raise ValueError("event_id must be non-empty")
        occ = ensure_utc_datetime(self.occurred_at, field_name="occurred_at")
        avail = ensure_utc_datetime(self.available_at, field_name="available_at")
        object.__setattr__(self, "occurred_at", occ)
        object.__setattr__(self, "available_at", avail)
        if not isinstance(self.event_type, EventType):
            object.__setattr__(self, "event_type", EventType(str(self.event_type)))
        if isinstance(self.qty_or_delta, bool) or not isinstance(self.qty_or_delta, int):
            raise ValueError(f"qty_or_delta must be an int, got {self.qty_or_delta!r}")
        if isinstance(self.event_seq, bool) or not isinstance(self.event_seq, int):
            raise ValueError(f"event_seq must be an int, got {self.event_seq!r}")
        if self.use_by is not None:
            normalized = self.use_by.strip()
            if not normalized:
                raise ValueError("use_by cannot be blank string; pass None instead")
            object.__setattr__(self, "use_by", normalized)


@dataclasses.dataclass(frozen=True)
class BatchLot:
    """Immutable lot record; ``use_by`` expiry dates must never be altered or extended."""

    batch_id: str
    qty: int
    remaining_life_days: int
    use_by: str | None = None
    receipt_date: str | None = None


@dataclasses.dataclass(frozen=True)
class AsOfSnapshot:
    """Point-in-time advisory input snapshot for one SKU-store decision."""

    sku_id: str
    store_id: str
    as_of: str
    on_hand: int
    opening_age_vector: tuple[int, ...] = ()
    pending_receipts: tuple[tuple[int, int], ...] = ()
    incumbent_qty: int = 0
    case_pack: int = 1
    moq: int = 0
    max_qty: int | None = None
    shelf_life_days: int = 1
    receipt_age_days: int = 0
    lead_time_days: int = 0
    cutoff_open: bool = True
    open_slots_available: int = 1
    cost_overage: float = 1.0
    cost_underage: float = 4.0
    cost_holding_per_day: float = 0.0
    fixed_order_cost: float = 0.0
    cvar_alpha: float = 0.95
    cvar_weight: float = 0.0
    expected_daily_demand: float = 0.0
    zero_sales_demand_accum: float = 0.0
    cap_staleness_days: int = 0
    aisle_group: str = "default"
    stale_ttl_hours: float = 24.0
    last_event_age_hours: float = 0.0
    data_quality_ok: bool = True
    data_quality_reasons: tuple[str, ...] = ()
    source_schema: str = "canonical"
    declared_x_max: int | None = None
    x_max_source: str | None = None
    t_so_fraction: float | None = None
    clearance_flag: bool = False
    censoring_cap: int | None = None
    intentional_zero_incumbent: bool = False
    expired_to_zero: bool = False
    batch_lots: tuple[BatchLot, ...] = ()
    conservation_ok: bool = True
    use_by_mutation_detected: bool = False
    item_name: str = ""
    supplier_name: str = ""
    notes: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True)
class ModelWorld:
    """One bounded plausible world tagged with its primary uncertainty factor."""

    world_id: str
    factor_tag: str
    demand_pmf: tuple[tuple[int, float], ...]
    prob: float = 1.0
    weight_multiplier: float = 1.0
    cost_overage: float | None = None
    cost_underage: float | None = None
    cost_holding_per_day: float | None = None
    fixed_order_cost: float | None = None
    on_hand_override: int | None = None
    opening_age_vector_override: tuple[int, ...] | None = None
    pending_receipts_override: tuple[tuple[int, int], ...] | None = None
    shelf_life_days_override: int | None = None
    stockout_flag_valid: bool | None = None
    promo_active: bool | None = None
    description: str = ""

    def validate(self, *, declared_x_max: int | None = None) -> list[str]:
        """Return machine-readable validation errors for this world."""
        errors: list[str] = []
        if not self.world_id or not self.world_id.strip():
            errors.append("EMPTY_WORLD_ID")
        if self.factor_tag not in FACTOR_TAGS:
            errors.append(f"INVALID_FACTOR_TAG:{self.factor_tag}")
        if not math.isfinite(self.prob) or self.prob < 0.0:
            errors.append("INVALID_WORLD_PROB")
        if not math.isfinite(self.weight_multiplier) or self.weight_multiplier <= 0.0:
            errors.append("INVALID_WEIGHT_MULTIPLIER")
        if not self.demand_pmf:
            errors.append("EMPTY_DEMAND_PMF")
            return errors
        total_p = 0.0
        for demand, p in self.demand_pmf:
            if isinstance(demand, bool) or not isinstance(demand, int) or demand < 0:
                errors.append("INVALID_DEMAND_SUPPORT")
                break
            if not math.isfinite(p) or p < 0.0:
                errors.append("INVALID_PMF_PROB")
                break
            total_p += p
            if declared_x_max is not None and demand > declared_x_max:
                errors.append("EXCEEDS_DECLARED_X_MAX")
        if total_p <= 0.0 or not math.isfinite(total_p):
            errors.append("ZERO_TOTAL_PMF_PROB")
        elif abs(total_p - 1.0) > 1e-3:
            errors.append("UNNORMALIZED_DEMAND_PMF")
        for opt_name, opt_val in (
            ("cost_overage", self.cost_overage),
            ("cost_underage", self.cost_underage),
            ("cost_holding_per_day", self.cost_holding_per_day),
            ("fixed_order_cost", self.fixed_order_cost),
        ):
            if opt_val is not None and (not math.isfinite(opt_val) or opt_val < 0.0):
                errors.append(f"INVALID_{opt_name.upper()}")
        return sorted(set(errors))


@dataclasses.dataclass(frozen=True)
class ModelWorldSet:
    """Bounded, audited set of plausible demand/state worlds (no unbounded tails)."""

    worlds: tuple[ModelWorld, ...]
    declared_x_max: int | None = None
    x_max_source: str | None = None
    is_bounded: bool = True
    horizon_cycles: int = 1
    notes: tuple[str, ...] = ()

    def validate(self) -> list[str]:
        """Return machine-readable validation codes; empty list means valid."""
        errors: list[str] = []
        if not self.worlds:
            errors.append("EMPTY_WORLDS")
        if self.declared_x_max is None or self.declared_x_max < 0:
            errors.append("MISSING_DECLARED_X_MAX")
        if not self.x_max_source or not self.x_max_source.strip():
            errors.append("MISSING_X_MAX_SOURCE")
        if not self.is_bounded:
            errors.append("UNBOUNDED_TAIL")
        seen_ids: set[str] = set()
        total_prob = 0.0
        for world in self.worlds:
            if world.world_id in seen_ids:
                errors.append(f"DUPLICATE_WORLD_ID:{world.world_id}")
            seen_ids.add(world.world_id)
            errors.extend(world.validate(declared_x_max=self.declared_x_max))
            if math.isfinite(world.prob) and world.prob >= 0.0:
                total_prob += world.prob * (
                    world.weight_multiplier
                    if math.isfinite(world.weight_multiplier) and world.weight_multiplier > 0.0
                    else 0.0
                )
        if self.worlds and total_prob <= 0.0:
            errors.append("ZERO_TOTAL_WORLD_PROB")
        return sorted(set(errors))


@dataclasses.dataclass(frozen=True)
class ConstraintLever:
    """Orthogonal structural constraint diagnostic / counterfactual lever."""

    lever_type: str
    current_value: int | float | bool | None
    candidate_value: int | float | bool | None
    waste_per_day_current: float | None = None
    waste_per_day_candidate: float | None = None
    waste_reduction_per_day: float | None = None
    binding: bool = False
    note: str = ""


@dataclasses.dataclass(frozen=True)
class VOIResult:
    """Value-of-information recommendation for one observation channel."""

    channel: str
    voi_1day: float
    voi_horizon: float
    c_meas: float
    net_value: float
    aisle_group: str
    triggered: bool
    reason: str
    evsi_bayes: float = 0.0
    voi_mmr: float = 0.0
    batch_key: str = ""


@dataclasses.dataclass(frozen=True)
class FactorRegretShare:
    """Attribution of ambiguity regret to a specific uncertainty factor tag."""

    factor_tag: str
    regret_spread: float
    share: float
    worst_world_id: str
    best_world_id: str
    cost_delta_spread_vs_incumbent: float = 0.0


@dataclasses.dataclass(frozen=True)
class OverrideRecord:
    """Mandatory audit record when a human overrides a recommended order quantity."""

    sku_id: str
    store_id: str
    as_of: str
    recommended_qty: int
    override_qty: int
    reason_code: OverrideReasonCode
    operator_id: str = ""
    free_text: str = ""
    replay_hash: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.reason_code, OverrideReasonCode):
            object.__setattr__(self, "reason_code", OverrideReasonCode(str(self.reason_code)))
        if self.override_qty < 0 or self.recommended_qty < 0:
            raise ValueError("Override and recommended quantities must be non-negative")


@dataclasses.dataclass(frozen=True)
class DecisionRecord:
    """Complete deterministic, replay-hashed advisory output of ``decide_order``."""

    sku_id: str
    store_id: str
    item_name: str
    supplier_name: str
    as_of: str
    decision_status: DecisionStatus
    review_disposition: ReviewDisposition
    constraint_binding_flag: bool
    counterfactual_levers: tuple[ConstraintLever, ...]
    proposed_qty: int
    incumbent_qty: int
    case_pack: int
    moq: int
    max_qty: int | None
    aisle_group: str
    x_max_source: str | None
    declared_x_max: int | None
    cost_by_world: dict[str, float]
    incumbent_cost_by_world: dict[str, float]
    delta_vs_incumbent_by_world: dict[str, float]
    worst_case_improvement: float | None
    regret_by_world: dict[str, float]
    safe_interval: tuple[int, int] | None
    safe_action_set: tuple[int, ...]
    mmr_qty: int | None
    max_regret_at_mmr: float | None
    fill_rate_by_world: dict[str, float]
    waste_cvar95_by_world: dict[str, float]
    factor_regret_share: tuple[FactorRegretShare, ...]
    voi_recommendations: tuple[VOIResult, ...]
    strongest_counterexample: dict[str, Any] | None
    reason_codes: tuple[str, ...]
    guard_projected_qty: int | None
    guard_reasons: tuple[str, ...]
    x_max_sensitivity: dict[str, Any]
    test_stocking_recommended: bool
    test_stocking_note: str
    cap_staleness_logged: bool
    review_budget_rank: int | None
    review_slot_allocated: bool
    override_slot_codes: tuple[str, ...]
    as_of_hash: str
    replay_hash: str
    policy_version: str = DEFAULT_POLICY_VERSION
    schema_version: str = SCHEMA_VERSION
    test_stocking_qty: int | None = None
    metadata: dict[str, Any] = dataclasses.field(default_factory=dict)


def decision_record_to_dict(record: DecisionRecord) -> dict[str, Any]:
    """Convert a ``DecisionRecord`` to a JSON-serializable plain dict."""
    raw = to_jsonable(record)
    assert isinstance(raw, dict)
    return raw


def compute_record_replay_hash(record_or_dict: DecisionRecord | dict[str, Any]) -> str:
    """Compute the deterministic replay hash excluding the ``replay_hash`` field itself."""
    doc = (
        decision_record_to_dict(record_or_dict)
        if isinstance(record_or_dict, DecisionRecord)
        else dict(record_or_dict)
    )
    doc.pop("replay_hash", None)
    return compute_replay_hash(doc)


def decision_record_from_dict(doc: dict[str, Any]) -> DecisionRecord:
    """Reconstruct a typed ``DecisionRecord`` from its serialized JSON dictionary."""
    safe_iv_raw = doc.get("safe_interval")
    safe_interval: tuple[int, int] | None = (
        (int(safe_iv_raw[0]), int(safe_iv_raw[1]))
        if isinstance(safe_iv_raw, (list, tuple)) and len(safe_iv_raw) == 2
        else None
    )
    levers = tuple(
        ConstraintLever(
            lever_type=str(item["lever_type"]),
            current_value=item.get("current_value"),
            candidate_value=item.get("candidate_value"),
            waste_per_day_current=item.get("waste_per_day_current"),
            waste_per_day_candidate=item.get("waste_per_day_candidate"),
            waste_reduction_per_day=item.get("waste_reduction_per_day"),
            binding=bool(item.get("binding", False)),
            note=str(item.get("note", "")),
        )
        for item in doc.get("counterfactual_levers", ())
    )
    factors = tuple(
        FactorRegretShare(
            factor_tag=str(item["factor_tag"]),
            regret_spread=float(item["regret_spread"]),
            share=float(item["share"]),
            worst_world_id=str(item["worst_world_id"]),
            best_world_id=str(item["best_world_id"]),
            cost_delta_spread_vs_incumbent=float(item.get("cost_delta_spread_vs_incumbent", 0.0)),
        )
        for item in doc.get("factor_regret_share", ())
    )
    vois = tuple(
        VOIResult(
            channel=str(item["channel"]),
            voi_1day=float(item["voi_1day"]),
            voi_horizon=float(item["voi_horizon"]),
            c_meas=float(item["c_meas"]),
            net_value=float(item["net_value"]),
            aisle_group=str(item["aisle_group"]),
            triggered=bool(item["triggered"]),
            reason=str(item["reason"]),
            evsi_bayes=float(item.get("evsi_bayes", 0.0)),
            voi_mmr=float(item.get("voi_mmr", 0.0)),
            batch_key=str(item.get("batch_key", "")),
        )
        for item in doc.get("voi_recommendations", ())
    )
    return DecisionRecord(
        sku_id=str(doc["sku_id"]),
        store_id=str(doc["store_id"]),
        item_name=str(doc.get("item_name", "")),
        supplier_name=str(doc.get("supplier_name", "")),
        as_of=str(doc["as_of"]),
        decision_status=DecisionStatus(str(doc["decision_status"])),
        review_disposition=ReviewDisposition(str(doc["review_disposition"])),
        constraint_binding_flag=bool(doc["constraint_binding_flag"]),
        counterfactual_levers=levers,
        proposed_qty=int(doc["proposed_qty"]),
        incumbent_qty=int(doc["incumbent_qty"]),
        case_pack=int(doc["case_pack"]),
        moq=int(doc.get("moq", 0)),
        max_qty=None if doc.get("max_qty") is None else int(doc["max_qty"]),
        aisle_group=str(doc.get("aisle_group", "default")),
        x_max_source=doc.get("x_max_source"),
        declared_x_max=(
            None if doc.get("declared_x_max") is None else int(doc["declared_x_max"])
        ),
        cost_by_world={str(k): float(v) for k, v in doc.get("cost_by_world", {}).items()},
        incumbent_cost_by_world={
            str(k): float(v) for k, v in doc.get("incumbent_cost_by_world", {}).items()
        },
        delta_vs_incumbent_by_world={
            str(k): float(v) for k, v in doc.get("delta_vs_incumbent_by_world", {}).items()
        },
        worst_case_improvement=(
            None
            if doc.get("worst_case_improvement") is None
            else float(doc["worst_case_improvement"])
        ),
        regret_by_world={str(k): float(v) for k, v in doc.get("regret_by_world", {}).items()},
        safe_interval=safe_interval,
        safe_action_set=tuple(int(x) for x in doc.get("safe_action_set", ())),
        mmr_qty=None if doc.get("mmr_qty") is None else int(doc["mmr_qty"]),
        max_regret_at_mmr=(
            None if doc.get("max_regret_at_mmr") is None else float(doc["max_regret_at_mmr"])
        ),
        fill_rate_by_world={
            str(k): float(v) for k, v in doc.get("fill_rate_by_world", {}).items()
        },
        waste_cvar95_by_world={
            str(k): float(v) for k, v in doc.get("waste_cvar95_by_world", {}).items()
        },
        factor_regret_share=factors,
        voi_recommendations=vois,
        strongest_counterexample=doc.get("strongest_counterexample"),
        reason_codes=tuple(str(r) for r in doc.get("reason_codes", ())),
        guard_projected_qty=(
            None if doc.get("guard_projected_qty") is None else int(doc["guard_projected_qty"])
        ),
        guard_reasons=tuple(str(r) for r in doc.get("guard_reasons", ())),
        x_max_sensitivity=dict(doc.get("x_max_sensitivity", {})),
        test_stocking_recommended=bool(doc.get("test_stocking_recommended", False)),
        test_stocking_note=str(doc.get("test_stocking_note", "")),
        test_stocking_qty=(
            None if doc.get("test_stocking_qty") is None else int(doc["test_stocking_qty"])
        ),
        cap_staleness_logged=bool(doc.get("cap_staleness_logged", False)),
        review_budget_rank=(
            None if doc.get("review_budget_rank") is None else int(doc["review_budget_rank"])
        ),
        review_slot_allocated=bool(doc.get("review_slot_allocated", False)),
        override_slot_codes=tuple(str(c) for c in doc.get("override_slot_codes", ())),
        as_of_hash=str(doc.get("as_of_hash", "")),
        replay_hash=str(doc.get("replay_hash", "")),
        policy_version=str(doc.get("policy_version", DEFAULT_POLICY_VERSION)),
        schema_version=str(doc.get("schema_version", SCHEMA_VERSION)),
        metadata=dict(doc.get("metadata", {})),
    )
