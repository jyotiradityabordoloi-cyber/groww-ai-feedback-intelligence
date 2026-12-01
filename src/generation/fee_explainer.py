"""Customer-support fee explanation grounded in official Groww documentation.

Generated only when (1) a recurring fee issue was established from reviews and
(2) two valid official sources were retrieved. Otherwise an explicit status is
returned and no customer-facing explanation is produced.
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from config import constants as C
from src.generation.groq_client import JSONLLM
from src.utils.logging import get_logger
from src.utils.text_utils import sanitize_for_prompt

log = get_logger(__name__)

STATUS_COMPLETE = "complete"
STATUS_NO_ISSUE = "not_generated_insufficient_evidence"
STATUS_NO_SOURCES = "incomplete_needs_human_review"
STATUS_UNGROUNDED = "failed_grounding_needs_human_review"


class Bullet(BaseModel):
    text: str = Field(min_length=5, max_length=400)
    sources: list[int] = Field(default_factory=list)


class ExplainerLLMOutput(BaseModel):
    heading: str = Field(min_length=3, max_length=160)
    bullets: list[Bullet]


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def ungrounded_numbers(bullet: str, source_text: str) -> list[str]:
    """Numbers in a bullet that do not appear in the cited source text."""
    src = source_text.replace(",", "")
    src_nums = set(_NUM.findall(src))
    return [n for n in _NUM.findall(bullet.replace(",", "")) if n not in src_nums]


def _template_bullets(sources: list[dict[str, Any]], explain_terms: list[str] | None = None) -> list[dict[str, Any]]:
    """Without an LLM, use verbatim fee-specific lines from the sources, each cited.

    Lines naming the fee's core terms come first (in the order of
    `explain_terms`), then lines with an amount or rate. Fragments are dropped
    and a line contained in an already-selected line is skipped.
    """
    terms = [t.lower() for t in (explain_terms or [])]
    candidates: list[tuple] = []
    for n, s in enumerate(sources, start=1):
        for i, raw in enumerate(s["fee_specific_text"]):
            line = raw.strip()
            if not 25 <= len(line) <= 400 or line.startswith("*") or re.search(r"(₹|rs\.?)\s*$", line, re.I):
                continue
            low = line.lower()
            term_rank = next((k for k, t in enumerate(terms) if low.startswith(t) or f" {t}" in f" {low}"), len(terms))
            has_amount = bool(re.search(r"(₹\s?\d|rs\.?\s?\d|\d\s?%)", line, re.IGNORECASE))
            if not has_amount and len(line) < 60:  # short label fragments carry no explanation
                continue
            candidates.append((term_rank, 0 if has_amount else 1, i, n, line))
    candidates.sort(key=lambda c: c[:4])
    candidates = [(c[1], c[2], c[3], c[4]) for c in candidates]
    chosen: list[tuple[int, str]] = []
    for _, _, n, line in candidates:
        low = line.lower()
        if any(low in c.lower() or c.lower() in low for _, c in chosen):
            continue
        chosen.append((n, line))
        if len(chosen) >= C.FEE_MAX_BULLETS:
            break
    return [{"text": f"Official page states: “{line}”", "sources": [n]} for n, line in chosen]


def render_explainer(fee_issue: dict[str, Any], heading: str, bullets: list[dict[str, Any]],
                     sources: list[dict[str, Any]], last_checked: str) -> str:
    lines = ["CUSTOMER SUPPORT FEE EXPLANATION", "", heading, "", f"Identified Fee: {fee_issue['fee_name']}", "",
             "Why customers are confused:", fee_issue["confusion_description"], "", "Fee Explanation:"]
    for b in bullets:
        refs = ", ".join(f"[{n}]" for n in b.get("sources", []))
        lines.append(f"- {b['text']} {refs}".rstrip())
    lines += ["", "Official Sources:"]
    for n, s in enumerate(sources, start=1):
        lines.append(f"{n}. {s.get('title') or 'Groww'} — {s['url']}")
    lines += ["", f"Last checked: {last_checked}"]
    return "\n".join(lines)


def generate_fee_explainer(
    fee_issue: dict[str, Any],
    source_validation: dict[str, Any] | None,
    last_checked: str,
    llm: JSONLLM | None = None,
) -> dict[str, Any]:
    if not fee_issue or fee_issue.get("status") != "identified":
        return {
            "status": STATUS_NO_ISSUE,
            "text": "Fee explanation not generated: no recurring fee misunderstanding was established from the "
                    "reviews in this period (insufficient evidence).",
            "bullets": [], "sources": [], "heading": None, "generator": "none", "last_checked": last_checked,
        }
    if not source_validation or source_validation.get("status") != "complete":
        found = len((source_validation or {}).get("selected", []))
        return {
            "status": STATUS_NO_SOURCES,
            "text": f"Fee explanation withheld: only {found} valid official Groww source(s) could be verified for "
                    f"“{fee_issue['fee_name']}”; {C.REQUIRED_OFFICIAL_SOURCES} are required. Human review needed.",
            "bullets": [], "sources": (source_validation or {}).get("selected", []), "heading": None,
            "generator": "none", "last_checked": last_checked,
            "flags": (source_validation or {}).get("flags", []),
        }

    sources = source_validation["selected"][: C.REQUIRED_OFFICIAL_SOURCES]
    heading = f"Understanding {fee_issue['fee_name']} on Groww"
    bullets: list[dict[str, Any]] = []
    generator = "deterministic-extract"
    problems: list[str] = []

    if llm is not None:
        docs = "\n\n".join(
            f"[{n}] {s.get('title')} ({s['url']})\n" + "\n".join(f"  - {sanitize_for_prompt(l, 500)}"
                                                                for l in s["fee_specific_text"])
            for n, s in enumerate(sources, start=1)
        )
        try:
            out = llm.complete_json(
                "fee_explainer",
                {"fee_name": fee_issue["fee_name"], "confusion": fee_issue["confusion_description"], "sources": docs},
                ExplainerLLMOutput,
            )
            cand = [b.model_dump() for b in out.bullets][: C.FEE_MAX_BULLETS]
            for b in cand:
                cited = [n for n in b["sources"] if 1 <= n <= len(sources)]
                if not cited:
                    problems.append(f"Bullet has no valid source citation: {b['text'][:80]}")
                    continue
                text = " ".join(" ".join(sources[n - 1]["fee_specific_text"]) for n in cited)
                bad = ungrounded_numbers(b["text"], text)
                if bad:
                    problems.append(f"Dropped bullet with numbers not in cited source ({', '.join(bad)}): {b['text'][:80]}")
                    continue
                bullets.append({"text": b["text"], "sources": cited})
            if bullets:
                heading = out.heading
                generator = llm.name
        except Exception as exc:
            problems.append(f"LLM generation failed: {exc}")
            log.warning("Fee explainer LLM failed: %s", exc)

    if not bullets:
        from src.intelligence.fee_issue_detection import FEE_CATEGORIES

        terms = FEE_CATEGORIES.get(fee_issue.get("fee_category") or "", {}).get("explain_terms")
        bullets = _template_bullets(sources, terms)
        generator = "deterministic-extract" + (" (LLM fallback)" if llm is not None else "")
    if not bullets:
        return {"status": STATUS_UNGROUNDED, "text": "Fee explanation could not be grounded in the sources.",
                "bullets": [], "sources": sources, "heading": None, "generator": generator,
                "last_checked": last_checked, "problems": problems}

    bullets = bullets[: C.FEE_MAX_BULLETS]
    return {
        "status": STATUS_COMPLETE,
        "heading": heading,
        "bullets": bullets,
        "sources": [{"url": s["url"], "title": s.get("title"), "retrieved_at": s.get("retrieved_at")} for s in sources],
        "source_text": {s["url"]: s["fee_specific_text"] for s in sources},
        "text": render_explainer(fee_issue, heading, bullets, sources, last_checked),
        "generator": generator,
        "last_checked": last_checked,
        "problems": problems,
        "flags": source_validation.get("flags", []),
    }
