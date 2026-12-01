"""Restrict reviews to the analysis window (inclusive, UTC dates)."""
from __future__ import annotations

from datetime import date
from typing import Any

from src.utils.dates import parse_date, window_bounds


def resolve_window(
    weeks: int, start: date | str | None = None, end: date | str | None = None
) -> tuple[date, date]:
    end_d = parse_date(end) if end else None
    start_d = parse_date(start) if start else None
    if start_d and end_d:
        if start_d > end_d:
            raise ValueError("Start date is after end date.")
        return start_d, end_d
    s, e = window_bounds(weeks, end_d)
    return (start_d or s), e


def filter_by_date(
    reviews: list[dict[str, Any]], start: date, end: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (inside_window, outside_window)."""
    inside, outside = [], []
    s, e = start.isoformat(), end.isoformat()
    for r in reviews:
        (inside if s <= r["review_date"] <= e else outside).append(r)
    return inside, outside
