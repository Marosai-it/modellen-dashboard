"""Pure view-logica: snapshot + history → rijen voor UI/CLI. Geen GTK-import hier (headless testbaar)."""
from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .budget import BudgetState
from .history import parse_ts, sort_events
from .latency import LatencyGroup, LatencyImport, LatencyMeasurement, LatencyMedian, aggregate_latency
from .lifespan import LifespanRow
from .model import HistoryEvent, ModelInfo, Snapshot
from .prices import valid_price_currency, valid_price_number
from .sources import ROUTES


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
ROUTE_LABELS = {"catalog": "Catalogus", "api": "API", "oidc": "OIDC"}
MONTHS_NL = ("jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec")


@dataclass
class RouteStatus:
    route: str
    kind: str
    label: str
    detail: str


@dataclass
class SnapshotSummary:
    headline: str
    detail: str
    model_count: int
    routes: list[RouteStatus]
    has_displayable_data: bool | None
    timestamp_detail: str


@dataclass
class DetailPrice:
    metric: str
    value: float | None
    currency: str
    display: str


@dataclass
class PricePoint:
    ts: str
    value: float
    metric: str
    currency: str
    kind: str
    gap_before: bool = False


@dataclass
class PriceSeries:
    metric: str
    currency: str
    points: list[PricePoint]
    status: str
    baseline_value: float | None
    current_value: float | None
    absolute_delta: float | None
    percent_delta: float | None
    start_ts: str
    end_ts: str
    is_current: bool
    baseline_estimated: bool
    gap_after: bool
    has_observation: bool = False

    @property
    def has_gaps(self) -> bool:
        return self.gap_after or any(point.gap_before for point in self.points)


@dataclass
class PriceHistory:
    metric: str
    series: list[PriceSeries]
    warnings: list[str]


def format_price_series_summary(series: PriceSeries, metric: str) -> str:
    """Eén eerlijke samenvatting voor chart, dialoog en CLI."""
    label = metric.replace("_", " ").capitalize()
    if not series.points:
        return f"{label}: geen prijsdata in de bewaarde historie."
    if not series.has_observation:
        observed = _format_timestamp(series.end_ts, full=True)
        return f"{label}: Niet bekend. Delta niet beschikbaar. Laatste geldige observatie: {observed}."
    current = _fmt_price(series.current_value, series.currency) if series.current_value is not None else "Niet bekend"
    if not series.is_current:
        current = f"Laatst bekend: {current}"
    delta_label = "Delta" if series.is_current else "Historische delta"
    delta = (
        f"{series.absolute_delta:+g} {series.currency}/Mtok"
        if series.absolute_delta is not None else "niet beschikbaar"
    )
    percent = f"{series.percent_delta:+.1f}%" if series.percent_delta is not None else "niet beschikbaar"
    if series.status == "no_changes":
        status = "Geen prijswijzigingen in de bewaarde historie."
    else:
        status = (
            f"Periode: {_format_timestamp(series.start_ts, full=True)} – "
            f"{_format_timestamp(series.end_ts, full=True)}."
        )
    if series.baseline_estimated:
        status += " Delta vanaf eerste geldige wijziging."
    return f"{label}: {current} · {delta_label} {delta} ({percent}) · {status}"


def _point_kind_label(kind: str) -> str:
    return {"baseline": "basis", "change": "wijziging", "current": "actueel"}.get(kind, kind)


@dataclass
class TimelineEvent:
    event_id: str
    ts: str
    display_ts: str
    kind: str
    text: str
    detail: str


@dataclass
class ModelRouteDetail:
    route: str
    label: str
    present: bool | None
    status: RouteStatus | None


@dataclass
class LatencyMetricDetail:
    label: str
    display: str
    count: int | None
    error: str | None = None


@dataclass
class LatencyGroupDetail:
    route: str
    metric_scope: str
    protocol_id: str
    model_version: str
    sample_count: int
    latest_measured_at: str
    metrics: list[LatencyMetricDetail]


@dataclass
class LatencySampleDetail:
    measured_at: str
    route: str
    metric_scope: str
    protocol_id: str
    model_version: str | None
    status: str
    error: str | None
    metrics: list[LatencyMetricDetail]
    tokens: str
    provenance: str


@dataclass
class LatencyDetail:
    status: str
    imported_at: str
    stale: bool
    message: str
    groups: list[LatencyGroupDetail] = field(default_factory=list)
    samples: list[LatencySampleDetail] = field(default_factory=list)
    errors: list[LatencySampleDetail] = field(default_factory=list)


@dataclass
class ModelDetail:
    model_id: str
    name: str
    initials: str
    publisher: str
    description: str
    context: str
    capabilities: list[str]
    prices: list[DetailPrice]
    routes: list[ModelRouteDetail]
    lifespan: LifespanRow | None
    status: str
    recommended: bool
    summary: SnapshotSummary | None
    events: list[str] = field(default_factory=list)
    price_history: list[PriceHistory] = field(default_factory=list)
    timeline: list[TimelineEvent] = field(default_factory=list)
    latency: LatencyDetail | None = None


def _format_timestamp(ts: str, *, full: bool = False) -> str:
    parsed = parse_ts(ts)
    if parsed is None:
        return "onbekende tijd"
    try:
        local = parsed.astimezone()
    except OverflowError:
        return "onbekende tijd"
    short = f"{local.day} {MONTHS_NL[local.month - 1]} {local.year} · {local:%H:%M}"
    if not full:
        return short
    zone = local.tzname() or "locale tijdzone"
    return f"{short} {zone}"


