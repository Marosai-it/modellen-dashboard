"""Datamodel: ModelInfo, Snapshot, HistoryEvent.

Contracten staan in docs/ARCHITECTURE.md — bij wijziging dit bestand én die doc mee updaten.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SNAPSHOT_VERSION = 1


@dataclass
class ModelInfo:
    """Eén model-ID zoals gezien over alle routes heen."""

    id: str
    routes: list[str] = field(default_factory=list)  # subset van ("catalog", "api", "oidc")
    first_seen: str = ""  # ISO-ts van eerste snapshot waarin hij voorkwam
    last_seen: str = ""
    catalog: dict[str, Any] | None = None  # curated catalogus-entry (label, ctx, vision, ...)
    price: dict[str, Any] | None = None  # {input, output, cached_input, currency, source, updated}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "routes": sorted(self.routes),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "catalog": self.catalog,
            "price": self.price,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelInfo":
        return cls(
            id=str(data["id"]),
            routes=list(data.get("routes", [])),
            first_seen=str(data.get("first_seen", "")),
            last_seen=str(data.get("last_seen", "")),
            catalog=data.get("catalog"),
            price=data.get("price"),
        )


@dataclass
class Snapshot:
    """Eén momentopname van alle modellen per route."""

    version: int = SNAPSHOT_VERSION
    ts: str = ""
    models: dict[str, ModelInfo] = field(default_factory=dict)
    routes_ok: dict[str, bool] = field(default_factory=dict)
    routes_error: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "ts": self.ts,
            "models": {mid: m.to_dict() for mid, m in sorted(self.models.items())},
            "routes_ok": self.routes_ok,
            "routes_error": self.routes_error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Snapshot":
        if data.get("version") != SNAPSHOT_VERSION:
            raise ValueError(f"onbekende snapshot-versie: {data.get('version')}")
        return cls(
            version=SNAPSHOT_VERSION,
            ts=str(data.get("ts", "")),
            models={mid: ModelInfo.from_dict(m) for mid, m in data.get("models", {}).items()},
            routes_ok=dict(data.get("routes_ok", {})),
            routes_error=dict(data.get("routes_error", {})),
        )


@dataclass
class HistoryEvent:
    """Eén event in het eventlog (new/removed alias, route down/up, price change)."""

    ts: str
    route: str  # "catalog" | "api" | "oidc" | "prices" | "system"
    event: str  # "model_new" | "model_removed" | "route_down" | "route_up" | "price_changed" | ...
    model: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts,
            "route": self.route,
            "event": self.event,
            "model": self.model,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HistoryEvent":
        return cls(
            ts=str(data.get("ts", "")),
            route=str(data.get("route", "")),
            event=str(data.get("event", "")),
            model=str(data.get("model", "")),
            detail=str(data.get("detail", "")),
        )
