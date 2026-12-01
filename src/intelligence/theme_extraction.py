"""Turn clusters into described, ranked themes.

Theme names come from class-based TF-IDF keywords (deterministic). If an LLM
namer is supplied it may propose a clearer name/description from the keywords
and sample reviews, but counts, percentages and review IDs are always computed
here from the data.

Priority score (0-100) is an ANALYTICAL PRIORITY SCORE combining frequency,
negative share, recency and severity-term share. It is not a measure of
business impact.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from typing import Any, Callable

import numpy as np

from config import constants as C
from src.intelligence.clustering import ClusteringResult
from src.intelligence.sentiment import sentiment_distribution
from src.utils.logging import get_logger

log = get_logger(__name__)

SEVERITY_TERMS = (
    "money", "fund", "funds", "withdraw", "withdrawal", "loss", "lost", "fraud", "scam", "deducted",
    "stuck", "blocked", "crash", "not executed", "order failed", "can't login", "cannot login",
    "unable to login", "otp", "refund", "debited", "account frozen", "kyc", "rejected",
)

Namer = Callable[[dict[str, Any]], dict[str, str] | None]


def _keywords_per_cluster(texts: list[str], labels: np.ndarray, top_n: int = 6) -> dict[int, list[str]]:
    from sklearn.feature_extraction.text import CountVectorizer

    clusters = sorted(set(labels) - {-1})
    if not clusters:
        return {}
    docs = [" ".join(t for t, l in zip(texts, labels) if l == c) for c in clusters]
    extra_stop = ["app", "apps", "groww", "please", "plz", "pls", "using", "use", "used", "just", "also", "really",
                  "dont", "don", "im", "ive", "able", "time", "like", "make", "need", "want", "application",
                  # generic sentiment words describe tone, not topic
                  "good", "nice", "best", "great", "super", "excellent", "awesome", "bad", "worst", "very",
                  "amazing", "love", "superb", "poor", "better", "thanks", "thank", "wonderful", "fantastic"]
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    vec = CountVectorizer(stop_words=list(ENGLISH_STOP_WORDS.union(extra_stop)), ngram_range=(1, 2),
                          min_df=1, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]+\b")
    try:
        tf = vec.fit_transform(docs).toarray().astype(float)
    except ValueError:  # empty vocabulary
        return {c: [] for c in clusters}
    vocab = np.array(vec.get_feature_names_out())
    tf_norm = tf / (tf.sum(axis=1, keepdims=True) + 1e-9)
    avg = tf.sum(axis=0) / len(clusters)
    idf = np.log(1 + (tf.sum() / len(clusters)) / (avg + 1e-9))
    ctfidf = tf_norm * idf
    out: dict[int, list[str]] = {}
    for row, c in enumerate(clusters):
        order = np.argsort(-ctfidf[row])
        words: list[str] = []
        for i in order:
            w = vocab[i]
            if tf[row, i] < 2 and len(words) >= 2:
                continue
            if any(w in x or x in w for x in words):
                continue
            words.append(w)
            if len(words) >= top_n:
                break
        out[c] = words
    return out


def _severity_share(texts: list[str]) -> float:
    if not texts:
        return 0.0
    hits = sum(1 for t in texts if any(re.search(rf"\b{re.escape(s)}\b", t) for s in SEVERITY_TERMS))
    return hits / len(texts)


def build_themes(
    reviews: list[dict[str, Any]],
    clustering: ClusteringResult,
    total_reviews: int,
    end_date: date,
    namer: Namer | None = None,
    ranking: str = "priority",
) -> list[dict[str, Any]]:
    """`reviews` must be aligned with clustering.labels (same order)."""
    labels = clustering.labels
    texts = [r.get("clean_text") or r["review_text"].lower() for r in reviews]
    keywords = _keywords_per_cluster(texts, labels)
    # Recency is measured against the data actually collected, not the requested
    # window: "recent" = the last quarter of the covered span (max RECENCY_DAYS).
    dates = sorted(r["review_date"] for r in reviews) or [end_date.isoformat()]
    data_end = date.fromisoformat(dates[-1])
    span_days = (data_end - date.fromisoformat(dates[0])).days + 1
    recency_days = max(1, min(C.RECENCY_DAYS, -(-span_days // 4)))
    use_recency = span_days >= 7
    recent_cutoff = (data_end - timedelta(days=recency_days - 1)).isoformat()
    sims = clustering.similarity if clustering.similarity is not None else np.zeros(len(reviews))

    themes: list[dict[str, Any]] = []
    for c in sorted(set(labels) - {-1}):
        idx = [i for i, l in enumerate(labels) if l == c]
        members = [reviews[i] for i in idx]
        order = sorted(idx, key=lambda i: -float(sims[i]))
        dist = sentiment_distribution(members)
        kw = keywords.get(c, [])
        name = " / ".join(w.title() for w in kw[:3]) or f"Theme {c + 1}"
        theme = {
            "theme_id": int(c),
            "name": name,
            "keywords": kw,
            "description": (
                f"Reviews most distinctively mention: {', '.join(kw)}." if kw else "Keyword extraction unavailable."
            ),
            "name_source": "keywords",
            "review_count": len(members),
            "percentage": round(100.0 * len(members) / max(total_reviews, 1), 1),
            "sentiment_distribution": dist,
            "negative_share": round(dist["negative"] / max(len(members), 1), 3),
            "recent_share": round(sum(1 for m in members if m["review_date"] >= recent_cutoff) / len(members), 3),
            "recency_window_days": recency_days if use_recency else None,
            "data_span_days": span_days,
            "severity_share": round(_severity_share([texts[i] for i in idx]), 3),
            "avg_rating": round(float(np.mean([m["rating"] for m in members])), 2),
            "review_ids": [reviews[i]["review_id"] for i in idx],
            "representative_review_ids": [reviews[i]["review_id"] for i in order[:5]],
            "supporting_examples": [
                {
                    "review_id": reviews[i]["review_id"],
                    "review_text": reviews[i]["review_text"],
                    "review_date": reviews[i]["review_date"],
                    "rating": reviews[i]["rating"],
                }
                for i in order[:3]
            ],
            # Spread sample for LLM naming/summaries: the 3 most central reviews plus reviews
            # evenly spaced across the rest, so a mixed cluster is not described by its core alone.
            "naming_samples": [reviews[i]["review_text"] for i in
                               list(dict.fromkeys(order[:3] + order[3::max(1, (len(order) - 3) // 7)]))[:10]],
        }
        if namer is not None:
            try:
                proposed = namer(theme)
            except Exception as exc:  # naming is optional; never block analysis
                log.warning("LLM theme naming failed: %s", exc)
                proposed = None
            if proposed and proposed.get("name"):
                theme["name"] = str(proposed["name"])[:80]
                theme["description"] = str(proposed.get("description") or theme["description"])[:400]
                theme["name_source"] = "llm (from keywords + sample reviews)"
        themes.append(theme)

    # ------------------------------------------------------------ ranking
    if themes:
        max_count = max(t["review_count"] for t in themes)
        max_recent = max(t["recent_share"] for t in themes) or 1.0
        w = dict(C.PRIORITY_WEIGHTS)
        if not use_recency:  # data spans < 7 days: recency is meaningless, re-weight the rest
            w.pop("recency")
            total_w = sum(w.values())
            w = {k: v / total_w for k, v in w.items()}
        for t in themes:
            comps = {
                "frequency": t["review_count"] / max_count,
                "negative": t["negative_share"],
                "recency": t["recent_share"] / max_recent,
                "severity": t["severity_share"],
            }
            if not use_recency:
                comps.pop("recency")
            t["priority_components"] = {k: round(v, 3) for k, v in comps.items()}
            t["priority_score"] = round(100 * sum(w[k] * comps[k] for k in w), 1)
        key = (lambda t: (-t["priority_score"], -t["review_count"])) if ranking == "priority" else (
            lambda t: (-t["review_count"], -t["priority_score"]))
        themes.sort(key=key)
        for rank, t in enumerate(themes, start=1):
            t["rank"] = rank
    return themes[: C.MAX_THEMES]


def top_themes(themes: list[dict[str, Any]], n: int = C.TOP_THEMES) -> list[dict[str, Any]]:
    return themes[:n]