def _route_status(
    snapshot: Snapshot,
    route: str,
    checked: set[str] | None,
    prior: set[str] | None,
    busy: set[str],
    timestamp_detail: str,
) -> RouteStatus:
    label = ROUTE_LABELS[route]
    if route in busy:
        return RouteStatus(
            route,
            "busy",
            f"{label}: controleren…",
            "Nieuwe gegevens worden opgehaald. Bestaande gegevens blijven zichtbaar, als die er zijn.",
        )

    attempted = checked is not None and route in checked
    prior_route = prior is not None and route in prior
    route_ok = snapshot.routes_ok.get(route)
    route_error = snapshot.routes_error.get(route, "")

    if attempted:
        if route_error or route_ok is False:
            if prior_route:
                detail = "Bestaande gegevens blijven zichtbaar en kunnen ouder zijn. Kies ‘Verversen’ om opnieuw te proberen."
            elif prior is not None:
                detail = "Er zijn geen gegevens voor deze route in deze momentopname. Kies ‘Verversen’ om opnieuw te proberen."
            else:
                detail = "Gegevens voor deze route kunnen ontbreken of ouder zijn. Kies ‘Verversen’ om opnieuw te proberen."
            return RouteStatus(route, "error", f"{label}: controle mislukt", detail)
        if route_ok is True:
            return RouteStatus(route, "success", f"{label}: beschikbaar", f"De nieuwste poging is geslaagd op {timestamp_detail}.")
        return RouteStatus(
            route,
            "unknown",
            f"{label}: status onbekend",
            "De nieuwste poging is geregistreerd, maar er is geen routestatus behouden.",
        )

    has_prior_status = prior_route if prior is not None else (route_ok is not None or bool(route_error))
    if route_error and has_prior_status:
        return RouteStatus(route, "carried_error", f"{label}: eerder mislukt", "De eerdere fout blijft zichtbaar; gegevens kunnen ouder zijn.")
    if route_ok is False and has_prior_status:
        return RouteStatus(route, "carried_error", f"{label}: eerder mislukt", "De eerdere status was niet beschikbaar; gegevens kunnen ouder zijn.")
    if route_ok is True and has_prior_status:
        return RouteStatus(
            route,
            "carried_success",
            f"{label}: laatst bekend beschikbaar",
            "Het tijdstip van deze routecontrole is niet afzonderlijk geregistreerd.",
        )
    if route_error:
        return RouteStatus(route, "unknown", f"{label}: status onbekend", "Er is een fout geregistreerd, maar de herkomst en actualiteit zijn onbekend.")
    if route_ok is False:
        return RouteStatus(route, "unknown", f"{label}: status onbekend", "De route is als niet beschikbaar geregistreerd, maar de herkomst is onbekend.")
    if checked is None:
        return RouteStatus(route, "unknown", f"{label}: status onbekend", "Er is geen routestatus geregistreerd en de nieuwste poging is niet bekend.")
    return RouteStatus(route, "unknown", f"{label}: niet gecontroleerd", "Deze route deed niet mee aan de laatste controle en heeft geen eerdere status.")


def build_snapshot_summary(snapshot: Snapshot | None, busy_routes: Collection[str] = ()) -> SnapshotSummary | None:
    """Maak een presentatieklaar overzicht zonder ruwe dictionaries of fouttekst."""
    if snapshot is None:
        return None

    checked = None if snapshot.routes_checked is None else set(snapshot.routes_checked)
    prior = None if snapshot.routes_with_prior_data is None else set(snapshot.routes_with_prior_data)
    busy = set(busy_routes)
    model_count = len(snapshot.models)
    has_displayable_data = None if prior is None and not snapshot.models else bool(snapshot.models) or bool(prior)

    checked_all = checked is not None and all(route in checked for route in ROUTES)
    healthy = all(snapshot.routes_ok.get(route) is True for route in ROUTES) and not any(snapshot.routes_error.values())
    full_fresh = checked_all and healthy
    timestamp = _format_timestamp(snapshot.ts)
    timestamp_detail = _format_timestamp(snapshot.ts, full=True)
    prefix = "Bijgewerkt" if full_fresh else "Laatste controle"
    model_noun = "model" if model_count == 1 else "modellen"
    headline = f"{prefix}: {timestamp} · {model_count} {model_noun}"

    if full_fresh:
        detail = "" if model_count else "Geen modellen gevonden in de laatste momentopname."
    elif prior:
        detail = "Sommige gegevens kunnen ouder zijn."
    elif prior is not None:
        detail = "Er zijn geen eerdere routegegevens meegedragen in deze momentopname."
    else:
        detail = "Gegevens kunnen ontbreken of ouder zijn."

    routes = [_route_status(snapshot, route, checked, prior, busy, timestamp_detail) for route in ROUTES]
    return SnapshotSummary(headline, detail, model_count, routes, has_displayable_data, timestamp_detail)


def collector_failure_message(exit_code: int, has_displayable_data: bool | None) -> str:
    prefix = f"Verversen mislukt (foutcode {exit_code})."
    if has_displayable_data is True:
        return prefix + " De beschikbare gegevens blijven zichtbaar; sommige kunnen ouder zijn. Kies ‘Verversen’ om opnieuw te proberen."
    if has_displayable_data is False:
        return prefix + " Er zijn geen weergavegegevens in deze momentopname. Controleer de installatie en probeer het opnieuw."
    return prefix + " Gegevens kunnen ontbreken of ouder zijn. Controleer de installatie en het log van de betreffende run."


def collector_unavailable_message() -> str:
    return "Verversen is niet beschikbaar: de collector ontbreekt. Beschikbare gegevens blijven zichtbaar, als die er zijn. Controleer de installatie."


