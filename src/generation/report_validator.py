"""Hard checks on generated reports. Each check is reported individually."""
from __future__ import annotations

import re
from typing import Any

from config import constants as C
from src.generation.fee_explainer import STATUS_COMPLETE, ungrounded_numbers
from src.intelligence.quote_extraction import verify_quotes
from src.retrieval.source_validator import is_official_url
from src.utils.text_utils import word_count

PROMOTIONAL = re.compile(
    r"\b(best|cheapest|lowest|unbeatable|amazing|great deal|guarantee[ds]?|risk[- ]free|you should (?:invest|buy|sell)|"
    r"we recommend (?:investing|buying)|must buy|sure[- ]shot)\b",
    re.IGNORECASE,
)


def _check(name: str, passed: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "passed": bool(passed), "detail": detail}


def validate_pulse_text(text: str) -> list[dict[str, Any]]:
    wc = word_count(text)
    return [_check("Pulse ≤ 250 words", wc <= C.PULSE_MAX_WORDS, f"{wc} words")]


def validate_fee_bullets(bullets: list[Any]) -> list[dict[str, Any]]:
    return [_check("Fee explanation ≤ 6 bullets", len(bullets) <= C.FEE_MAX_BULLETS, f"{len(bullets)} bullets")]


def validate_reports(state: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    reviews_by_id = {r["review_id"]: r for r in state.get("cleaned_reviews") or []}
    themes = state.get("themes") or []
    top = state.get("top_themes") or []
    quotes_block = state.get("quotes_result") or {}
    quotes = state.get("quotes") or []
    pulse = state.get("weekly_pulse") or {}
    fee = state.get("fee_issue") or {}
    explainer = state.get("fee_explanation") or {}

    checks.append(_check("At most 5 themes", len(themes) <= C.MAX_THEMES, f"{len(themes)} themes"))
    expected_top = min(C.TOP_THEMES, len(themes))
    checks.append(_check("Top themes = min(3, themes)", len(top) == expected_top, f"{len(top)} top themes"))
    for t in themes:
        missing = [i for i in t.get("review_ids", []) if i not in reviews_by_id]
        if missing:
            checks.append(_check(f"Theme '{t['name']}' traceable", False, f"{len(missing)} unknown review IDs"))
    checks.append(_check("Theme counts match review IDs",
                         all(t["review_count"] == len(t["review_ids"]) for t in themes), ""))

    if quotes_block.get("status") == "complete":
        checks.append(_check("Exactly 3 quotes", len(quotes) == C.MAX_QUOTES, f"{len(quotes)} quotes"))
    else:
        checks.append(_check("Quotes: insufficient evidence stated", quotes_block.get("status") == C.INSUFFICIENT_EVIDENCE
                             and len(quotes) <= C.MAX_QUOTES, quotes_block.get("note", "")))
    problems = verify_quotes(quotes, reviews_by_id)
    checks.append(_check("Quotes verbatim and traceable", not problems, "; ".join(problems)))

    pulse_text = pulse.get("text", "")
    checks += validate_pulse_text(pulse_text)
    if pulse.get("status") == "generated":
        missing_q = [q["review_id"] for q in quotes if q["quote"] not in pulse_text]
        checks.append(_check("Pulse contains quotes verbatim", not missing_q, ", ".join(missing_q)))
        checks.append(_check("Pulse names the top themes", all(t["name"] in pulse_text for t in top), ""))

    if fee.get("status") == "identified":
        ids = fee.get("supporting_review_ids", [])
        unknown = [i for i in ids if i not in reviews_by_id]
        checks.append(_check("Fee issue evidence traceable", not unknown and len(set(ids)) == len(ids),
                             f"{len(ids)} supporting reviews"))
        checks.append(_check("Fee issue meets minimum evidence",
                             fee.get("evidence_count", 0) >= fee.get("min_evidence_required", 2),
                             f"{fee.get('evidence_count')} ≥ {fee.get('min_evidence_required')}"))
    else:
        checks.append(_check("Fee issue: insufficient evidence stated explicitly",
                             fee.get("status") == C.INSUFFICIENT_EVIDENCE, fee.get("confusion_description", "")))

    bullets = explainer.get("bullets") or []
    checks += validate_fee_bullets(bullets)
    if explainer.get("status") == STATUS_COMPLETE:
        srcs = explainer.get("sources") or []
        official = [s for s in srcs if is_official_url(s["url"])[0]]
        checks.append(_check("Two official sources", len(official) >= C.REQUIRED_OFFICIAL_SOURCES
                             and len({s['url'] for s in official}) >= C.REQUIRED_OFFICIAL_SOURCES,
                             ", ".join(s["url"] for s in srcs)))
        checks.append(_check("'Last checked' date present", "Last checked: " in explainer.get("text", ""), ""))
        source_text = explainer.get("source_text") or {}
        ungrounded = []
        for b in bullets:
            cited = " ".join(" ".join(source_text.get(srcs[n - 1]["url"], [])) for n in b.get("sources", [])
                             if 1 <= n <= len(srcs))
            bad = ungrounded_numbers(b["text"], cited)
            if bad or not b.get("sources"):
                ungrounded.append(b["text"][:60])
        checks.append(_check("No unsupported fee values", not ungrounded, "; ".join(ungrounded)))
        promo = [b["text"][:60] for b in bullets if PROMOTIONAL.search(b["text"])]
        checks.append(_check("Neutral wording (no promotion/advice)", not promo, "; ".join(promo)))
    else:
        checks.append(_check("Fee explainer status explicit", bool(explainer.get("status")),
                             explainer.get("status", "missing")))

    return {"passed": all(c["passed"] for c in checks), "checks": checks}
