"""Modelbronnen per route.

Draait onder de vibe-python (collector). De OIDC-route gebruikt Vibe's eigen
credential-provider via ~/.local/lib/mistral_route.py — importeer dat lazy,
dzodat tests (system python, zonder vibe) de module kunnen monkeypatchen.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

CATALOG_CACHE = Path.home() / ".vibe" / "model_catalog_cache.json"
MODEL_WATCH_STATE = Path.home() / ".local" / "state" / "mistral-model-watch" / "models.json"

ROUTES = ("catalog", "api", "oidc")


def _mistral_route():
    """Importeer ~/.local/lib/mistral_route.py (vibe-python only)."""
    lib = str(Path.home() / ".local" / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import mistral_route  # noqa: PLC0415

    return mistral_route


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
        for m in payload.get("models", []):
            mid = m.get("id")
            if not isinstance(mid, str):
                continue
            params = m.get("parameters") or {}
            caps = m.get("capabilities") or {}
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


def api_models() -> tuple[list[str], str]:
    """Model-ID's via /v1/models met API-key. Retourneert (ids, error)."""
    try:
        return _mistral_route().api_catalog(), ""
    except Exception as exc:  # RouteError of netwerk —veilig message
        return [], f"{type(exc).__name__}: {exc}"


def oidc_models() -> tuple[list[str], str]:
    """Model-ID's via /v1/models met Vibe OIDC. Retourneert (ids, error)."""
    try:
        return _mistral_route().catalog("oidc"), ""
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
