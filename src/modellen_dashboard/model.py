"""Datamodel: ModelInfo, Snapshot, HistoryEvent.

Contracten staan in docs/ARCHITECTURE.md — bij wijziging dit bestand én die doc mee updaten.

Schema v2 (2026-12-20, na nano-review): per-route first_seen (route_first_seen),
detectie-venster (Snapshot.prev_ts, HistoryEvent.window), stabiel event-ID.
v1-snapshots worden gracieus gemigreerd bij het laden.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

SNAPSHOT_VERSION = 2


def event_id(ts: str, route: str, event: str, model: str) -> str:
    """Stabiel event-ID: hash van de kernvelden (exclusief detail)."""
    raw = f"{ts}|{route}|{event}|{model}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


@dataclass
class ModelInfo:
    """Eén model-ID zoals gezien over alle routes heen."""

    id: str
    routes: list[str] = field(default_factory=list)  # subset van ("catalog", "api", "oidc")
    first_seen: str = ""  # ISO-ts van eerste snapshot waarin hij voorkwam (willekeurige route)
    route_first_seen: dict[str, str] = field(default_factory=dict)  # v2: route → ts
    last_seen: str = ""
    catalog: dict[str, Any] | None = None  # curated catalogus-entry (label, ctx, vision, ...)
    price: dict[str, Any] | None = None  # {input, output, cached_input, currency, source, updated}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "routes": sorted(self.routes),
            "first_seen": self.first_seen,
            "route_first_seen": dict(sorted(self.route_first_seen.items())),
            "last_seen": self.last_seen,
            "catalog": self.catalog,
            "price": self.price,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelInfo":
        if not isinstance(data, dict) or "id" not in data:
            raise ValueError("ongeldige model-entry")
        routes = data.get("routes", [])
        route_first_seen = data.get("route_first_seen", {})
        catalog, price = data.get("catalog"), data.get("price")
        if not isinstance(routes, list) or not all(isinstance(route, str) for route in routes):
            raise ValueError("ongeldige model-routes")
        if not isinstance(route_first_seen, dict) or not all(
            isinstance(route, str) and isinstance(ts, str) for route, ts in route_first_seen.items()
        ):
            raise ValueError("ongeldige route_first_seen")
        if catalog is not None:
            if not isinstance(catalog, dict):
                raise ValueError("ongeldige catalogus-entry")
            if "label" in catalog and not isinstance(catalog["label"], str):
                raise ValueError("ongeldig catalogus-label")
            if "aliases" in catalog and (
                not isinstance(catalog["aliases"], list)
                or not all(isinstance(alias, str) for alias in catalog["aliases"])
            ):
                raise ValueError("ongeldige catalogus-aliassen")
            reasoning = catalog.get("reasoning")
            if reasoning is not None and (
                not isinstance(reasoning, list) or not all(isinstance(level, str) for level in reasoning)
            ):
                raise ValueError("ongeldige reasoning")
        if price is not None:
            if not isinstance(price, dict):
                raise ValueError("ongeldige prijs-entry")
            for key in ("input", "output", "cached_input"):
                value = price.get(key)
                if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                    raise ValueError("ongeldige prijswaarde")
            if price.get("currency") is not None and not isinstance(price.get("currency"), str):
                raise ValueError("ongeldige valuta")
        return cls(
            id=str(data["id"]),
            routes=list(routes),
            first_seen=str(data.get("first_seen", "")),
            route_first_seen=dict(route_first_seen),  # v1: afwezig → leeg
            last_seen=str(data.get("last_seen", "")),
            catalog=catalog,
            price=price,
        )


@dataclass
class Snapshot:
    """Eén momentopname van alle modellen per route."""

    version: int = SNAPSHOT_VERSION
    ts: str = ""
    prev_ts: str = ""  # v2: ts van vorige snapshot (detectie-venster)
    models: dict[str, ModelInfo] = field(default_factory=dict)
    routes_ok: dict[str, bool] = field(default_factory=dict)
    routes_error: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "ts": self.ts,
            "prev_ts": self.prev_ts,
            "models": {mid: m.to_dict() for mid, m in sorted(self.models.items())},
            "routes_ok": self.routes_ok,
            "routes_error": self.routes_error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Snapshot":
        if not isinstance(data, dict):
            raise ValueError("snapshot is geen object")
        version = data.get("version")
        if version not in (1, SNAPSHOT_VERSION):
            raise ValueError(f"onbekende snapshot-versie: {version}")
        models = data.get("models", {})
        routes_ok = data.get("routes_ok", {})
        routes_error = data.get("routes_error", {})
        if not all(isinstance(value, dict) for value in (models, routes_ok, routes_error)):
            raise ValueError("ongeldige snapshot-vorm")
        if not all(isinstance(mid, str) for mid in models):
            raise ValueError("ongeldige model-id")
        if not all(isinstance(route, str) and isinstance(ok, bool) for route, ok in routes_ok.items()):
            raise ValueError("ongeldige routes_ok")
        if not all(isinstance(route, str) and isinstance(error, str) for route, error in routes_error.items()):
            raise ValueError("ongeldige routes_error")
        parsed_models: dict[str, ModelInfo] = {}
        for mid, raw_model in models.items():
            try:
                parsed_models[mid] = ModelInfo.from_dict(raw_model)
            except (ValueError, TypeError, AttributeError):
                continue
        if models and not parsed_models:
            raise ValueError("geen geldige model-entries")
        # v1 → v2 migratie: prev_ts leeg, route_first_seen leeg
        return cls(
            version=SNAPSHOT_VERSION,
            ts=str(data.get("ts", "")),
            prev_ts=str(data.get("prev_ts", "")),
            models=parsed_models,
            routes_ok=dict(routes_ok),
            routes_error=dict(routes_error),
        )


@dataclass
class HistoryEvent:
    """Eén event in het eventlog (new/removed alias, route down/up, price change)."""

    ts: str
    route: str  # "catalog" | "api" | "oidc" | "prices" | "system"
    event: str  # "model_new" | "model_removed" | "route_down" | "route_up" | "price_changed" | ...
    model: str = ""
    detail: str = ""
    id: str = ""  # v2: stabiel event-ID (hash); bij fehlen wordt hij bij from_dict afgeleid
    window: str = ""  # v2: detectie-venster "prev_ts..ts" (leeg bij eerste snapshot)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = event_id(self.ts, self.route, self.event, self.model)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts,
            "route": self.route,
            "event": self.event,
            "model": self.model,
            "detail": self.detail,
            "id": self.id,
            "window": self.window,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HistoryEvent":
        if not isinstance(data, dict):
            raise ValueError("event is geen object")
        return cls(
            ts=str(data.get("ts", "")),
            route=str(data.get("route", "")),
            event=str(data.get("event", "")),
            model=str(data.get("model", "")),
            detail=str(data.get("detail", "")),
            id=str(data.get("id", "")),  # leeg → __post_init__ vult 'm (v1-compat)
            window=str(data.get("window", "")),
        )
