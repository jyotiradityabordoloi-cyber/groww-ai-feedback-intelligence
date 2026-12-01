"""Detect a recurring fee/charge misunderstanding from the reviews themselves.

A review counts as evidence for a fee category when it (a) mentions a term for
that fee and (b) shows a confusion/complaint signal (e.g. "hidden", "why",
"deducted", "didn't know") or is negative. A category is only reported when
at least `min_evidence` independent reviews support it (distinct IDs and
distinct text, so copy-pasted reviews count once). Otherwise the result is an
explicit `insufficient_evidence` status. Nothing is assumed in advance.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable

from config import constants as C
from src.utils.logging import get_logger
from src.utils.text_utils import comparison_key

log = get_logger(__name__)

# Order matters only for display; specific categories win over the generic one.
FEE_CATEGORIES: dict[str, dict[str, Any]] = {
    "dp_charges": {
        "explain_terms": ["dp charge", "depository", "debit value"],
        "label": "DP (depository participant) charges",
        "patterns": [r"\bdp\b", r"\bdp charges?\b", r"depository", r"\bcdsl\b", r"\bnsdl\b"],
    },
    "brokerage": {
        "explain_terms": ["equity brokerage", "brokerage", "per executed order", "per order"],
        "label": "Brokerage charges",
        # Common misspellings seen in real reviews ("brokrage", "brockarage", "broker charges").
        "patterns": [r"\b(?:brokerage|brokrage|brockarage|brokarage|brockrage|brokage|brokerge|brokerages)\b",
                     r"\bbroker (?:charges?|fees?)\b", r"per order charge", r"₹ ?20 per order", r"20 rs per order"],
    },
    "account_maintenance": {
        "explain_terms": ["account maintenance", "maintenance charges", "account opening"],
        "label": "Account maintenance charges (AMC)",
        "patterns": [r"account maintenance", r"annual maintenance", r"maintenance charges?", r"\bamc charges?\b"],
    },
    "taxes_regulatory": {
        "explain_terms": ["stt", "stamp duty", "gst", "exchange transaction", "sebi turnover"],
        "label": "Taxes and regulatory charges (STT, GST, stamp duty, exchange charges)",
        "patterns": [r"\bstt\b", r"\bgst\b", r"stamp duty", r"exchange (?:transaction )?charges?",
                     r"sebi (?:turnover )?(?:fee|charges?)", r"transaction charges?", r"\btaxe?s\b"],
    },
    "mtf_interest": {
        "explain_terms": ["mtf", "interest", "delayed payment"],
        "label": "MTF interest / delayed payment charges",
        "patterns": [r"\bmtf\b", r"margin (?:trading )?interest", r"delayed payment", r"interest charge"],
    },
    "auto_square_off": {
        "explain_terms": ["square-off", "square off"],
        "label": "Auto square-off charges",
        "patterns": [r"square[ -]?off charges?", r"auto[ -]?square[ -]?off"],
    },
    "pledge": {
        "explain_terms": ["pledge"],
        "label": "Pledge / unpledge charges",
        "patterns": [r"\bpledg(?:e|ing)\b", r"unpledge"],
    },
    "unspecified_charges": {
        "explain_terms": ["equity brokerage", "dp charge", "stt", "stamp duty", "exchange transaction", "gst", "account maintenance"],
        "label": "Overall trading charges (hidden / unexplained charges)",
        "patterns": [r"hidden (?:charges?|fees?|costs?)", r"extra (?:charges?|fees?)", r"\bcharges?\b",
                     r"\bfees?\b", r"\bdeduct(?:ed|ion|s)?\b"],
    },
}

CONFUSION_SIGNALS = [
    r"hidden", r"\bwhy\b", r"didn'?t know", r"did not know", r"not (?:informed|told|mentioned|shown|clear)",
    r"without (?:inform|notice|consent|telling)", r"unexpected", r"\bextra\b", r"deduct", r"\bcut\b",
    r"surpris", r"no clarity", r"unclear", r"confus", r"explain", r"\?", r"how much", r"what (?:is|are) (?:this|these)",
    r"too (?:much|high|many)", r"so much", r"high charges?", r"zero brokerage", r"\bfree\b", r"misleading",
    r"cheat", r"scam", r"looted?", r"charging", r"overcharg", r"wrong(?:ly)? charged",
]
STRONG_SIGNALS = [
    r"hidden", r"\bwhy\b", r"didn'?t know", r"did not know", r"not (?:informed|told|mentioned|shown|clear)",
    r"without (?:inform|notice|consent|telling)", r"unexpected", r"deduct", r"misleading", r"overcharg",
]


def _match(patterns: list[str], text: str) -> list[str]:
    hits = []
    for p in patterns:
        m = re.search(p, text)
        if m:
            hits.append(m.group(0))
    return hits


def detect_fee_issue(
    reviews: list[dict[str, Any]],
    min_evidence: int = 3,
    describer: Callable[[dict[str, Any], list[dict[str, Any]]], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    min_evidence = max(2, min_evidence)
    per_cat: dict[str, list[dict[str, Any]]] = {k: [] for k in FEE_CATEGORIES}
    fee_mentions = 0
    seen_text: dict[str, set[str]] = {k: set() for k in FEE_CATEGORIES}

    for r in reviews:
        text = r.get("clean_text") or r["review_text"].lower()
        matched_any = False
        specific_hit = False
        for cat, spec in FEE_CATEGORIES.items():
            if cat == "unspecified_charges" and specific_hit:
                continue
            terms = _match(spec["patterns"], text)
            if not terms:
                continue
            matched_any = True
            if cat != "unspecified_charges":
                specific_hit = True
            signals = _match(CONFUSION_SIGNALS, text)
            sentiment = r.get("sentiment")
            if sentiment == "positive":
                # Praise such as "zero brokerage, great app" is not confusion; only
                # strong signals count from otherwise-positive reviews.
                signals = _match(STRONG_SIGNALS, text)
                if not signals:
                    continue
            elif not signals and sentiment != "negative":
                continue
            key = comparison_key(r["review_text"])
            if key in seen_text[cat]:
                continue  # copy-pasted duplicates are not independent evidence
            seen_text[cat].add(key)
            per_cat[cat].append(
                {
                    "review_id": r["review_id"],
                    "review_date": r["review_date"],
                    "rating": r["rating"],
                    "review_text": r["review_text"],
                    "fee_terms": terms,
                    "confusion_signals": signals or ["negative sentiment"],
                }
            )
        fee_mentions += int(matched_any)

    counts = {cat: len(ev) for cat, ev in per_cat.items()}
    eligible = {c: n for c, n in counts.items() if n >= min_evidence}
    if eligible:
        # Strongest evidence wins; on a tie a named fee beats the generic category.
        best = max(eligible, key=lambda c: (eligible[c], c != "unspecified_charges"))
    else:
        return {
            "status": C.INSUFFICIENT_EVIDENCE,
            "fee_name": None,
            "fee_category": None,
            "confusion_description": (
                f"No fee or charge was raised with confusion/complaint signals by at least {min_evidence} "
                f"independent reviews. A recurring fee misunderstanding is not established."
            ),
            "supporting_review_ids": [],
            "evidence": [],
            "evidence_count": 0,
            "confidence": 0.0,
            "confidence_level": "none",
            "candidate_counts": counts,
            "fee_mentioning_reviews": fee_mentions,
            "min_evidence_required": min_evidence,
        }

    evidence = per_cat[best]
    n = len(evidence)
    signal_counts = Counter(s for e in evidence for s in e["confusion_signals"])
    term_counts = Counter(t for e in evidence for t in e["fee_terms"])
    share = n / max(fee_mentions, 1)
    confidence = round(min(1.0, n / (min_evidence * 3)) * 0.6 + min(1.0, share) * 0.3
                       + (0.1 if best != "unspecified_charges" else 0.0), 2)
    level = "high" if confidence >= 0.7 else "medium" if confidence >= 0.45 else "low"
    top_signals = ", ".join(f"“{s}” ({c})" for s, c in signal_counts.most_common(4))
    result = {
        "status": "identified",
        "fee_name": FEE_CATEGORIES[best]["label"],
        "fee_category": best,
        "confusion_description": (
            f"{n} independent reviews mention {FEE_CATEGORIES[best]['label'].lower()} together with "
            f"confusion or complaint signals (most common: {top_signals})."
        ),
        "description_source": "rule-based summary of evidence",
        "supporting_review_ids": [e["review_id"] for e in evidence],
        "evidence": evidence,
        "evidence_count": n,
        "fee_terms_seen": dict(term_counts.most_common()),
        "confidence": confidence,
        "confidence_level": level,
        "confidence_method": "heuristic: evidence volume, share of fee-related reviews, category specificity",
        "candidate_counts": counts,
        "fee_mentioning_reviews": fee_mentions,
        "min_evidence_required": min_evidence,
    }
    if describer is not None:
        try:
            refined = describer(result, evidence)
        except Exception as exc:
            log.warning("LLM fee description failed: %s", exc)
            refined = None
        if refined and refined.get("confusion_description"):
            cited = [i for i in refined.get("supporting_review_ids", []) if i in result["supporting_review_ids"]]
            if cited:  # only accept descriptions grounded in actual evidence IDs
                result["confusion_description"] = str(refined["confusion_description"])[:600]
                result["description_source"] = "llm summary of evidence reviews"
                result["description_review_ids"] = cited
    return result
