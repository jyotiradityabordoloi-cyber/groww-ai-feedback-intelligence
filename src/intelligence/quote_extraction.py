"""Select verbatim customer quotations.

Quotes are copied byte-for-byte from `review_text` of a real review and carry
its review_id and date. They are never rewritten, truncated or generated.
Reviews containing phone numbers or e-mail addresses are skipped rather than
edited, so personal data is not forwarded to Notion or Gmail.
"""
from __future__ import annotations

import re
from typing import Any

from config import constants as C

_PII = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")


def _eligible(r: dict[str, Any]) -> bool:
    text = r["review_text"]
    return (
        C.QUOTE_MIN_CHARS <= len(text.strip()) <= C.QUOTE_MAX_CHARS
        and not _PII.search(text)
        and len(text.split()) >= 5
    )


def extract_quotes(
    themes: list[dict[str, Any]],
    reviews_by_id: dict[str, dict[str, Any]],
    n: int = C.MAX_QUOTES,
) -> dict[str, Any]:
    """Pick one quote per top theme (most representative eligible review), then fill if needed."""
    chosen: list[dict[str, Any]] = []
    used: set[str] = set()

    def candidates(theme):
        # representative first, then the rest of the theme in stored order
        ordered = list(dict.fromkeys(theme["representative_review_ids"] + theme["review_ids"]))
        dominant = max(theme["sentiment_distribution"], key=theme["sentiment_distribution"].get)
        rs = [reviews_by_id[i] for i in ordered if i in reviews_by_id]
        # Prefer quotes whose sentiment matches the theme's dominant sentiment.
        return [r for r in rs if r.get("sentiment") == dominant] + [r for r in rs if r.get("sentiment") != dominant]

    def take(theme, r):
        chosen.append(
            {
                "quote": r["review_text"],
                "review_id": r["review_id"],
                "review_date": r["review_date"],
                "rating": r["rating"],
                "theme_id": theme["theme_id"],
                "theme_name": theme["name"],
            }
        )
        used.add(r["review_id"])

    for theme in themes[:n]:
        cands = [r for r in candidates(theme) if r["review_id"] not in used and _eligible(r)]
        # Prefer substantive quotes (8+ words) while keeping representativeness order.
        cands = [r for r in cands if len(r["review_text"].split()) >= 8] + \
                [r for r in cands if len(r["review_text"].split()) < 8]
        if cands:
            take(theme, cands[0])
    # Fill remaining slots from the highest-ranked themes.
    for theme in themes:
        if len(chosen) >= n:
            break
        for r in candidates(theme):
            if len(chosen) >= n:
                break
            if r["review_id"] not in used and _eligible(r):
                take(theme, r)

    status = "complete" if len(chosen) == n else C.INSUFFICIENT_EVIDENCE
    return {
        "status": status,
        "quotes": chosen[:n],
        "note": "" if status == "complete" else (
            f"Only {len(chosen)} eligible verbatim quote(s) found; quotes are never synthesised."
        ),
    }


def verify_quotes(quotes: list[dict[str, Any]], reviews_by_id: dict[str, dict[str, Any]]) -> list[str]:
    """Return problems: quotes whose text is not exactly the stored review text."""
    problems = []
    for q in quotes:
        r = reviews_by_id.get(q.get("review_id"))
        if r is None:
            problems.append(f"Quote references unknown review_id {q.get('review_id')!r}.")
        elif r["review_text"] != q.get("quote"):
            problems.append(f"Quote for {q['review_id']} does not match the original review text exactly.")
    return problems
