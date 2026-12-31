"""Standalone FastAPI app for the 90-Day Shadow Audit product wedge.

Run locally with: ``uvicorn api.shadow_audit:app --reload``.
Does NOT modify or import ``api/main.py`` or ``api/routers/``.
"""

from __future__ import annotations

import csv
import importlib
import io
import json
import math
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Final, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from synapse_replenishment.csv_ingest import build_order_card, ingest_csv, run_shadow_diff

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
WEB_DIR: Final[Path] = REPO_ROOT / "web_shadow"
SAMPLES_DIR: Final[Path] = REPO_ROOT / "data" / "sample_exports"
MAX_UPLOAD_BYTES: Final[int] = 10 * 1024 * 1024
_MAX_OVERRIDE_HISTORY: Final[int] = 50
_FORMULA_PREFIXES: Final[tuple[str, ...]] = ("=", "+", "-", "@", "\t", "\r")
_ORDER_CARD_FIELDS: Final[tuple[str, ...]] = (
    "sku", "store", "on_hand", "avg_daily_sales", "expected_rate_per_day", "sku_tau",
    "baseline_qty", "recommended_qty", "diff_qty", "case_pack", "shelf_life_days",
    "est_unit_cost", "est_order_dollars", "phantom_flagged", "phantom_note", "why_differs",
)
_OVERRIDE_FIELDS: Final[tuple[str, ...]] = (
    "timestamp_utc", "kind", "sku", "store", "previous_value", "new_value", "note",
)
_ABLATION_KEYS: Final[tuple[str, ...]] = (
    "use_signal_forecast", "use_evsi_audit", "use_network_alloc",
    "use_lateral_rebalance", "use_markdown_opt",
)

app = FastAPI(title="SYNAPSE 90-Day Shadow Audit", version="0.1.0")
if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
app.state.last_order_card = []
app.state.last_darkstore_pack = None


@app.middleware("http")
async def _security_headers(request: Any, call_next: Any) -> Any:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


class OverridePayload(BaseModel):
    """Human edit logged for phantom-stock counts or PO quantity changes."""

    kind: Literal["phantom_count", "order_qty"]
    sku: str = Field(min_length=1, max_length=120)
    store: str = Field(min_length=1, max_length=120)
    value: float = Field(ge=0.0)
    previous_value: float | None = Field(default=None, ge=0.0)
    note: str = Field(default="", max_length=300)


class DarkStoreRunPayload(BaseModel):
    """Request payload for the Tab 4 cardboard dark-store preset sandbox."""
    preset: str
    seed: int = 20261231
    horizon_days: int = 30
    ablations: dict[str, Any] | None = None


def _darkstore_presets() -> list[str]:
    """Load canonical dark-store preset names lazily (no fake fallback)."""
    return [str(p) for p in importlib.import_module("synapse_darkstore.world").PRESETS]


