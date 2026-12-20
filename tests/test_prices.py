"""Tests voor prijs-parse (fixture HTML, geen netwerk)."""
from __future__ import annotations

from pathlib import Path

from modellen_dashboard import prices

FIXTURE_HTML = """
<html><body>
<table>
<tr><td>mistral-large-latest</td><td>flagship</td><td>$0.70 / 1M tokens input</td><td>$2.10 / 1M tokens output</td></tr>
<tr><td>mistral-small-latest</td><td>efficient</td><td>$0.15 / 1M</td><td>$0.60 / 1M</td></tr>
</table>
<p>Some text without prices 123 456</p>
</body></html>
"""


def test_parse_pricing_html():
    parsed = prices.parse_pricing_html(FIXTURE_HTML)
    assert parsed["mistral-large-latest"]["input"] == 0.70
    assert parsed["mistral-large-latest"]["output"] == 2.10
    assert parsed["mistral-small-latest"]["output"] == 0.60
    assert parsed["mistral-large-latest"]["currency"] == "USD"


def test_parse_preserves_euro_currency():
    parsed = prices.parse_pricing_html("<tr><td>mistral-euro-latest</td><td>€ 1,5</td><td>€ 3,0</td></tr>")
    assert parsed["mistral-euro-latest"]["currency"] == "EUR"
    assert prices.parse_pricing_html("<tr><td>mistral-euro-latest</td><td>€ 1,5</td><td>$ 3,0</td></tr>") == {}


def test_parse_rejects_non_models():
    parsed = prices.parse_pricing_html("hello world $5 and $10 each")
    assert parsed == {}


def test_load_save_roundtrip(tmp_path: Path):
    path = tmp_path / "prices.json"
    prices.save(path, {"m": {"input": 1.0, "output": 2.0}}, source="test")
    loaded = prices.load(path)
    assert loaded["m"]["input"] == 1.0


def test_refresh_uses_fetcher_and_keeps_old_on_failure(tmp_path: Path):
    path = tmp_path / "prices.json"
    prices.save(path, {"old-model": {"input": 9.0}}, source="seed")
    ok = prices.refresh(path, fetcher=lambda url, timeout: FIXTURE_HTML)
    assert ok is True
    loaded = prices.load(path)
    assert "mistral-large-latest" in loaded and loaded["old-model"]["input"] == 9.0

    def boom(url, timeout):
        raise OSError("geen netwerk")

    assert prices.refresh(path, fetcher=boom) is False
    assert "old-model" in prices.load(path)  # oude data behouden
