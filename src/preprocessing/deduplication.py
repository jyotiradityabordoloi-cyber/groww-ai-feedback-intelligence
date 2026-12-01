"""Duplicate removal.

Two reviews are duplicates when they share a review_id. A review whose ID was
generated (no source ID, prefix "gen_") is also a duplicate of an earlier
review with the same normalised text, date and rating. Reviews that carry
their own distinct source IDs are never merged on content: many customers
genuinely write "good app" on the same day.
"""
from __future__ import annotations

from typing import Any

from src.utils.text_utils import comparison_key


def deduplicate(reviews: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (unique_reviews, removed) where removed items carry `duplicate_of`."""
    seen_ids: dict[str, str] = {}
    seen_content: dict[tuple, str] = {}
    unique: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    for r in reviews:
        rid = r["review_id"]
        key = (comparison_key(r["review_text"]), r["review_date"], int(r["rating"]))
        if rid in seen_ids:
            removed.append({**r, "duplicate_of": seen_ids[rid], "duplicate_reason": "same review_id"})
            continue
        if str(rid).startswith("gen_") and key in seen_content:
            removed.append({**r, "duplicate_of": seen_content[key],
                            "duplicate_reason": "no source ID; same text, date and rating as an earlier review"})
            continue
        seen_ids[rid] = rid
        seen_content.setdefault(key, rid)
        unique.append(r)
    return unique, removed
