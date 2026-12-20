"""Prijzen: laden uit data/prices.json + best-effort refresh van docs.mistral.ai/pricing.

Er is geen machine-readable pricing API; het docs-pagina wordt geparseerd met een
tolerante regex. Bij parse-falen blijft het bestaande bestand behouden.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

PRICING_URL = "https://docs.mistral.ai/pricing"
PRICES_VERSION = 1

#_fetch-t signature: (url, timeout) -> str (HTML)
Fetcher = Callable[[str, float], str]


def now_iso() -> str:
    # lokale tijd (display!) + microseconden: uniek Genoeg voor gelijktijdige collects
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def valid_price_number(value: Any, *, allow_none: bool) -> bool:
    if value is None:
        return allow_none
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def valid_price_currency(value: Any) -> bool:
    return isinstance(value, str) and value.upper() in ("USD", "EUR")


def _valid_price(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    for key in ("input", "output", "cached_input"):
        if not valid_price_number(entry.get(key), allow_none=True):
            return False
    currency = entry.get("currency")
    return currency is None or isinstance(currency, str)


def load(path: Path) -> dict[str, dict[str, Any]]:
    """{model_id: {input, output, cached_input, currency, source, updated}} of leeg."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        models = raw.get("models", {})
        if raw.get("version") != PRICES_VERSION or not isinstance(models, dict):
            return {}
        return {str(k): v for k, v in models.items() if _valid_price(v)}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def save(path: Path, models: dict[str, dict[str, Any]], source: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": PRICES_VERSION, "source": source, "updated": now_iso(), "models": models}
    fd, tmp = tempfile.mkstemp(prefix=".prices-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


_PRICE_ROW = re.compile(
    r"(?P<model>[a-z0-9][a-z0-9.\-]*(?:-[a-z0-9.\-]+)*)"  # modelnaam
    r"(?:(?![$€])[\s\S]){0,200}?"
    r"(?P<currency>\$|€)\s*(?P<input>\d+(?:[.,]\d+)?)"  # input per Mtok
    r"(?:(?![$€])[\s\S]){0,120}?"
    r"(?P=currency)\s*(?P<output>\d+(?:[.,]\d+)?)",    # zelfde valuta voor output
    re.IGNORECASE,
)


def parse_pricing_html(html: str) -> dict[str, dict[str, Any]]:
    """Parseer model + input/output prijs per Mtok uit de pricing-pagina. Tolerant."""
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    found: dict[str, dict[str, Any]] = {}
    pos = 0
    while True:
        match = _PRICE_ROW.search(text, pos)
        if match is None:
            break
        model = match.group("model").lower()
        if not re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9.]+)+", model) or model in found:
            pos = match.start() + 1  # ongeldig: schuif maar 1 op, dan kan het echte model tóch matchen
            continue
        found[model] = {
            "input": float(match.group("input").replace(",", ".")),
            "output": float(match.group("output").replace(",", ".")),
            "cached_input": None,
            "currency": "EUR" if match.group("currency") == "€" else "USD",
            "source": PRICING_URL,
            "updated": now_iso(),
        }
        pos = match.end()
    return found


def _http_fetch(url: str, timeout: float) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "modellen-dashboard/0.1", "Accept": "text/html"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 — publieke docs-pagina
        return response.read().decode("utf-8", errors="replace")


def refresh(path: Path, url: str = PRICING_URL, fetcher: Fetcher | None = None) -> bool:
    """Ververs prijzen vanaf de docs-pagina. True als er minstens 1 model geparseerd is."""
    fetcher = fetcher or _http_fetch
    try:
        html = fetcher(url, 15.0)
    except Exception:
        return False
    parsed = parse_pricing_html(html)
    if not parsed:
        return False
    existing = load(path)
    merged = {**existing, **parsed}  # geparste entries winnen
    save(path, merged, source=url)
    return True