def collector_busy_message() -> str:
    return "Nieuwe gegevens ophalen… De huidige gegevens blijven zichtbaar, als die er zijn."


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

    detail = "route_recovery" if event.detail == "route_recovery" else ""
    if event.event == "price_changed":
        try:
            parsed = _json.loads(event.detail)
            if not isinstance(parsed, dict):
                raise ValueError("price detail is geen object")
            old, new = parsed.get("old"), parsed.get("new")
            if not isinstance(old, dict) or not isinstance(new, dict):
                raise ValueError("price old/new is geen object")
            parts = []
            for field, label in (("input", "in"), ("output", "uit"), ("cached_input", "cache")):
                o, n = old.get(field), new.get(field)
                if o != n and not (o is None and n is not None):
                    if any(not valid_price_number(v, allow_none=False) for v in (o, n)):
                        raise ValueError("niet-numerieke prijs")
                    currencies = (old.get("currency") or "USD", new.get("currency") or "USD")
                    if any(not valid_price_currency(c) for c in currencies):
                        raise ValueError("onbekende valuta")
                    old_symbol = _currency_symbol(currencies[0])
                    new_symbol = _currency_symbol(currencies[1])
                    parts.append(f"{label}: {old_symbol}{o} → {new_symbol}{n}")
            detail = ", ".join(parts) if parts else "prijs"
        except (ValueError, TypeError, AttributeError):
            detail = "prijsdetails onleesbaar"
    return f"{event.ts[:19]}  [{event.route}] {event.event}  {event.model}  {detail}".rstrip()


_PUBLISHER_NAMES = {"mistral": "Mistral", "zai": "Z.ai", "deepseek": "DeepSeek"}
_PRICE_METRICS = (("input", "Input"), ("output", "Output"), ("cached_input", "Cached input"))
_TIMELINE_EVENT_TYPES = {"model_new", "model_removed", "price_changed", "route_up", "route_down"}


def model_initials(name: str, model_id: str) -> str:
    """Leid korte, deterministische initialen af uit een label of model-ID."""
    tokens = re.findall(r"\w+", name or model_id, flags=re.UNICODE)
    if not tokens:
        return "?"
    if len(tokens) == 1:
        return tokens[0][:2].upper()[:2]
    return "".join(token[0] for token in tokens[:2]).upper()[:2]


def _display_info(info: ModelInfo, snapshot: Snapshot | None) -> tuple[ModelInfo, ModelInfo | None]:
    current = snapshot.models.get(info.id) if snapshot else None
    return current or info, current


def _publisher_name(catalog: dict[str, Any]) -> str:
    value = catalog.get("publisher")
    if not isinstance(value, str) or not value.strip():
        return "Uitgever onbekend"
    return _PUBLISHER_NAMES.get(value.strip().lower(), value.strip().capitalize())


def _context_text(catalog: dict[str, Any]) -> str:
    value = catalog.get("max_context_length")
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return "Context: niet bekend"
    return f"Context: {value:,}".replace(",", ".") + " tokens"


def _capability_text(catalog: dict[str, Any], key: str, label: str) -> str:
    value = catalog.get(key)
    if value is True:
        return f"{label}: ja"
    if value is False:
        return f"{label}: nee"
    return f"{label}: niet bekend"


def _reasoning_text(catalog: dict[str, Any]) -> str:
    levels = catalog.get("reasoning")
    if levels is None:
        return "Reasoning: niet bekend"
    if not isinstance(levels, list) or not all(isinstance(level, str) for level in levels):
        return "Reasoning: niet bekend"
    if not levels:
        return "Reasoning: nee"
    return "Reasoning: " + ", ".join(levels)


def _detail_prices(info: ModelInfo) -> list[DetailPrice]:
    price = info.price if isinstance(info.price, dict) else {}
    result = []
    for metric, _label in _PRICE_METRICS:
        value = price.get(metric)
        valid = valid_price_number(value, allow_none=True)
        raw_currency = price.get("currency") or "USD"
        currency = raw_currency.upper() if isinstance(raw_currency, str) else ""
        if not valid_price_currency(currency):
            currency = "Onbekend"
        display = _fmt_price(value, currency) if valid and currency != "Onbekend" else ""
        result.append(DetailPrice(
            metric=metric,
            value=float(value) if valid and value is not None else None,
            currency=currency,
            display=display or "Niet bekend",
        ))
    return result


def _ordered_model_events(
    info: ModelInfo,
    events: list[HistoryEvent],
    *,
    include_routes: bool = False,
) -> list[HistoryEvent]:
    dated = []
    undated = []
    for index, event in enumerate(events):
        route_event = (
            include_routes
            and not event.model
            and event.route in info.routes
            and event.event in ("route_up", "route_down")
        )
        if event.model != info.id and not route_event:
            continue
        parsed = parse_ts(event.ts)
        if parsed is None:
            undated.append(event)
        else:
            dated.append((parsed, index, event))
    dated.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [event for _parsed, _index, event in dated] + undated


def _event_texts(info: ModelInfo, events: list[HistoryEvent]) -> list[str]:
    known = [event for event in events if event.event in _TIMELINE_EVENT_TYPES]
    return [fmt_event(event) for event in _ordered_model_events(info, known)[:5]]


def _graph_value(detail: dict[str, Any], metric: str) -> float | None:
    value = detail.get(metric)
    if not valid_price_number(value, allow_none=False) or value <= 0:
        return None
    return float(value)


def _graph_currency(detail: dict[str, Any]) -> str | None:
    value = detail.get("currency") or "USD"
    if not isinstance(value, str):
        return None
    currency = value.upper()
    return currency if valid_price_currency(currency) else None


