"""Modelbronnen per route.

- API-route: standalone (stdlib + env key MISTRAL_BUDGET_KEY/MISTRAL_API_KEY) — werkt zonder Vibe.
- OIDC-route: optioneel, via ~/.local/lib/mistral_route.py (Vibe-interne credential-API).
  Zonder Vibe/mistral_route → ([], melding); de rest van het dashboard blijft werken.
- Catalogus: Vibe's cache-bestand (optioneel; bij ontbreken: leeg met error).
"""
from __future__ import annotations

import http.client
import json
import os
import sys
from pathlib import Path
from typing import Any

CATALOG_CACHE = Path.home() / ".vibe" / "model_catalog_cache.json"
MODEL_WATCH_STATE = Path.home() / ".local" / "state" / "mistral-model-watch" / "models.json"

API_ORIGIN = "api.mistral.ai"

ROUTES = ("catalog", "api", "oidc")


def _mistral_route():
    """Importeer ~/.local/lib/mistral_route.py (optioneel; alleen met Vibe). None als afwezig."""
    lib = str(Path.home() / ".local" / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    try:
        import mistral_route  # noqa: PLC0415

        return mistral_route
    except Exception:
        return None


def catalog_entries(cache_path: Path = CATALOG_CACHE) -> tuple[dict[str, dict[str, Any]], str]:
    """Curated catalogus uit Vibe's cache: ({model_id: entry}, error).

    Merge't alle credential-entries (api-key hash + oidc:v1:...); per entry
    worden label/description/max_context_length/reasoning/vision/recommended
    overgenomen. Leest het bestand read-only. Errors worden NIET stilgeslikt
    (nano-review: een onleesbare cache mag niet routes_ok[catalog]=True opleveren).
    """
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {}, f"{type(exc).__name__}: {exc}"
    merged: dict[str, dict[str, Any]] = {}
    sources: dict[str, list[str]] = {}
    if not isinstance(raw, dict):
        return {}, "onverwacht cacheformaat"
    for key, blob in raw.items():
        payload = blob.get("payload", {}) if isinstance(blob, dict) else {}
        if not isinstance(payload, dict) or not isinstance(payload.get("models", []), list):
            return {}, "onverwacht cacheformaat"
        for m in payload.get("models", []):
            if not isinstance(m, dict):
                return {}, "onverwacht cacheformaat"
            mid = m.get("id")
            if not isinstance(mid, str):
                continue
            params = m.get("parameters") or {}
            caps = m.get("capabilities") or {}
            if not isinstance(params, dict) or not isinstance(caps, dict):
                return {}, "onverwacht cacheformaat"
            entry = {
                "label": m.get("label", mid),
                "description": m.get("description", ""),
                "aliases": m.get("aliases", []),
                "max_context_length": m.get("max_context_length"),
                "reasoning": params.get("reasoning"),
                "temperature": params.get("temperature"),
                "auto_compact_threshold": params.get("auto_compact_threshold"),
                "vision": bool(caps.get("vision")),
                "function_calling": bool(caps.get("function_calling")),
                "recommended": bool(m.get("recommended")),
                "publisher": m.get("publisher"),
            }
            merged[mid] = entry
            sources.setdefault(mid, [])
            if key not in sources[mid]:
                sources[mid].append(key[:16])
    for mid, keys in sources.items():
        merged[mid]["catalog_sources"] = keys
    return merged, ""


def _model_ids(payload: Any) -> list[str]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("onverwacht /v1/models-formaat")
    return sorted({
        item["id"]
        for item in payload["data"]
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    })


def api_models() -> tuple[list[str], str]:
    """Model-ID's via GET /v1/models met API-key (standalone, stdlib). Retourneert (ids, error)."""
    key = os.environ.get("MISTRAL_BUDGET_KEY") or os.environ.get("MISTRAL_API_KEY") or ""
    if not key:
        return [], "API-key ontbreekt (zet MISTRAL_API_KEY of MISTRAL_BUDGET_KEY)"
    # als mistral_route aanwezig is, die gebruiken (zelfde gedrag); anders direct stdlib
    route = _mistral_route()
    if route is not None:
        try:
            return route.api_catalog(), ""
        except Exception as exc:
            return [], f"{type(exc).__name__}: {exc}"
    try:
        connection = http.client.HTTPSConnection(API_ORIGIN, timeout=15)
        try:
            connection.request("GET", "/v1/models", headers={"Authorization": f"Bearer {key}", "Accept": "application/json"})
            response = connection.getresponse()
            body = response.read()
            if response.status != 200:
                return [], f"HTTP {response.status}"
            return _model_ids(json.loads(body)), ""
        finally:
            connection.close()
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"


def oidc_models() -> tuple[list[str], str]:
    """Model-ID's via /v1/models met Vibe OIDC. Zonder Vibe/mistral_route: ([], melding)."""
    route = _mistral_route()
    if route is None:
        return [], "OIDC-route niet beschikbaar (vereist Vibe + ~/.local/lib/mistral_route.py); API-key route werkt standalone"
    try:
        return route.catalog("oidc"), ""
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"


def watch_state(path: Path = MODEL_WATCH_STATE) -> dict[str, list[str]]:
    """Bestaande watch-state (mistral-model-watch): {route: [model ids]} of leeg."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        routes = raw.get("routes", {})
        return {
            str(route): sorted(str(m) for m in blob.get("models", []))
            for route, blob in routes.items()
            if isinstance(blob, dict)
        }
    except (OSError, ValueError):
        return {}