def _run_darkstore_pack(
    preset: str, *, seed: int, horizon_days: int, ablations: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Validate inputs, run lazy-imported engine comparison, and build proof pack."""
    if preset not in _darkstore_presets():
        raise HTTPException(status_code=400, detail=f"Unknown preset: {preset!r}.")
    if not (7 <= horizon_days <= 60):
        raise HTTPException(status_code=400, detail="horizon_days must be between 7 and 60.")
    clean_abl: dict[str, bool] | None = None
    if ablations is not None:
        bad = sorted(k for k in ablations if k not in _ABLATION_KEYS)
        if bad:
            raise HTTPException(status_code=400, detail=f"Unknown ablation key(s): {bad}.")
        if not all(isinstance(v, bool) for v in ablations.values()):
            raise HTTPException(status_code=400, detail="Ablation values must be booleans.")
        clean_abl = dict(ablations)
    res: dict[str, Any] = importlib.import_module("synapse_darkstore.engine").run_preset_comparison(
        preset, seed=seed, horizon_days=horizon_days, ablations=clean_abl
    )
    pack: dict[str, Any] = {
        "where_it_fails": res.get("where_it_fails", []), "schema_version": "1.0",
        "is_cardboard": True,
        "replay_config": {
            "preset": preset, "seed": seed, "horizon_days": horizon_days,
            "ablations": clean_abl if clean_abl is not None else {},
        },
        "run_digest": res.get("run_digest", ""), "conserved": bool(res.get("conserved", False)),
        "cardboard_flags": res.get("cardboard_flags", []),
        "rival_row1": res.get("rival_row1", {}), "synapse": res.get("synapse", {}),
        "delta": res.get("delta", {}), "worst_store": res.get("worst_store", {}),
        "warnings": res.get("warnings", []),
    }
    app.state.last_darkstore_pack = pack
    return pack


def _safe_csv_text(value: Any) -> Any:
    """Neutralize spreadsheet formula injection on text cells while keeping numbers raw."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _override_log_path() -> Path:
    return Path(os.environ.get("SHADOW_AUDIT_LOG_PATH", "artifacts/shadow_audit/overrides.csv"))


def _read_overrides() -> tuple[dict[str, Any], dict[tuple[str, str], dict[str, Any]]]:
    """Read persisted override log newest-first while resolving latest phantom counts."""
    log_path = _override_log_path()
    if not log_path.is_file() or log_path.stat().st_size == 0:
        return {"overrides": [], "total_overrides": 0, "latest_phantom_counts": {}}, {}
    rows: list[dict[str, str]] = []
    latest_counts: dict[str, dict[str, Any]] = {}
    latest_pairs: dict[tuple[str, str], dict[str, Any]] = {}
    with log_path.open("r", encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh):
            row = {k: str(raw.get(k) or "") for k in _OVERRIDE_FIELDS}
            rows.append(row)
            if row["kind"] != "phantom_count" or not row["sku"] or not row["store"]:
                continue
            try:
                val = float(row["new_value"])
            except ValueError:
                continue
            if math.isfinite(val) and val >= 0.0:
                entry = {"value": val, "timestamp_utc": row["timestamp_utc"]}
                latest_counts[f"{row['sku']}::{row['store']}"] = entry
                latest_pairs[(row["sku"], row["store"])] = entry
    return {
        "overrides": list(reversed(rows[-_MAX_OVERRIDE_HISTORY:])),
        "total_overrides": len(rows),
        "latest_phantom_counts": latest_counts,
    }, latest_pairs


def _apply_phantom_overrides(
    df: Any, latest_pairs: dict[tuple[str, str], dict[str, Any]]
) -> tuple[Any, dict[tuple[str, str], dict[str, Any]]]:
    """Apply saved shelf counts to each SKU/store's latest row in a copy of df."""
    if df.empty or not latest_pairs:
        return df, {}
    eff, applied = df.copy(), {}
    for (sku, store), info in latest_pairs.items():
        mask = (eff["sku"] == sku) & (eff["store"] == store)
        if not bool(mask.any()):
            continue
        idx = eff.loc[mask, "date"].idxmax()
        book_oh, counted_oh = float(eff.at[idx, "on_hand"]), float(info["value"])
        eff.at[idx, "on_hand"] = counted_oh
        applied[(sku, store)] = {
            "book_on_hand": round(book_oh, 1), "counted_on_hand": round(counted_oh, 1),
            "timestamp_utc": str(info["timestamp_utc"]),
        }
    return eff, applied


def _resolve_sample_path(sample_name: str) -> Path:
    if not sample_name or "/" in sample_name or "\\" in sample_name or ".." in sample_name:
        raise HTTPException(status_code=400, detail="Invalid sample_name.")
    if Path(sample_name).name != sample_name:
        raise HTTPException(status_code=400, detail="Invalid sample_name.")
    allowed = {p.name: p.resolve() for p in SAMPLES_DIR.glob("*.csv") if p.is_file()}
    target = allowed.get(sample_name)
    if target is None or SAMPLES_DIR.resolve() not in target.parents:
        raise HTTPException(status_code=400, detail=f"Unknown sample_name: {sample_name!r}.")
    return target


def _parse_column_map(column_map_raw: str | None) -> dict[str, str] | None:
    if not column_map_raw or not column_map_raw.strip():
        return None
    try:
        parsed = json.loads(column_map_raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="column_map must be valid JSON.") from exc
    if not isinstance(parsed, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()
    ):
        raise HTTPException(status_code=400, detail="column_map must map strings to strings.")
    return parsed


def _parse_tau(tau_raw: str | float | None) -> float | None:
    if tau_raw is None:
        return None
    if isinstance(tau_raw, str):
        s = tau_raw.strip().lower()
        if not s or s == "auto":
            return None
        try:
            val = float(s)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="tau must be 'auto' or 0.05..0.95.") from exc  # noqa: E501
    else:
        val = float(tau_raw)
    if not math.isfinite(val) or not (0.05 <= val <= 0.95):
        raise HTTPException(status_code=400, detail="tau must be between 0.05 and 0.95.")
    return val


