"""Configurable list of official Groww documentation URLs per fee category.

Every default URL below was checked to resolve on groww.in (HTTP 200 with a
page title) on 2026-11-30. Pages can move: the validator re-checks every URL at
run time, and a JSON file set in OFFICIAL_SOURCES_FILE can replace this list:

    {"dp_charges": ["https://groww.in/pricing", ...], "default": [...]}

Only official Groww domains are allowed; community posts and third-party
explainers are excluded by the validator.
"""
from __future__ import annotations

import json
from pathlib import Path

PRICING = "https://groww.in/pricing"
PRICING_STOCKS = "https://groww.in/pricing/stocks"
PRICING_FNO = "https://groww.in/pricing/futures-and-options"
PRICING_MF = "https://groww.in/pricing/mutual-funds"
BROKERAGE_CALCULATOR = "https://groww.in/calculators/brokerage-calculator"
HELP_STOCKS = "https://groww.in/help/stocks"

DEFAULT_SOURCES: dict[str, list[str]] = {
    "dp_charges": [PRICING, BROKERAGE_CALCULATOR, PRICING_STOCKS, HELP_STOCKS],
    "brokerage": [PRICING, BROKERAGE_CALCULATOR, PRICING_FNO, PRICING_STOCKS],
    "account_maintenance": [PRICING, PRICING_STOCKS, HELP_STOCKS],
    "taxes_regulatory": [PRICING, BROKERAGE_CALCULATOR, PRICING_FNO],
    "mtf_interest": [PRICING, PRICING_STOCKS, BROKERAGE_CALCULATOR],
    "auto_square_off": [PRICING, PRICING_STOCKS, PRICING_FNO],
    "pledge": [PRICING, PRICING_STOCKS],
    "unspecified_charges": [PRICING, BROKERAGE_CALCULATOR, PRICING_MF, PRICING_FNO],
    "default": [PRICING, BROKERAGE_CALCULATOR, PRICING_FNO, PRICING_MF],
}


def load_sources(path: Path | None = None) -> dict[str, list[str]]:
    if path and Path(path).exists():
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("OFFICIAL_SOURCES_FILE must contain a JSON object of category -> [urls].")
        return {str(k): [str(u) for u in v] for k, v in data.items()}
    return DEFAULT_SOURCES


def sources_for(category: str | None, path: Path | None = None) -> list[str]:
    sources = load_sources(path)
    urls = list(sources.get(category or "default") or sources.get("default") or [])
    return list(dict.fromkeys(urls))


def all_source_urls(path: Path | None = None) -> list[str]:
    return sorted({u for urls in load_sources(path).values() for u in urls})
