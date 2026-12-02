"""Weekly Product Pulse (internal, <=250 words).

The model (when configured) writes only short theme summaries, the key
observation and three recommendations, each tied to a theme_id. Theme names,
counts, percentages and the three verbatim quotes are inserted by code, so the
LLM cannot alter them. Without Groq, a deterministic template builds the same
structure from the statistics.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from config import constants as C
from src.generation.groq_client import JSONLLM
from src.utils.logging import get_logger
from src.utils.text_utils import sanitize_for_prompt, word_count

log = get_logger(__name__)


class ThemeSummary(BaseModel):
    theme_id: int
    summary: str = Field(min_length=3, max_length=300)


class Observation(BaseModel):
    main_pain_point: str = Field(min_length=3, max_length=300)
    emerging_trend: str = Field(min_length=3, max_length=300)


class Recommendation(BaseModel):
    theme_id: int
    action: str = Field(min_length=3, max_length=300)


class PulseLLMOutput(BaseModel):
    theme_summaries: list[ThemeSummary]
    key_observation: Observation
    recommendations: list[Recommendation]


def _template_content(top: list[dict[str, Any]]) -> dict[str, Any]:
    summaries = []
    for t in top:
        d = t["sentiment_distribution"]
        neg = round(100 * d["negative"] / max(t["review_count"], 1))
        kw = ", ".join(t["keywords"][:3])
        summaries.append({"theme_id": t["theme_id"], "summary": f"{neg}% negative; frequent terms: {kw}."})
    worst = max(top, key=lambda t: (t["sentiment_distribution"]["negative"], t["review_count"]))
    trend = max(top, key=lambda t: (t["recent_share"], t["review_count"]))
    if trend.get("recency_window_days"):
        trend_text = (f"{trend['name']} has the largest share of reviews from the last "
                      f"{trend['recency_window_days']} days ({round(100 * trend['recent_share'])}%).")
    else:
        trend_text = (f"Reviews span only {trend.get('data_span_days', '?')} day(s); trend not assessed.")
    obs = {
        "main_pain_point": (
            f"{worst['name']} has the most negative reviews "
            f"({worst['sentiment_distribution']['negative']} of {worst['review_count']})."
        ),
        "emerging_trend": trend_text,
    }
    recs = []
    for t in top:
        d = t["sentiment_distribution"]
        kw = ", ".join(t["keywords"][:3])
        if d["negative"] >= d["positive"]:
            action = (f"Triage the {d['negative']} negative reviews ({kw}) starting with the cited IDs; "
                      "assign an owner and track weekly share.")
        else:
            action = (f"Protect what {d['positive']} positive reviews value ({kw}); check that planned "
                      "changes do not regress it.")
        recs.append({"theme_id": t["theme_id"], "action": action})
    return {"theme_summaries": summaries, "key_observation": obs, "recommendations": recs}


def _llm_content(llm: JSONLLM, top, period: str, total: int, summary_words: int) -> dict[str, Any]:
    blocks = []
    for t in top:
        sample_texts = t.get("naming_samples") or [e["review_text"] for e in t["supporting_examples"]]
        examples = "\n".join(f"    - {sanitize_for_prompt(x, 220)}" for x in sample_texts[:8])
        blocks.append(
            f"theme_id={t['theme_id']} | name={t['name']} | reviews={t['review_count']} ({t['percentage']}%) | "
            f"sentiment={t['sentiment_distribution']} | recent_share={t['recent_share']} | "
            f"keywords={', '.join(t['keywords'])}\n  description: {t['description']}\n  examples:\n{examples}"
        )
    out = llm.complete_json(
        "product_pulse",
        {"period": period, "total": total, "themes": "\n\n".join(blocks), "summary_words": summary_words},
        PulseLLMOutput,
    )
    data = out.model_dump()
    ids = {t["theme_id"] for t in top}
    data["theme_summaries"] = [s for s in data["theme_summaries"] if s["theme_id"] in ids][: len(top)]
    data["recommendations"] = [r for r in data["recommendations"] if r["theme_id"] in ids][:3]
    if len(data["theme_summaries"]) < len(top) or len(data["recommendations"]) < min(3, len(top)):
        raise ValueError("LLM output did not reference the provided theme IDs correctly.")
    return data


def _short_date(iso: str) -> str:
    """'2026-11-21' -> '21 Nov' (falls back to the raw value)."""
    try:
        from datetime import date

        d = date.fromisoformat(str(iso)[:10])
        return f"{d.day} {d.strftime('%b')}"
    except ValueError:
        return str(iso)


def render_pulse(
    content: dict[str, Any], top: list[dict[str, Any]], quotes: list[dict[str, Any]], start: str, end: str,
    coverage: str = "",
) -> str:
    by_id = {t["theme_id"]: t for t in top}
    summaries = {s["theme_id"]: s["summary"] for s in content["theme_summaries"]}
    lines = ["WEEKLY PRODUCT PULSE", "", coverage or f"Reporting period: {start} – {end}"]
    lines += ["", "1. Summary of Top Themes"]
    for t in top:
        summary = summaries.get(t["theme_id"], "")
        lines.append(f"- {t['name']} — {t['review_count']} reviews ({t['percentage']}%)" + (f": {summary}" if summary else ""))
    lines += ["", "2. Supporting Customer Quotes"]
    if quotes:
        for q in quotes:
            lines.append(f"- \"{q['quote']}\" (★{q['rating']}, {_short_date(q['review_date'])})")
    else:
        lines.append("- Insufficient eligible verbatim quotes in this period.")
    obs = content["key_observation"]
    lines += ["", "3. Key Observation", f"- Main pain point: {obs['main_pain_point']}",
              f"- Emerging trend: {obs['emerging_trend']}", "",
              "4. Recommended Product Actions"]
    for r in content["recommendations"]:
        name = by_id.get(r["theme_id"], {}).get("name", "")
        lines.append(f"- [{name}] {r['action']}")
    return "\n".join(lines)


def generate_pulse(
    top: list[dict[str, Any]],
    quotes: list[dict[str, Any]],
    start: str,
    end: str,
    total_reviews: int,
    llm: JSONLLM | None = None,
    coverage: str = "",
) -> dict[str, Any]:
    if not top:
        header = coverage or f"Reporting period: {start} – {end}"
        text = (f"WEEKLY PRODUCT PULSE\n\n{header}\n\n"
                "Insufficient evidence: no themes could be established from the reviews in this period.")
        return {"status": C.INSUFFICIENT_EVIDENCE, "text": text, "word_count": word_count(text),
                "generator": "none", "content": None, "recommendation_evidence": []}

    generator = "deterministic-template"
    content = None
    errors: list[str] = []
    if llm is not None:
        for summary_words in (22, 14, 9):
            try:
                content = _llm_content(llm, top, f"{start} – {end}", total_reviews, summary_words)
            except Exception as exc:
                errors.append(str(exc))
                log.warning("Pulse LLM generation failed: %s", exc)
                break
            text = render_pulse(content, top, quotes, start, end, coverage)
            if word_count(text) <= C.PULSE_MAX_WORDS:
                generator = llm.name
                break
            content = None  # too long; retry with a tighter budget
    if content is None:
        content = _template_content(top)
        generator = "deterministic-template" + (" (LLM fallback)" if llm is not None else "")

    text = render_pulse(content, top, quotes, start, end, coverage)
    if word_count(text) > C.PULSE_MAX_WORDS and generator.startswith("deterministic"):
        # Last resort for the template: drop the per-theme summary text, keep the statistics.
        content["theme_summaries"] = [{"theme_id": t["theme_id"], "summary": ""} for t in top]
        text = render_pulse(content, top, quotes, start, end, coverage)
    by_id = {t["theme_id"]: t for t in top}
    evidence = [
        {"action": r["action"], "theme": by_id[r["theme_id"]]["name"],
         "evidence_review_ids": by_id[r["theme_id"]]["representative_review_ids"][:5]}
        for r in content["recommendations"]
    ]
    return {
        "status": "generated",
        "text": text,
        "word_count": word_count(text),
        "generator": generator,
        "content": content,
        "recommendation_evidence": evidence,
        "llm_errors": errors,
    }