def _run_audit_bytes(
    raw_bytes: bytes, *, tau: float | None, lead_time_days: int,
    column_map: dict[str, str] | None, source_label: str,
    is_synthetic: bool, apply_overrides: bool = True,
) -> dict[str, Any]:
    if not (1 <= lead_time_days <= 14):
        raise HTTPException(status_code=400, detail="lead_time_days must be between 1 and 14.")
    result = ingest_csv(raw_bytes, column_map=column_map)
    # Lazy import by contract; fail loudly if phantom.py is absent (no fake fallback).
    phantom_mod = importlib.import_module("synapse_replenishment.phantom")
    rank_phantom_anomalies = phantom_mod.rank_phantom_anomalies
    df = result.df
    default_margin = (
        1.0 if df.empty else float((df["price"] - df["cost"]).clip(lower=0.01).median())
    )
    phantom_top10 = rank_phantom_anomalies(df, top_k=10, default_unit_margin=default_margin)
    phantom_map = {(str(p["sku"]), str(p["store"])): p for p in phantom_top10}
    shadow_diff = run_shadow_diff(df, tau=tau, lead_time_days=lead_time_days)
    ov_data, latest_pairs = _read_overrides()
    df_card, applied = (
        _apply_phantom_overrides(df, latest_pairs) if apply_overrides else (df, {})
    )
    order_card = build_order_card(
        df_card, tau=tau, lead_time_days=lead_time_days, phantom_map=phantom_map
    )
    for item in order_card:
        ov = applied.get((str(item["sku"]), str(item["store"])))
        if ov is not None:
            item["applied_override"] = ov
            note = f"Verified count {ov['counted_on_hand']:g} (book {ov['book_on_hand']:g})."
            item["why_differs"] = f"{note} {item['why_differs']}"
    app.state.last_order_card = order_card
    summary = {
        "source": source_label,
        "is_synthetic_sample": is_synthetic,
        "rows": int(len(df)),
        "skus": int(df["sku"].nunique()) if not df.empty else 0,
        "stores": int(df["store"].nunique()) if not df.empty else 0,
        "date_min": str(df["date"].min()) if not df.empty else "",
        "date_max": str(df["date"].max()) if not df.empty else "",
        "missing_fields": result.missing_fields,
        "missing_on_hand": "on_hand" in result.missing_fields,
        "phantom_flagged_count": int(len(phantom_top10)),
        "phantom_dollars_at_risk_per_day": round(
            sum(float(item.get("dollars_at_risk_per_day", 0.0)) for item in phantom_top10), 2
        ),
        "order_total_dollars": round(sum(float(r["est_order_dollars"]) for r in order_card), 2),
        "applied_override_count": len(applied),
        "total_overrides": int(ov_data["total_overrides"]),
    }
    return {
        "schema_detected": result.schema_detected,
        "warnings": result.warnings,
        "phantom_top10": phantom_top10,
        "shadow_diff": shadow_diff,
        "order_card": order_card,
        "summary": summary,
    }


@app.get("/")
def serve_index() -> FileResponse:
    """Serve the 4-tab Shadow Audit single-page interface."""
    index_path = WEB_DIR / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="web_shadow/index.html not found.")
    return FileResponse(index_path)


@app.get("/api/samples")
def list_samples() -> JSONResponse:
    """List synthetic sample CSV exports available for instant audit."""
    if not SAMPLES_DIR.is_dir():
        return JSONResponse({"samples": []})
    items = [
        {"name": p.name, "size_bytes": p.stat().st_size, "synthetic": True}
        for p in sorted(SAMPLES_DIR.glob("*.csv"))
        if p.is_file()
    ]
    return JSONResponse({"samples": items})


@app.post("/api/audit")
async def audit_csv(
    file: Annotated[UploadFile | None, File()] = None,
    sample_name: Annotated[str | None, Form()] = None,
    tau: Annotated[str, Form()] = "auto",
    lead_time_days: Annotated[int, Form()] = 1,
    column_map: Annotated[str | None, Form()] = None,
    apply_overrides: Annotated[bool, Form()] = True,
) -> JSONResponse:
    """Run phantom audit, 90-day shadow diff, and next-day order card on CSV input."""
    parsed_map = _parse_column_map(column_map)
    parsed_tau = _parse_tau(tau)
    if file is not None and file.filename:
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="CSV upload exceeds 10 MB limit.")
        return JSONResponse(_run_audit_bytes(
            raw, tau=parsed_tau, lead_time_days=lead_time_days, column_map=parsed_map,
            source_label=Path(file.filename).name, is_synthetic=False,
            apply_overrides=apply_overrides,
        ))
    if sample_name:
        target = _resolve_sample_path(sample_name)
        return JSONResponse(_run_audit_bytes(
            target.read_bytes(), tau=parsed_tau, lead_time_days=lead_time_days,
            column_map=parsed_map, source_label=target.name, is_synthetic=True,
            apply_overrides=apply_overrides,
        ))
    raise HTTPException(status_code=400, detail="Provide either a CSV file upload or sample_name.")