def _price_event_parts(event: HistoryEvent, metric: str) -> tuple[Any, Any, str | None, str | None]:
    import json as _json

    try:
        parsed = _json.loads(event.detail)
        old, new = parsed.get("old"), parsed.get("new")
        if not isinstance(old, dict) or not isinstance(new, dict):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Onleesbaar prijsevent overgeslagen.") from None
    return old.get(metric), new.get(metric), _graph_currency(old), _graph_currency(new)


def _route_name(route: str) -> str:
    return ROUTE_LABELS.get(route, "Onbekende route")


def _price_timeline_event(event: HistoryEvent) -> tuple[str, str, str]:
    import json as _json

    try:
        parsed = _json.loads(event.detail)
        old, new = parsed.get("old"), parsed.get("new")
        if not isinstance(old, dict) or not isinstance(new, dict):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return "price_change", "Prijs gewijzigd", "Details niet beschikbaar"
    old_currency, new_currency = _graph_currency(old), _graph_currency(new)
    if old_currency is None or new_currency is None:
        return "price_change", "Prijs gewijzigd", "Details niet beschikbaar"
    if old_currency != new_currency:
        return "currency", "Valuta gewijzigd", f"{old_currency} → {new_currency}"

    parts = []
    directions = set()
    observation_only = False
    removed_only = False
    for metric, label in _PRICE_METRICS:
        raw_old, raw_new = old.get(metric), new.get(metric)
        old_value, new_value = _graph_value(old, metric), _graph_value(new, metric)
        if (raw_old is not None and old_value is None) or (raw_new is not None and new_value is None):
            return "price_change", "Prijs gewijzigd", "Details niet beschikbaar"
        if old_value is None and new_value is None:
            continue
        if old_value is None:
            observation_only = True
            parts.append(f"{label}: {_fmt_price(new_value, new_currency)}")
            continue
        if new_value is None:
            removed_only = True
            parts.append(f"{label}: niet meer bekend")
            continue
        if old_value == new_value:
            continue
        parts.append(f"{label}: {_fmt_price(old_value, new_currency)} → {_fmt_price(new_value, new_currency)}")
        if new_value < old_value:
            directions.add("down")
        elif new_value > old_value:
            directions.add("up")

    detail = "; ".join(parts)
    if not parts:
        return "price_change", "Prijs gewijzigd", "Details niet beschikbaar"
    if len(directions) == 1 and not observation_only and not removed_only:
        direction = next(iter(directions))
        if direction == "down":
            return "price_down", "Prijs gedaald", detail
        if direction == "up":
            return "price_up", "Prijs gestegen", detail
    if observation_only and not removed_only and not directions:
        return "price_change", "Nieuwe prijs waargenomen", detail
    if removed_only and not observation_only and not directions:
        return "price_change", "Prijs niet meer bekend", detail
    return "price_change", "Prijs gewijzigd", detail


def build_model_timeline(info: ModelInfo, events: list[HistoryEvent]) -> list[TimelineEvent]:
    """Bouw een veilige, chronologische tijdlijn voor één model en zijn routes."""
    relevant = [event for event in events if event.event in _TIMELINE_EVENT_TYPES]
    result = []
    for event in _ordered_model_events(info, relevant, include_routes=True):
        if event.event == "price_changed":
            kind, text, detail = _price_timeline_event(event)
        else:
            kind = event.event
            if event.event == "model_new":
                text = "Model toegevoegd"
            elif event.event == "model_removed":
                text = "Model verwijderd"
            elif event.event == "route_up":
                text = "Route hersteld" if event.detail == "route_recovery" else "Route beschikbaar"
            else:
                text = "Route niet beschikbaar"
            detail = f"Route: {_route_name(event.route)}"
        result.append(TimelineEvent(
            event_id=event.id,
            ts=event.ts,
            display_ts=_format_timestamp(event.ts, full=True),
            kind=kind,
            text=text,
            detail=detail,
        ))
    return result


def _new_price_series(metric: str, currency: str) -> PriceSeries:
    return PriceSeries(
        metric=metric,
        currency=currency,
        points=[],
        status="no_data",
        baseline_value=None,
        current_value=None,
        absolute_delta=None,
        percent_delta=None,
        start_ts="",
        end_ts="",
        is_current=False,
        baseline_estimated=False,
        gap_after=False,
    )


