"""Pure view-logica: snapshot + history → rijen voor UI/CLI. Geen GTK-import hier (headless testbaar)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .history import sort_events
from .model import HistoryEvent, ModelInfo, Snapshot


@dataclass
class Row:
    model: str
    label: str
    routes: str  # bv. "api, oidc"
    is_new: bool  # in laatste snapshot nieuw verschenen
    removed: bool = False  # stond in vorige snapshot, nu niet meer
    first_seen: str = ""
    context: str = ""  # bv. "1048576" of ""
    context_value: int | None = None  # voor sorteren
    capabilities: str = ""  # bv. "vision, reasoning(low,medium,high)"
    has_catalog: bool = False
    price_in: str = ""
    price_out: str = ""
    price_in_value: float | None = None  # voor sorteren
    price_out_value: float | None = None
    recommended: bool = False


CAP_KEYS = ("vision", "tools", "reasoning")


def row_matches(row: Row, text: str, caps: set[str], without_catalog: bool = False) -> bool:
    """AND-semantiek: elke aangevinkte capability moet in row.capabilities zitten."""
    if without_catalog and row.has_catalog:
        return False
    for cap in caps:
        if cap not in row.capabilities:
            return False
    needle = text.strip().lower()
    if needle and needle not in row.model.lower() and needle not in row.label.lower():
        return False
    return True


def _capabilities(catalog: dict[str, Any] | None) -> str:
    if not catalog:
        return ""
    parts = []
    if catalog.get("vision"):
        parts.append("vision")
    if catalog.get("function_calling"):
        parts.append("tools")
    reasoning = catalog.get("reasoning")
    if reasoning and isinstance(reasoning, list) and all(isinstance(level, str) for level in reasoning):
        parts.append("reasoning(" + ",".join(reasoning) + ")")
    return ", ".join(parts)


def _currency_symbol(currency: Any) -> str:
    code = str(currency or "USD").upper()
    return {"USD": "$", "EUR": "€"}.get(code, f"{code} ")


def _fmt_price(value: Any, currency: Any = "USD") -> str:
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return ""
    return f"{_currency_symbol(currency)}{value:g}/Mtok"


def _row_from_info(info: ModelInfo, is_new: bool, removed: bool = False) -> Row:
    catalog = info.catalog or {}
    price = info.price or {}
    ctx = catalog.get("max_context_length")
    label = catalog.get("label", info.id)
    if not isinstance(label, str):
        label = info.id
    return Row(
        model=info.id,
        label=label,
        routes=", ".join(info.routes),
        is_new=is_new,
        removed=removed,
        first_seen=info.first_seen[:10],
        context=str(ctx or ""),
        context_value=int(ctx) if isinstance(ctx, int) else None,
        capabilities=_capabilities(info.catalog),
        has_catalog=info.catalog is not None,
        price_in=_fmt_price(price.get("input"), price.get("currency")),
        price_out=_fmt_price(price.get("output"), price.get("currency")),
        price_in_value=price.get("input") if isinstance(price.get("input"), (int, float)) else None,
        price_out_value=price.get("output") if isinstance(price.get("output"), (int, float)) else None,
        recommended=bool(catalog.get("recommended")),
    )


def build_rows(
    snapshot: Snapshot,
    history: list[HistoryEvent],
    route: str | None = None,
    previous: Snapshot | None = None,
) -> list[Row]:
    """Rijen per model. route="api"|"oidc"|"catalog" filtert op route; previous adds removed-rows."""
    # "nieuw" alleen voor echt newly served models (api/oidc) — catalog-wijzigingen niet
    new_models = {
        e.model for e in history if e.event == "model_new" and e.ts == snapshot.ts and e.route in ("api", "oidc")
    }
    rows: list[Row] = []
    for mid, info in snapshot.models.items():
        if route is not None and route not in info.routes:
            continue
        rows.append(_row_from_info(info, is_new=mid in new_models))
    if previous is not None:
        for mid, info in previous.models.items():
            if mid in snapshot.models:
                continue
            if route is not None and route not in info.routes:
                continue
            rows.append(_row_from_info(info, is_new=False, removed=True))
    rows.sort(key=lambda r: (r.removed, not r.recommended, r.model))
    return rows


def event_slices(history: list[HistoryEvent], inbox_limit: int = 50) -> tuple[list[HistoryEvent], list[HistoryEvent]]:
    """Geef inbox (nieuw→oud, begrensd) en volledige geschiedenis (nieuw→oud)."""
    ordered = sort_events(history)
    return (ordered[:inbox_limit] if inbox_limit > 0 else []), ordered


def fmt_event(event: HistoryEvent) -> str:
    """Leesbare event-regel; price_changed-detail (JSON) wordt mooi geformatteerd."""
    import json as _json

    detail = event.detail
    if event.event == "price_changed":
        try:
            parsed = _json.loads(detail)
            if not isinstance(parsed, dict):
                raise ValueError("price detail is geen object")
            old, new = parsed.get("old"), parsed.get("new")
            if not isinstance(old, dict) or not isinstance(new, dict):
                raise ValueError("price old/new is geen object")
            parts = []
            for field, label in (("input", "in"), ("output", "uit"), ("cached_input", "cache")):
                o, n = old.get(field), new.get(field)
                if o != n and not (o is None and n is not None):
                    old_symbol = _currency_symbol(old.get("currency"))
                    new_symbol = _currency_symbol(new.get("currency"))
                    parts.append(f"{label}: {old_symbol}{o} → {new_symbol}{n}")
            detail = ", ".join(parts) if parts else "prijs"
        except (ValueError, TypeError, AttributeError):
            pass
    return f"{event.ts[:19]}  [{event.route}] {event.event}  {event.model}  {detail}".rstrip()


def dump_text(
    snapshot: Snapshot,
    history: list[HistoryEvent],
    route: str | None = None,
    previous: Snapshot | None = None,
) -> str:
    """Platte tekstweergave (--dump / CI)."""
    rows = build_rows(snapshot, history, route=route, previous=previous)
    lines = [
        f"Snapshot {snapshot.ts} — {len(snapshot.models)} modellen; routes_ok={snapshot.routes_ok}"
        + (f"; route-filter: {route}" if route else ""),
        "",
        f"{'MODEL':<34} {'ROUTES':<16} {'STATUS':<10} {'SINDS':<11} {'CTX':<8} {'PRIJS IN':<12} {'PRIJS UIT':<12} CAPS",
    ]
    for row in rows:
        status = "★ nieuw" if row.is_new else ("✕ weg" if row.removed else "")
        lines.append(
            f"{row.model:<34} {row.routes:<16} {status:<10} {row.first_seen:<11} "
            f"{row.context:<8} {row.price_in:<12} {row.price_out:<12} {row.capabilities}"
        )
    return "\n".join(lines)
