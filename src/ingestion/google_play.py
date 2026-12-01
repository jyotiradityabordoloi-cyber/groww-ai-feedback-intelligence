"""Collect public Groww reviews from Google Play (newest first, continuation tokens).

The number of reviews available varies; we never assume a fixed count. Reviewer
names and avatars are deliberately not stored.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.utils.dates import utc_now, window_bounds
from src.utils.logging import get_logger

log = get_logger(__name__)


@dataclass
class CollectionResult:
    reviews: list[dict[str, Any]]
    batches: int
    fetched: int
    stopped_because: str
    window_start: str
    window_end: str
    raw_path: str | None = None
    errors: list[str] = field(default_factory=list)


def _to_utc_date(value: Any) -> str | None:
    if isinstance(value, datetime):
        # google-play-scraper returns naive datetimes in UTC.
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).date().isoformat()
    return None


def normalize_play_review(raw: dict[str, Any], country: str, language: str) -> dict[str, Any]:
    return {
        "review_id": raw.get("reviewId"),
        "review_text": raw.get("content") or "",
        "rating": raw.get("score"),
        "review_date": _to_utc_date(raw.get("at")),
        "source": "google_play",
        "country": country,
        "language": language,
        "thumbs_up": raw.get("thumbsUpCount", 0) or 0,
        "app_version": raw.get("reviewCreatedVersion") or raw.get("appVersion"),
        "developer_response": raw.get("replyContent"),
        "developer_response_date": _to_utc_date(raw.get("repliedAt")),
    }


def fetch_google_play_reviews(
    app_id: str,
    country: str = "in",
    language: str = "en",
    weeks: int = 12,
    max_reviews: int = 1000,
    batch_size: int = 200,
    raw_dir: Path | None = None,
    fetch_fn: Callable[..., tuple[list[dict], Any]] | None = None,
    today: date | None = None,
) -> CollectionResult:
    """Fetch newest reviews until the window start is passed, the cap is hit or data runs out.

    `fetch_fn` is injectable for tests; it must behave like google_play_scraper.reviews.
    """
    if fetch_fn is None:
        from google_play_scraper import Sort, reviews as gp_reviews

        def fetch_fn(app, **kw):  # type: ignore[no-redef]
            return gp_reviews(app, sort=Sort.NEWEST, **kw)

    start, end = window_bounds(weeks, today)
    collected: list[dict[str, Any]] = []
    raw_rows: list[dict[str, Any]] = []
    token = None
    batches = 0
    stopped = "no_more_reviews"
    errors: list[str] = []

    while len(collected) < max_reviews:
        count = min(batch_size, max_reviews - len(collected))
        kwargs: dict[str, Any] = {"lang": language, "country": country, "count": count}
        if token is not None:
            kwargs["continuation_token"] = token
        try:
            batch, token = fetch_fn(app_id, **kwargs)
        except Exception as exc:  # network / parsing errors from the scraper
            errors.append(f"Batch {batches + 1} failed: {type(exc).__name__}: {exc}")
            log.warning("Google Play batch failed: %s", exc)
            stopped = "error"
            break
        batches += 1
        if not batch:
            stopped = "no_more_reviews"
            break
        passed_window = False
        for raw in batch:
            row = normalize_play_review(raw, country, language)
            raw_rows.append({k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in raw.items()
                             if k not in ("userName", "userImage")})
            d = row["review_date"]
            if d is None:
                collected.append(row)  # keep; the validator will flag the bad date
                continue
            if d > end.isoformat():
                continue
            if d < start.isoformat():
                passed_window = True
                continue
            collected.append(row)
            if len(collected) >= max_reviews:
                break
        if len(collected) >= max_reviews:
            stopped = "max_reviews_reached"
            break
        if passed_window:
            stopped = "window_start_reached"
            break
        if token is None or getattr(token, "token", "") is None:
            stopped = "no_more_reviews"
            break

    raw_path = None
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
        path = raw_dir / f"gp_{stamp}.json"  # short name: Windows path-length limits
        path.write_text(
            json.dumps(
                {
                    "app_id": app_id,
                    "country": country,
                    "language": language,
                    "collected_at": utc_now().isoformat(),
                    "window": [start.isoformat(), end.isoformat()],
                    "reviews": raw_rows,
                },
                ensure_ascii=False,
                indent=1,
                default=str,
            ),
            encoding="utf-8",
        )
        raw_path = str(path)

    log.info("Collected %d reviews in %d batches (%s)", len(collected), batches, stopped)
    return CollectionResult(
        reviews=collected,
        batches=batches,
        fetched=len(raw_rows),
        stopped_because=stopped,
        window_start=start.isoformat(),
        window_end=end.isoformat(),
        raw_path=raw_path,
        errors=errors,
    )
