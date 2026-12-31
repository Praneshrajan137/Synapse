"""CLI entry point for advisory Replenishment v2 decisions and replay verification.

Usage::

    python -m synapse_replenishment.cli decide --input <json> [--as-of <RFC3339>] [--output <dir>]
    python -m synapse_replenishment.cli verify-replay --record <decision_record.json>
    python -m synapse_replenishment.cli decide-batch --input <json> --output <dir>
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from typing import Any

from synapse_replenishment.adapters import (
    from_erpnext_batch_export,
    from_square_events,
    load_snapshot_json,
)
from synapse_replenishment.contracts import (
    ModelWorldSet,
    canonical_json_text,
    compute_record_replay_hash,
    decision_record_from_dict,
    decision_record_to_dict,
    reject_nonfinite_json_constant,
)
from synapse_replenishment.decide import decide_batch, decide_order
from synapse_replenishment.decision_card import render_decision_card_v3

__all__ = ["main"]

_SUMMARY_FIELDS: tuple[str, ...] = (
    "sku_id",
    "store_id",
    "as_of",
    "decision_status",
    "review_disposition",
    "constraint_binding_flag",
    "incumbent_qty",
    "proposed_qty",
    "mmr_qty",
    "worst_case_improvement",
    "aisle_group",
    "top_voi_channel",
    "top_voi_horizon",
    "top_voi_triggered",
    "review_slot_allocated",
    "review_budget_rank",
    "replay_hash",
)


def _load_json_strict(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    return json.loads(text, parse_constant=reject_nonfinite_json_constant)


def _load_single_item(
    path: Path,
    *,
    adapter: str,
    as_of: str | None,
) -> tuple[Any, ModelWorldSet]:
    doc = _load_json_strict(path)
    if not isinstance(doc, dict):
        raise ValueError("Input JSON root must be an object")

    if adapter == "canonical":
        return load_snapshot_json(doc, as_of=as_of, allow_data_blocked=True)

    effective_as_of = as_of if as_of is not None else doc.get("as_of")
    if effective_as_of is None:
        raise ValueError(f"--as-of (or JSON 'as_of') is required for adapter={adapter!r}")

    if adapter == "square":
        snapshot = from_square_events(doc, as_of=effective_as_of)
    elif adapter == "erpnext":
        snapshot = from_erpnext_batch_export(doc, as_of=effective_as_of)
    else:
        raise ValueError(f"Unsupported adapter: {adapter!r}")

    if "worlds" in doc or "world_spec" in doc:
        _, world_set = load_snapshot_json(
            {
                "snapshot": {
                    "sku_id": snapshot.sku_id,
                    "store_id": snapshot.store_id,
                    "as_of": snapshot.as_of,
                    "on_hand": snapshot.on_hand,
                    "case_pack": snapshot.case_pack,
                    "moq": snapshot.moq,
                    "shelf_life_days": snapshot.shelf_life_days,
                    "expected_daily_demand": snapshot.expected_daily_demand,
                    "declared_x_max": snapshot.declared_x_max,
                    "x_max_source": snapshot.x_max_source,
                    "pending_receipts": list(snapshot.pending_receipts),
                },
                **{k: doc[k] for k in ("worlds", "world_spec", "horizon_cycles") if k in doc},
            },
            allow_data_blocked=True,
        )
    else:
        world_set = ModelWorldSet(
            worlds=(),
            declared_x_max=snapshot.declared_x_max,
            x_max_source=snapshot.x_max_source,
        )
    return snapshot, world_set


def _summary_row(record_dict: dict[str, Any]) -> dict[str, Any]:
    vois = record_dict.get("voi_recommendations", [])
    top = vois[0] if vois else {}
    return {
        "sku_id": record_dict["sku_id"],
        "store_id": record_dict["store_id"],
        "as_of": record_dict["as_of"],
        "decision_status": record_dict["decision_status"],
        "review_disposition": record_dict["review_disposition"],
        "constraint_binding_flag": record_dict["constraint_binding_flag"],
        "incumbent_qty": record_dict["incumbent_qty"],
        "proposed_qty": record_dict["proposed_qty"],
        "mmr_qty": record_dict.get("mmr_qty"),
        "worst_case_improvement": record_dict.get("worst_case_improvement"),
        "aisle_group": record_dict.get("aisle_group", "default"),
        "top_voi_channel": top.get("channel", ""),
        "top_voi_horizon": top.get("voi_horizon", ""),
        "top_voi_triggered": top.get("triggered", ""),
        "review_slot_allocated": record_dict.get("review_slot_allocated", False),
        "review_budget_rank": record_dict.get("review_budget_rank"),
        "replay_hash": record_dict["replay_hash"],
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_SUMMARY_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8", newline="\n")


def _cmd_decide(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"error: input file not found: {input_path}", file=sys.stderr)
        return 2
    try:
        snapshot, world_set = _load_single_item(
            input_path, adapter=args.adapter, as_of=args.as_of
        )
        record = decide_order(
            snapshot,
            world_set,
            review_cost_per_flag=args.review_cost,
            review_budget_slots=args.budget_slots,
            walk_cost_per_check=args.walk_cost,
            horizon_cycles=args.horizon_cycles,
        )
        record_dict = decision_record_to_dict(record)
        card_dict, card_md = render_decision_card_v3(record)
    except Exception as exc:
        print(f"error: failed to decide: {exc}", file=sys.stderr)
        return 2

    if args.output:
        out_dir = Path(args.output)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "decision_record.json").write_text(
            canonical_json_text(record_dict), encoding="utf-8", newline="\n"
        )
        _write_csv(out_dir / "decision_summary.csv", [_summary_row(record_dict)])
        (out_dir / "decision_card.json").write_text(
            canonical_json_text(card_dict), encoding="utf-8", newline="\n"
        )
        (out_dir / "decision_card.md").write_text(card_md, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(canonical_json_text(record_dict))
    return 0


def _cmd_verify_replay(args: argparse.Namespace) -> int:
    record_path = Path(args.record)
    if not record_path.is_file():
        print(f"error: record file not found: {record_path}", file=sys.stderr)
        return 2
    try:
        doc = _load_json_strict(record_path)
        if not isinstance(doc, dict) or "replay_hash" not in doc:
            print("error: record JSON missing 'replay_hash' field", file=sys.stderr)
            return 2
        expected_hash = str(doc["replay_hash"])
        # Round-trip through typed DecisionRecord to validate schema too.
        parsed = decision_record_from_dict(doc)
        actual_hash = compute_record_replay_hash(decision_record_to_dict(parsed))
        raw_recomputed = compute_record_replay_hash(doc)
    except Exception as exc:
        print(f"error: corrupt or invalid record: {exc}", file=sys.stderr)
        return 2

    diverged = (actual_hash != expected_hash) or (raw_recomputed != expected_hash)
    print(f"sku_id        = {parsed.sku_id}")
    print(f"original_hash = {expected_hash[:12]}")
    print(f"replay_hash   = {raw_recomputed[:12]}")
    print(f"diverged      = {diverged}")
    return 1 if diverged else 0


def _cmd_decide_batch(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"error: input file not found: {input_path}", file=sys.stderr)
        return 2
    try:
        raw = _load_json_strict(input_path)
        raw_items = raw["items"] if isinstance(raw, dict) and "items" in raw else raw
        if not isinstance(raw_items, list):
            raise ValueError("Batch input must be a JSON list or an object with 'items' list")
        loaded_items = [
            load_snapshot_json(item, allow_data_blocked=True) for item in raw_items
        ]
        batch = decide_batch(
            loaded_items,
            daily_budget_minutes=args.daily_budget_min,
            t_rev_seconds=args.t_rev_sec,
            hourly_wage=args.wage_hr,
            walk_cost_per_check=args.walk_cost,
            horizon_cycles=args.horizon_cycles,
        )
        cards = [render_decision_card_v3(rec) for rec in batch["records"]]
    except Exception as exc:
        print(f"error: failed to decide-batch: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    record_payload = {
        "schema_version": batch["schema_version"],
        "policy_version": batch["policy_version"],
        "k_max": batch["k_max"],
        "review_cost_per_flag": batch["review_cost_per_flag"],
        "daily_budget_minutes": batch["daily_budget_minutes"],
        "t_rev_seconds": batch["t_rev_seconds"],
        "hourly_wage": batch["hourly_wage"],
        "walk_cost_per_check": batch["walk_cost_per_check"],
        "aisle_batches": batch["aisle_batches"],
        "summary": batch["summary"],
        "records": batch["record_dicts"],
    }
    (out_dir / "decision_record.json").write_text(
        canonical_json_text(record_payload), encoding="utf-8", newline="\n"
    )
    _write_csv(
        out_dir / "decision_summary.csv",
        [_summary_row(r) for r in batch["record_dicts"]],
    )
    batch_card_json = {
        "schema_version": batch["schema_version"],
        "k_max": batch["k_max"],
        "review_cost_per_flag": batch["review_cost_per_flag"],
        "summary": batch["summary"],
        "aisle_batches": batch["aisle_batches"],
        "cards": [c[0] for c in cards],
    }
    (out_dir / "decision_card.json").write_text(
        canonical_json_text(batch_card_json), encoding="utf-8", newline="\n"
    )
    md_parts = [
        "# Batch Decision Summary (Advisory Only)",
        "",
        f"- **Budget Slots (`K_max`)**: `{batch['k_max']}`",
        f"- **Review Cost per Flag**: `{batch['review_cost_per_flag']:.2f}`",
        f"- **Flagged High EVSI**: `{batch['summary']['flagged_high_evsi']}`",
        f"- **Auto-Safe Defer**: `{batch['summary']['auto_safe_defer']}`",
        f"- **Safety Escalate**: `{batch['summary']['safety_escalate']}`",
        "",
        "## Aisle-Batched Physical Counts",
        "",
        "| Aisle | SKUs | Sum VOI (horizon) | Walk Cost | Batch Net | Triggered |",
        "| --- | --- | ---: | ---: | ---: | :---: |",
    ]
    for aisle_info in batch["aisle_batches"].values():
        md_parts.append(
            f"| `{aisle_info['aisle_group']}` | {', '.join(aisle_info['sku_ids'])} | "
            f"{aisle_info['sum_voi_horizon']:.2f} | {aisle_info['walk_cost_per_check']:.2f} | "
            f"{aisle_info['batch_net_value']:.2f} | {aisle_info['batch_triggered']} |"
        )
    if not batch["aisle_batches"]:
        md_parts.append("| none | — | 0.00 | 0.00 | 0.00 | False |")
    md_parts.append("")
    md_parts.extend(part for _, md in cards for part in ("---", "", md))
    (out_dir / "decision_card.md").write_text(
        "\n".join(md_parts), encoding="utf-8", newline="\n"
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="synapse_replenishment.cli",
        description="Advisory-only Replenishment v2 decision engine and replay verifier.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_decide = sub.add_parser("decide", help="Evaluate one SKU-store advisory decision")
    p_decide.add_argument("--input", required=True, help="Path to input snapshot JSON")
    p_decide.add_argument("--as-of", default=None, help="Override RFC3339 as_of timestamp")
    p_decide.add_argument("--output", default=None, help="Directory for output artifacts")
    p_decide.add_argument(
        "--adapter",
        choices=("canonical", "square", "erpnext"),
        default="canonical",
        help="Input schema adapter",
    )
    p_decide.add_argument("--review-cost", type=float, default=2.50)
    p_decide.add_argument("--budget-slots", type=int, default=5)
    p_decide.add_argument("--walk-cost", type=float, default=10.0)
    p_decide.add_argument("--horizon-cycles", type=int, default=7)
    p_decide.set_defaults(func=_cmd_decide)

    p_verify = sub.add_parser("verify-replay", help="Verify DecisionRecord replay hash")
    p_verify.add_argument("--record", required=True, help="Path to decision_record.json")
    p_verify.set_defaults(func=_cmd_verify_replay)

    p_batch = sub.add_parser("decide-batch", help="Evaluate a batch under alert-fatigue budget")
    p_batch.add_argument("--input", required=True, help="Path to batch JSON")
    p_batch.add_argument("--output", required=True, help="Directory for batch artifacts")
    p_batch.add_argument("--daily-budget-min", type=float, default=10.0)
    p_batch.add_argument("--t-rev-sec", type=float, default=30.0)
    p_batch.add_argument("--wage-hr", type=float, default=300.0)
    p_batch.add_argument("--walk-cost", type=float, default=10.0)
    p_batch.add_argument("--horizon-cycles", type=int, default=7)
    p_batch.set_defaults(func=_cmd_decide_batch)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