def build_price_history(
    info: ModelInfo,
    events: list[HistoryEvent],
    snapshot: Snapshot | None,
    metric: str = "input",
) -> PriceHistory:
    """Bouw prijsreeksen per valuta met stappen, observaties en expliciete gaps."""
    if metric not in {key for key, _label in _PRICE_METRICS}:
        raise ValueError(f"onbekende prijsmetric: {metric}")
    display_info, current = _display_info(info, snapshot)
    history = PriceHistory(metric=metric, series=[], warnings=[])
    groups: dict[str, PriceSeries] = {}
    event_groups: set[str] = set()
    gap_pending = False

    def warn(message: str, *, gap: bool = True) -> None:
        nonlocal gap_pending
        if message not in history.warnings:
            history.warnings.append(message)
        if gap:
            gap_pending = True

    def get_group(currency: str) -> PriceSeries:
        if currency not in groups:
            groups[currency] = _new_price_series(metric, currency)
        return groups[currency]

    def add_point(series: PriceSeries, ts: str, value: float, kind: str, gap: bool) -> None:
        series.points.append(PricePoint(ts, float(value), metric, series.currency, kind, gap))
        series.gap_after = False
        if kind == "current":
            series.has_observation = True
        else:
            event_groups.add(series.currency)

    relevant = [event for event in events if event.event == "price_changed" and event.model == display_info.id]
    dated = []
    for event in relevant:
        parsed = parse_ts(event.ts)
        if parsed is None:
            warn("Een prijsevent zonder geldige timestamp is overgeslagen; gappositie is onbekend.")
        else:
            dated.append((parsed, event.ts, event))
    dated.sort(key=lambda item: (item[0], item[1]))

    for _parsed, ts, event in dated:
        try:
            old_value, new_value, old_currency, new_currency = _price_event_parts(event, metric)
        except ValueError as exc:
            warn(str(exc))
            continue
        if old_currency is None or new_currency is None:
            warn("Valuta ontbreekt of is ongeldig; prijsevent overgeslagen.")
            continue
        old_value = _graph_value({metric: old_value}, metric)
        new_value = _graph_value({metric: new_value}, metric)

        if old_currency != new_currency:
            warn(f"Valuta gewijzigd van {old_currency} naar {new_currency}; reeksen zijn gesplitst.")
            old_group = get_group(old_currency)
            if old_value is not None:
                kind = "baseline" if not old_group.points else "change"
                add_point(old_group, ts, old_value, kind, gap_pending)
            old_group.gap_after = True
            new_group = get_group(new_currency)
            if new_value is not None:
                add_point(new_group, ts, new_value, "change", True)
                gap_pending = False
            else:
                warn("Nieuwe prijs ontbreekt of is ongeldig na een valutawissel.")
                new_group.gap_after = True
                gap_pending = True
            continue

        group = get_group(new_currency)
        point_gap = gap_pending
        if old_value is None and new_value is not None:
            point_gap = True
            if not group.points:
                group.baseline_estimated = True
                warn("Basis ontbreekt; delta start bij eerste geldige wijziging.", gap=False)
            else:
                warn("Oude prijs ontbreekt of is ongeldig; gap gemarkeerd.")
        if not group.points and old_value is not None:
            add_point(group, ts, old_value, "baseline", point_gap)
            point_gap = False
        if new_value is not None:
            add_point(group, ts, new_value, "change", point_gap or gap_pending)
            gap_pending = False
        else:
            warn("Nieuwe prijs ontbreekt of is ongeldig; gap gemarkeerd.")
            group.gap_after = True
            gap_pending = True

    current_price = display_info.price if isinstance(display_info.price, dict) else {}
    current_value = _graph_value(current_price, metric)
    current_currency = _graph_currency(current_price)
    observed_ts = display_info.last_seen or (snapshot.ts if snapshot else "")
    if not observed_ts:
        warn("Observatietijd voor de actuele prijs ontbreekt.")

    for series in groups.values():
        if current_value is None or current_currency is None:
            series.gap_after = True
            warn("Actuele prijs of valuta is onbekend.", gap=False)
            continue
        if current_currency != series.currency:
            series.gap_after = True
            warn("Actuele valuta wijkt af van de reeks.", gap=False)
            continue
        last = series.points[-1] if series.points else None
        if last is not None and last.ts == observed_ts and last.value == current_value:
            series.has_observation = True
            series.is_current = current is not None
            continue
        gap = gap_pending or (last is not None and last.value != current_value)
        if last is not None and last.value != current_value:
            warn("Actuele prijs wijkt af zonder price_changed-event.")
        add_point(series, observed_ts, current_value, "current", gap)
        gap_pending = False
        series.is_current = current is not None

    if current_value is not None and current_currency is not None and current_currency not in groups:
        had_groups = bool(groups)
        series = get_group(current_currency)
        add_point(series, observed_ts, current_value, "current", had_groups)
        series.is_current = current is not None
        if had_groups:
            warn("Actuele valuta start een nieuwe reeks.", gap=False)
    elif not groups:
        get_group(current_currency or "Onbekend")
        warn("Geen bruikbare prijsdata voor deze metric.", gap=False)

    if gap_pending:
        for series in groups.values():
            series.gap_after = True

    for series in groups.values():
        points = series.points
        series.baseline_value = points[0].value if points else None
        series.current_value = points[-1].value if points else None
        series.start_ts = points[0].ts if points else ""
        series.end_ts = points[-1].ts if points else ""
        if series.baseline_value is not None and series.current_value is not None:
            series.absolute_delta = series.current_value - series.baseline_value
            if series.baseline_value > 0:
                series.percent_delta = series.absolute_delta / series.baseline_value * 100
        if not points:
            series.status = "no_data"
        elif series.has_gaps or series.baseline_estimated or history.warnings:
            series.status = "partial"
        elif series.currency not in event_groups and len(points) == 1 and points[0].kind == "current":
            series.status = "no_changes"
        else:
            series.status = "ok"

    history.series = [groups[currency] for currency in sorted(groups)]
    return history


LATENCY_STALE_SECONDS = 7 * 24 * 60 * 60
LATENCY_LABEL_LIMIT = 40


def _bounded_latency_text(text: str) -> str:
    return text if len(text) <= LATENCY_LABEL_LIMIT else text[: LATENCY_LABEL_LIMIT - 1] + "…"


def _latency_mantissa(digits) -> str:
    mantissa = str(digits[0])
    rest = "".join(str(digit) for digit in digits[1:]).rstrip("0")
    return mantissa + (f".{rest}" if rest else "")


def _fixed_latency_length(parts) -> int:
    digits_length = len(parts.digits)
    exponent = parts.exponent
    if exponent >= 0:
        return parts.sign + digits_length + exponent
    point = digits_length + exponent
    if point > 0:
        return parts.sign + digits_length + 1
    return parts.sign + 2 - exponent


