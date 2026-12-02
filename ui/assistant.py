"""Feedback assistant: suggested questions answered from the current run's data.

Answers are computed, not generated: counts and themes come from the analysis, and every
quotation is copied verbatim with its review ID. Nothing here calls an LLM, so nothing can
be invented. The "Generate a weekly product feedback report" question links to Reports.
"""
from __future__ import annotations

import re
from typing import Any

from ui.components import esc, quote_html, review_meta

QUESTIONS = [
    ("complaints", "What are customers complaining about most?"),
    ("fees", "Why are customers unhappy with trading charges?"),
    ("increasing", "Which issues are increasing?"),
    ("features", "What features are customers requesting?"),
    ("report", "Generate a weekly product feedback report."),
]

_REQUEST = re.compile(
    r"\b(please (?:add|bring|provide|introduce|give|make)|should (?:add|have|provide|be able)|"
    r"(?:add|bring|introduce) (?:a |an |the )?(?:option|feature)|need(?:s)? (?:a |an |the )?(?:option|feature)|"
    r"feature request|would be (?:helpful|nice|great) (?:if|to)|wish (?:there|it|you)|kindly add|plz add|pls add)\b",
    re.IGNORECASE,
)


def _quotes(reviews: list[dict], n: int = 2) -> str:
    return "".join(quote_html(r["review_text"], review_meta(r)) for r in reviews[:n])


def answer(qid: str, state: dict[str, Any]) -> str:
    """HTML answer for a suggested question (all text escaped)."""
    reviews = state.get("cleaned_reviews") or []
    by_id = {r["review_id"]: r for r in reviews}
    themes = state.get("themes") or []

    if qid == "complaints":
        if not themes:
            return "No themes were established for this run, so complaints can't be grouped yet."
        t = max(themes, key=lambda x: (x["sentiment_distribution"].get("negative", 0), x["review_count"]))
        neg = t["sentiment_distribution"].get("negative", 0)
        examples = [by_id[i] for i in t["representative_review_ids"] if i in by_id and by_id[i].get("sentiment") == "negative"]
        return (f"<b>{esc(t['name'])}</b> has the most negative reviews: <b>{neg}</b> of {t['review_count']} "
                f"({round(100 * neg / max(t['review_count'], 1))}%). {esc(t['description'])}" + _quotes(examples))

    if qid == "fees":
        fee = state.get("fee_issue") or {}
        if fee.get("status") != "identified":
            return ("Not enough evidence: no fee or charge was raised with confusion signals by at least "
                    f"{fee.get('min_evidence_required', 3)} independent reviews in this run.")
        ev = fee.get("evidence") or []
        return (f"<b>{fee['evidence_count']}</b> independent reviews point to <b>{esc(fee['fee_name'])}</b>. "
                f"{esc(fee['confusion_description'])} <span class='gfi-subtle'>(confidence {fee['confidence']}, "
                f"heuristic)</span>" + _quotes(ev))

    if qid == "increasing":
        if not themes:
            return "No themes were established for this run."
        win = themes[0].get("recency_window_days")
        if not win:
            span = themes[0].get("data_span_days", "?")
            return (f"Can't tell yet: the analysed reviews span only {span} day(s), which is too short to see a trend. "
                    "Collect more reviews (raise Max reviews) to cover more of the window.")
        t = max(themes, key=lambda x: (x["recent_share"], x["review_count"]))
        return (f"<b>{esc(t['name'])}</b> has the largest share of its reviews in the most recent {win} days "
                f"({round(100 * t['recent_share'])}%). This is a short-window signal within one run, not a "
                "week-over-week trend.")

    if qid == "features":
        hits = [r for r in reviews if _REQUEST.search(r.get("review_text") or "")]
        if not hits:
            return "No reviews in this run explicitly ask for a new feature or option."
        hits.sort(key=lambda r: len(r["review_text"]))
        return (f"<b>{len(hits)}</b> reviews explicitly ask for something to be added or changed. Examples:"
                + _quotes([h for h in hits if 30 <= len(h["review_text"]) <= 220] or hits, 3))

    return ""
