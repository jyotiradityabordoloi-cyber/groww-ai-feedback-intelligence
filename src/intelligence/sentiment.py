"""Sentiment: positive / neutral / negative per review.

Method (deterministic and explainable): the star rating sets a prior and a
small domain lexicon adjusts it. A 3-star review is decided by the lexicon; a
1-2 star review is negative unless the text is clearly positive, and vice versa.
Sentiment alone never decides product priority (see theme ranking).
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

POSITIVE = {
    "good", "great", "excellent", "awesome", "nice", "best", "love", "easy", "smooth", "helpful",
    "fast", "simple", "amazing", "superb", "user friendly", "convenient", "reliable", "fantastic",
    "transparent", "recommend", "satisfied", "perfect", "wonderful", "useful", "thanks", "thank you",
}
NEGATIVE = {
    "bad", "worst", "poor", "terrible", "horrible", "useless", "scam", "fraud", "cheat", "cheated",
    "hidden", "crash", "crashes", "crashed", "bug", "bugs", "glitch", "slow", "lag", "stuck", "not working",
    "doesn't work", "does not work", "unable", "can't", "cannot", "failed", "failure", "error", "problem",
    "issue", "issues", "loss", "lost", "waste", "pathetic", "disappointed", "frustrat", "annoying",
    "no response", "not responding", "deducted", "overcharged", "extra charges", "complaint", "delay",
    "delayed", "pending", "blocked", "freeze", "hang", "logout", "logged out", "rubbish", "irritating",
}
NEGATORS = re.compile(r"\b(not|no|never|n't)\s+(?:\w+\s+){0,1}$")


def _lexicon_score(text: str) -> int:
    t = f" {text.lower()} "
    score = 0
    for term in POSITIVE:
        for m in re.finditer(rf"(?<![a-z]){re.escape(term)}(?![a-z])", t):
            prefix = t[max(0, m.start() - 12): m.start()]
            score += -1 if NEGATORS.search(prefix) else 1
    for term in NEGATIVE:
        pattern = rf"(?<![a-z]){re.escape(term)}" + ("" if term.endswith("frustrat") else r"(?![a-z])")
        score -= len(re.findall(pattern, t))
    return score


def classify_sentiment(text: str, rating: int) -> str:
    lex = _lexicon_score(text)
    if rating >= 4:
        return "negative" if lex <= -2 else "positive"
    if rating <= 2:
        return "positive" if lex >= 3 else "negative"
    if lex >= 1:
        return "positive"
    if lex <= -1:
        return "negative"
    return "neutral"


def analyze_sentiment(reviews: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in reviews:
        row = dict(r)
        row["sentiment"] = classify_sentiment(r.get("clean_text") or r["review_text"], int(r["rating"]))
        out.append(row)
    return out


def sentiment_distribution(reviews: list[dict[str, Any]]) -> dict[str, int]:
    c = Counter(r.get("sentiment", "neutral") for r in reviews)
    return {k: int(c.get(k, 0)) for k in ("positive", "neutral", "negative")}