def _format_latency_decimal(value: Decimal, prefix: str = "") -> str:
    parts = value.as_tuple()
    digits = parts.digits
    if not any(digits):
        return prefix + "0"
    if _fixed_latency_length(parts) + len(prefix) <= LATENCY_LABEL_LIMIT:
        return _bounded_latency_text(prefix + format(value, "f"))
    adjusted = value.adjusted()
    end = len(digits)
    while end > 1 and digits[end - 1] == 0:
        end -= 1
    exponent = f"e{adjusted}"
    sign = "-" if parts.sign else ""
    exact_length = len(prefix) + len(sign) + end + (1 if end > 1 else 0) + len(exponent)
    if exact_length <= LATENCY_LABEL_LIMIT:
        return f"{prefix}{sign}{_latency_mantissa(digits[:end])}{exponent}"
    budget = LATENCY_LABEL_LIMIT - len(prefix) - len(sign) - len(exponent) - 1
    if budget < 1:
        return _bounded_latency_text(f"{prefix}{sign}…{exponent}")
    digit_count = min(end, max(1, budget - 1))
    mantissa = _latency_mantissa(digits[:digit_count])
    return f"{prefix}{sign}{mantissa}…{exponent}"


def _latency_metric(label: str, median: LatencyMedian) -> LatencyMetricDetail:
    if median.error:
        display = "Niet beschikbaar"
    elif median.value is None:
        display = "Niet bekend"
    else:
        display = _format_latency_decimal(median.value)
    return LatencyMetricDetail(label, display, median.count, median.error)


def _latency_group_detail(group: LatencyGroup) -> LatencyGroupDetail:
    return LatencyGroupDetail(
        route=group.route,
        metric_scope=group.metric_scope,
        protocol_id=group.protocol_id,
        model_version=group.model_version,
        sample_count=group.sample_count,
        latest_measured_at=group.samples[-1].measured_at,
        metrics=[
            _latency_metric("TTFT (s)", group.ttft_s),
            _latency_metric("Eerste output (s)", group.first_output_s),
            _latency_metric("Totaal (s)", group.total_s),
            _latency_metric("Tokens/s", group.tokens_per_s),
        ],
    )


def _latency_sample_detail(sample: LatencyMeasurement) -> LatencySampleDetail:
    if sample.tokens_estimated is True:
        marker, provenance = "~", "geschat"
    elif sample.tokens_estimated is None:
        marker, provenance = "?", "onbekend"
    else:
        marker, provenance = "", "exact"
    metrics = []
    if sample.status == "ok":
        values = (
            ("TTFT (s)", sample.ttft_s, ""),
            ("Eerste output (s)", sample.first_output_s, ""),
            ("Totaal (s)", sample.total_s, ""),
            ("Tokens/s", sample.tokens_per_s, marker),
        )
        for label, value, value_marker in values:
            display = _format_latency_decimal(value, value_marker) if value is not None else "Niet bekend"
            metrics.append(LatencyMetricDetail(label, display, None))
    tokens = "Niet bekend"
    if sample.tokens is not None:
        tokens = _bounded_latency_text(f"{marker}{sample.tokens}")
    return LatencySampleDetail(
        sample.measured_at,
        sample.route,
        sample.metric_scope,
        sample.protocol_id,
        sample.model_version,
        sample.status,
        sample.error,
        metrics,
        tokens,
        provenance,
    )


def build_latency_detail(imported: LatencyImport, model_id: str, now: datetime) -> LatencyDetail:
    """Bouw een gewhitelist latency-presentatie voor één model."""
    if imported.status == "missing":
        return LatencyDetail("missing", "", False, "Geen latency-import gevonden.")
    if imported.status == "invalid":
        return LatencyDetail("invalid", "", False, "Latency-import onleesbaar.")
    imported_at = parse_ts(imported.imported_at or "")
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    try:
        now_utc = now.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        raise ValueError("ongeldige now") from None
    stale = imported_at is not None and (now_utc - imported_at).total_seconds() > LATENCY_STALE_SECONDS
    message = "Latency-import is ouder dan 7 dagen." if stale else ""
    aggregated = aggregate_latency(imported.measurements)
    groups = [_latency_group_detail(group) for group in aggregated.groups if group.model == model_id]
    samples = [
        _latency_sample_detail(sample)
        for sample in aggregated.unaggregated
        if sample.model == model_id
    ]
    errors = [
        _latency_sample_detail(sample)
        for sample in imported.measurements
        if sample.model == model_id and sample.status == "error"
    ]
    return LatencyDetail("ok", imported.imported_at or "", stale, message, groups, samples, errors)


BUDGET_ROUTE_LABELS = {"api": "API", "vibe": "Vibe"}
BUDGET_STALE_AFTER = timedelta(days=1)
BUDGET_LOW_FRACTION = Decimal("0.10")


@dataclass
class BudgetRouteSummary:
    route: str
    label: str
    available: bool
    headline: str  # bv. "Rest 12.32 EUR van 25.50 EUR" of "Niet beschikbaar."
    details: list[str]  # bv. ["Gebruikt 13.18 EUR · 51.7%", "Reset: 1 jan 2027 · 01:00 CET · PAYG uit"]
    warning: str


@dataclass
class BudgetSummary:
    status: str  # "ok" | "missing" | "invalid"
    message: str
    currency: str | None
    checked_at: str | None
    updated_at: str | None
    stale: bool
    routes: list[BudgetRouteSummary]


def _budget_money(value: Decimal | None, currency: str | None) -> str:
    """Bedrag consistent op centen; percentage apart op 1 decimaal."""
    if value is None:
        return "onbekend"
    quantized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{quantized} {currency}" if currency else f"{quantized} (valuta onbekend)"


def _budget_percent(value: Decimal | None) -> str:
    if value is None:
        return "onbekend"
    return f"{value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


