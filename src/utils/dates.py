"""Date helpers. All dates are normalised to UTC calendar dates."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def today_utc() -> date:
    return utc_now().date()


def iso_now() -> str:
    return utc_now().isoformat(timespec="seconds")


def parse_date(value) -> date | None:
    """Parse many date representations into a UTC date. Returns None if invalid."""
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        ts = pd.to_datetime(text, utc=True, errors="raise", dayfirst=False)
    except (ValueError, TypeError, OverflowError):
        return None
    if pd.isna(ts):
        return None
    return ts.date()


def window_bounds(weeks: int, end: date | None = None) -> tuple[date, date]:
    end = end or today_utc()
    start = end - timedelta(weeks=weeks) + timedelta(days=1)
    return start, end