@app.get("/api/overrides")
def list_overrides() -> JSONResponse:
    """Return latest 50 persisted overrides, total count, and latest phantom counts."""
    ov_data, _ = _read_overrides()
    return JSONResponse(ov_data)


@app.post("/api/override")
def log_override(body: OverridePayload) -> JSONResponse:
    """Append a human phantom-count correction or PO quantity edit to the local log."""
    if not math.isfinite(body.value) or (
        body.previous_value is not None and not math.isfinite(body.previous_value)
    ):
        raise HTTPException(status_code=400, detail="Override values must be finite numbers.")
    log_path = _override_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    row: dict[str, Any] = {
        "timestamp_utc": datetime.now(UTC).isoformat(), "kind": body.kind,
        "sku": body.sku.strip(), "store": body.store.strip(),
        "previous_value": "" if body.previous_value is None else body.previous_value,
        "new_value": body.value, "note": body.note.strip(),
    }
    write_header = not log_path.exists() or log_path.stat().st_size == 0
    with log_path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(_OVERRIDE_FIELDS))
        if write_header:
            writer.writeheader()
        writer.writerow({k: _safe_csv_text(v) for k, v in row.items()})
    with log_path.open("r", encoding="utf-8", newline="") as fh:
        total = max(0, sum(1 for _ in csv.reader(fh)) - 1)
    return JSONResponse({"row": row, "total_overrides": total, "log_path": str(log_path)})


@app.get("/api/order-card.csv")
def download_order_card_csv(
    sample_name: Annotated[str | None, Query()] = None,
    tau: Annotated[str, Query()] = "auto",
    lead_time_days: Annotated[int, Query(ge=1, le=14)] = 1,
) -> Response:
    """Download the active or sample-computed order card as a spreadsheet-safe CSV."""
    parsed_tau = _parse_tau(tau)
    if sample_name:
        target = _resolve_sample_path(sample_name)
        df = ingest_csv(target.read_bytes()).df
        rows = build_order_card(df, tau=parsed_tau, lead_time_days=lead_time_days)
    else:
        rows = list(app.state.last_order_card)
    if not rows:
        raise HTTPException(status_code=404, detail="No order card yet; run an audit first.")
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(_ORDER_CARD_FIELDS))
    writer.writeheader()
    for item in rows:
        writer.writerow({k: _safe_csv_text(item.get(k, "")) for k in _ORDER_CARD_FIELDS})
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="order_card.csv"'},
    )


@app.get("/api/darkstore/presets")
def list_darkstore_presets() -> JSONResponse:
    """Return available cardboard dark-store sandbox presets."""
    return JSONResponse({"presets": _darkstore_presets(), "is_cardboard": True})


@app.post("/api/darkstore/run")
def run_darkstore_sandbox(body: DarkStoreRunPayload) -> JSONResponse:
    """Execute a validated preset comparison and cache its downloadable proof pack."""
    pack = _run_darkstore_pack(
        body.preset, seed=body.seed, horizon_days=body.horizon_days, ablations=body.ablations
    )
    return JSONResponse(pack)


@app.get("/api/darkstore/proof-pack.json")
def download_darkstore_proof_pack(
    preset: Annotated[str | None, Query()] = None,
    seed: Annotated[int | None, Query()] = None,
    horizon_days: Annotated[int | None, Query()] = None,
) -> Response:
    """Download the latest or query-replayed dark-store proof pack (where_it_fails first)."""
    if preset is None and seed is None and horizon_days is None:
        pack = app.state.last_darkstore_pack
        if pack is None:
            raise HTTPException(
                status_code=404, detail="No dark-store run yet; run the sandbox first."
            )
    else:
        last = app.state.last_darkstore_pack
        use_preset = preset if preset is not None else (
            str(last["replay_config"]["preset"]) if last else ""
        )
        if not use_preset:
            raise HTTPException(status_code=400, detail="Provide preset query parameter.")
        pack = _run_darkstore_pack(
            use_preset,
            seed=20261231 if seed is None else seed,
            horizon_days=30 if horizon_days is None else horizon_days,
        )
    return Response(
        content=json.dumps(pack, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="darkstore_proof_pack.json"'},
    )