def build_budget_summary(
    state: BudgetState,
    now: datetime,
    *,
    low_fraction: Decimal = BUDGET_LOW_FRACTION,
    stale_after: timedelta = BUDGET_STALE_AFTER,
) -> BudgetSummary:
    """Pure presentatie van budgetstate; geen raw JSON of credentialdata."""
    if state.status == "missing":
        return BudgetSummary("missing", "Geen budgetdata gevonden (budget.json ontbreekt).", None, None, None, False, [])
    if state.status == "invalid":
        return BudgetSummary("invalid", f"Budgetstate onleesbaar ({state.error or 'invalid_state'}).", None, None, None, False, [])
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    updated = parse_ts(state.updated_at) if state.updated_at else None
    try:
        stale = updated is None or (now.astimezone(timezone.utc) - updated) > stale_after
    except (OverflowError, ValueError):
        stale = True
    messages = []
    if state.error:
        messages.append(f"Laatste check gaf foutcode '{state.error}'.")
    if stale:
        messages.append("Data is verouderd (of nooit succesvol geschreven).")
    routes: list[BudgetRouteSummary] = []
    for route in state.routes:
        label = BUDGET_ROUTE_LABELS.get(route.route, route.route)
        if route.status != "ok":
            routes.append(BudgetRouteSummary(route.route, label, False, "Niet beschikbaar.", [], ""))
            continue
        headline = f"Rest {_budget_money(route.remaining, state.currency)} van {_budget_money(route.initial, state.currency)}"
        reset = _format_timestamp(route.reset_at, full=True) if route.reset_at else "Resetmoment onbekend"
        payg = {True: "PAYG aan", False: "PAYG uit"}.get(route.payg_enabled, "PAYG onbekend")
        details = [
            f"Gebruikt {_budget_money(route.used, state.currency)} · {_budget_percent(route.usage_percentage)}",
            f"Reset: {reset} · {payg}",
        ]
        warning = ""
        if (
            route.payg_enabled is False
            and route.initial is not None
            and route.remaining is not None
            and route.initial > 0
            and route.remaining < low_fraction * route.initial
        ):
            warning = "Lage rest zonder PAYG: een 402-melding is mogelijk vóór de reset."
        routes.append(BudgetRouteSummary(route.route, label, True, headline, details, warning))
    return BudgetSummary("ok", " ".join(messages), state.currency, state.checked_at, state.updated_at, stale, routes)


def dump_budget(summary: BudgetSummary) -> str:
    """Platte tekst voor --dump-budget (headless/CI)."""
    lines = ["Budget:", f"  Status: {summary.message or 'Actueel.'}"]
    if summary.status != "ok":
        return "\n".join(lines)
    lines.append(f"  Valuta: {summary.currency or 'onbekend'}")
    checked = _format_timestamp(summary.checked_at, full=True) if summary.checked_at else "onbekend"
    updated = _format_timestamp(summary.updated_at, full=True) if summary.updated_at else "nooit"
    lines.append(f"  Laatste check: {checked}")
    lines.append(f"  Laatste succesvolle write: {updated}")
    if summary.stale:
        lines.append("  Verouderd: ja")
    for route in summary.routes:
        lines.append(f"  {route.label}: {route.headline}")
        for detail in route.details:
            lines.append(f"    {detail}")
        if route.warning:
            lines.append(f"    Waarschuwing: {route.warning}")
    return "\n".join(lines)


def _dump_latency_sample(sample: LatencySampleDetail, heading: str) -> list[str]:
    version = sample.model_version or "onbekend"
    lines = [
        f"  {heading}: {_format_timestamp(sample.measured_at, full=True)} · "
        f"{sample.route}/{sample.metric_scope}/{sample.protocol_id}/versie {version}"
    ]
    if sample.error:
        lines.append(f"    Code: {sample.error}")
    for metric in sample.metrics:
        lines.append(f"    {metric.label}: {metric.display}")
    lines.append(f"    Tokens: {sample.tokens}")
    lines.append(f"    Provenance: {sample.provenance}")
    return lines


def dump_latency_detail(detail: LatencyDetail) -> list[str]:
    """Platte tekst voor latency, met expliciete statussen en meetcontext."""
    lines = ["Latency:"]
    if detail.imported_at:
        lines.append(f"  Import: {_format_timestamp(detail.imported_at, full=True)}")
    if detail.message:
        lines.append(f"  {detail.message}")
    if detail.status != "ok":
        return lines
    if not detail.groups and not detail.samples and not detail.errors:
        lines.append("  Geen latency-metingen voor dit model.")
    for group in detail.groups:
        latest = _format_timestamp(group.latest_measured_at, full=True)
        lines.append(
            f"  Groep {group.route}/{group.metric_scope}/{group.protocol_id}/{group.model_version}: "
            f"{group.sample_count} samples; laatste meting {latest}"
        )
        for metric in group.metrics:
            error = f" ({metric.error})" if metric.error else ""
            lines.append(f"    {metric.label}: {metric.display} (n={metric.count}){error}")
    for sample in detail.samples:
        lines.extend(_dump_latency_sample(sample, "Unaggregated (aliasversie onbekend)"))
    for sample in detail.errors:
        lines.extend(_dump_latency_sample(sample, "Error-meting"))
    return lines


