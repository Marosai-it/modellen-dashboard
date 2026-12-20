"""Pure view-logica: snapshot + history → rijen voor UI/CLI. Geen GTK-import hier (headless testbaar)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .history import load_history
from .model import HistoryEvent, Snapshot
from pathlib import Path


@dataclass
class Row:
    model: str
    label: str
    routes: str  # bv. "api, oidc"
    is_new: bool  # in laatste snapshot nieuw verschenen
    first_seen: str
    context: str  # bv. "1048576" of ""
    capabilities: str  # bv. "vision, reasoning(low,medium,high)"
    price_in: str
    price_out: str
    recommended: bool


def _capabilities(catalog: dict[str, Any] | None) -> str:
    if not catalog:
        return ""
    parts = []
    if catalog.get("vision"):
        parts.append("vision")
    if catalog.get("function_calling"):
        parts.append("tools")
    reasoning = catalog.get("reasoning")
    if reasoning:
        parts.append("reasoning(" + ",".join(reasoning) + ")")
    return ", ".join(parts)


def _fmt_price(value: Any) -> str:
    if value is None:
        return ""
    return f"${value:g}/Mtok"


def build_rows(snapshot: Snapshot, history: list[HistoryEvent]) -> list[Row]:
    """Eén rij per model, gesorteerd: recommended eerst, dan op id."""
    new_models = {e.model for e in history if e.event == "model_new" and e.ts == snapshot.ts}
    rows: list[Row] = []
    for mid, info in snapshot.models.items():
        catalog = info.catalog or {}
        price = info.price or {}
        rows.append(
            Row(
                model=mid,
                label=catalog.get("label", mid),
                routes=", ".join(info.routes),
                is_new=mid in new_models,
                first_seen=info.first_seen[:10],
                context=str(catalog.get("max_context_length") or ""),
                capabilities=_capabilities(info.catalog),
                price_in=_fmt_price(price.get("input")),
                price_out=_fmt_price(price.get("output")),
                recommended=bool(catalog.get("recommended")),
            )
        )
    rows.sort(key=lambda r: (not r.recommended, r.model))
    return rows


def recent_events(state_dir: Path, limit: int = 50) -> list[HistoryEvent]:
    return load_history(state_dir / "history.json")[-limit:][::-1]


def dump_text(snapshot: Snapshot, history: list[HistoryEvent]) -> str:
    """Platte tekstweergave (--dump / CI)."""
    lines = [
        f"Snapshot {snapshot.ts} — {len(snapshot.models)} modellen; routes_ok={snapshot.routes_ok}",
        "",
        f"{'MODEL':<34} {'ROUTES':<16} {'NIEUW':<5} {'SINDS':<11} {'CTX':<8} {'PRIJS IN':<12} {'PRIJS UIT':<12} CAPS",
    ]
    for row in build_rows(snapshot, history):
        lines.append(
            f"{row.model:<34} {row.routes:<16} {'★' if row.is_new else '':<5} {row.first_seen:<11} "
            f"{row.context:<8} {row.price_in:<12} {row.price_out:<12} {row.capabilities}"
        )
    return "\n".join(lines)