def build_model_detail(
    info: ModelInfo,
    lifespan: LifespanRow | None,
    events: list[HistoryEvent],
    snapshot: Snapshot | None,
    latency: LatencyDetail | None = None,
) -> ModelDetail:
    """Bouw een gewhitelist presentatiemodel uit lokale snapshot- en historydata."""
    display_info, current = _display_info(info, snapshot)
    catalog = display_info.catalog if isinstance(display_info.catalog, dict) else {}
    label = catalog.get("label")
    name = label.strip() if isinstance(label, str) and label.strip() else display_info.id
    description = catalog.get("description")
    if not isinstance(description, str) or not description.strip():
        description = "Geen beschrijving beschikbaar."
    else:
        description = description.strip()
    summary = build_snapshot_summary(snapshot)
    statuses = {status.route: status for status in summary.routes} if summary else {}
    current_routes = set(current.routes) if current else set()
    routes = [
        ModelRouteDetail(
            route=route,
            label=ROUTE_LABELS[route],
            present=None if snapshot is None else route in current_routes,
            status=statuses.get(route),
        )
        for route in ROUTES
    ]
    status = "onbekend" if snapshot is None else "actief" if current is not None else "verdwenen"
    return ModelDetail(
        model_id=display_info.id,
        name=name,
        initials=model_initials(name, display_info.id),
        publisher=_publisher_name(catalog),
        description=description,
        context=_context_text(catalog),
        capabilities=[
            _capability_text(catalog, "vision", "Vision"),
            _capability_text(catalog, "function_calling", "Tools"),
            _reasoning_text(catalog),
        ],
        prices=_detail_prices(display_info),
        routes=routes,
        lifespan=lifespan,
        status=status,
        recommended=catalog.get("recommended") is True,
        summary=summary,
        events=_event_texts(display_info, events),
        price_history=[
            build_price_history(display_info, events, snapshot, metric)
            for metric, _label in _PRICE_METRICS
        ],
        timeline=build_model_timeline(display_info, events),
        latency=latency,
    )


def dump_model_detail(detail: ModelDetail) -> str:
    """Platte tekst voor één model, inclusief prijsreeksen en tijdlijn."""
    lines = [
        detail.name,
        f"Model-ID: {detail.model_id}",
        f"Publisher: {detail.publisher}",
        f"Status: {detail.status}",
        detail.description,
        detail.context,
        *detail.capabilities,
        "Prijzen per Mtok:",
    ]
    for price in detail.prices:
        lines.append(f"  {price.metric}: {price.display} ({price.currency})")
    lines.append("Routes:")
    for route in detail.routes:
        if route.present is None:
            presence = "onbekend"
        else:
            presence = "aanwezig" if route.present else "niet aanwezig"
        status = route.status.label if route.status else "Status onbekend"
        lines.append(f"  {route.label}: {presence}; {status}")
    if detail.lifespan is not None:
        row = detail.lifespan
        lines.append("Levensduur:")
        lines.append(f"  Eerste: {_format_timestamp(row.first_seen, full=True)}")
        lines.append(f"  Laatste: {_format_timestamp(row.last_seen, full=True)}")
        lines.append(f"  Duur: {row.duration_text() or 'Niet bekend'}")
        lines.append(f"  # nieuw: {row.appearances}; # weg: {row.removals}; flapping: {row.flapping}")
        for route in detail.routes:
            timestamp = row.route_first.get(route.route, "")
            value = _format_timestamp(timestamp, full=True) if timestamp else "Niet bekend"
            lines.append(f"  Eerst op {route.label}: {value}")
    if detail.summary is not None:
        lines.append(detail.summary.headline)
        if detail.summary.detail:
            lines.append(detail.summary.detail)
    for history in detail.price_history:
        lines.append(f"Prijsverloop {history.metric}:")
        for warning in history.warnings:
            lines.append(f"  Let op: {warning}")
        if not history.series:
            lines.append("  Geen prijsreeksen.")
        for series in history.series:
            lines.append(f"  {series.currency}: {format_price_series_summary(series, history.metric)}")
            for point in series.points:
                gap = " [gap]" if point.gap_before else ""
                lines.append(
                    f"    {_format_timestamp(point.ts, full=True)} · "
                    f"{_point_kind_label(point.kind)} · {_fmt_price(point.value, series.currency)}{gap}"
                )
            if series.gap_after:
                lines.append("    … gap aan het einde van de reeks")
    if detail.latency is not None:
        lines.extend(dump_latency_detail(detail.latency))
    lines.append("Tijdlijn:")
    if not detail.timeline:
        lines.append("  Geen events voor dit model in de bewaarde historie.")
    for event in detail.timeline:
        detail_text = f" · {event.detail}" if event.detail else ""
        lines.append(f"  {event.display_ts} · {event.text}{detail_text}")
    return "\n".join(lines)


def dump_text(
    snapshot: Snapshot,
    history: list[HistoryEvent],
    route: str | None = None,
    previous: Snapshot | None = None,
) -> str:
    """Platte tekstweergave (--dump / CI)."""
    rows = build_rows(snapshot, history, route=route, previous=previous)
    summary = build_snapshot_summary(snapshot)
    if summary is None:
        return "Geen actuele gegevens beschikbaar."
    lines = [summary.headline]
    if summary.detail:
        lines.append(summary.detail)
    lines.append("  ".join(status.label for status in summary.routes))
    if route:
        lines.append(f"Route-filter: {route}")
    lines.extend([
        "",
        f"{'MODEL':<34} {'ROUTES':<16} {'STATUS':<10} {'SINDS':<11} {'CTX':<8} {'PRIJS IN':<12} {'PRIJS UIT':<12} CAPS",
    ])
    for row in rows:
        status = "★ nieuw" if row.is_new else ("✕ weg" if row.removed else "")
        lines.append(
            f"{row.model:<34} {row.routes:<16} {status:<10} {row.first_seen:<11} "
            f"{row.context:<8} {row.price_in:<12} {row.price_out:<12} {row.capabilities}"
        )
    return "\n".join(lines)
