from datetime import date

import numpy as np

from config import constants as C
from src.intelligence.clustering import cluster_embeddings
from src.intelligence.embeddings import Embedder
from src.intelligence.quote_extraction import extract_quotes, verify_quotes
from src.intelligence.sentiment import analyze_sentiment, classify_sentiment
from src.intelligence.theme_extraction import build_themes
from src.preprocessing.cleaning import clean_reviews
from tests.conftest import make_reviews


def _pipeline(reviews):
    rs = analyze_sentiment(clean_reviews(reviews))
    X = Embedder("tfidf").encode([r["clean_text"] for r in rs])
    res = cluster_embeddings(X)
    themes = build_themes(rs, res, total_reviews=len(rs), end_date=date(2026, 11, 30))
    return rs, res, themes


def test_sentiment_categories():
    assert classify_sentiment("worst app, money stuck", 1) == "negative"
    assert classify_sentiment("easy and smooth", 5) == "positive"
    assert classify_sentiment("it is an app", 3) == "neutral"
    assert classify_sentiment("not good, crashes", 3) == "negative"


def test_more_than_five_clusters_capped_at_five_themes():
    # 8 well-separated synthetic blobs in 8 dimensions
    rng = np.random.default_rng(0)
    X = np.vstack([np.eye(8)[i] * 5 + rng.normal(0, 0.05, (12, 8)) for i in range(8)])
    res = cluster_embeddings(X, max_clusters=8)
    assert 0 < res.k <= C.MAX_THEMES
    assert set(res.labels) - {-1} == set(range(res.k))


def test_too_few_reviews_graceful_fallback():
    X = np.random.default_rng(1).normal(size=(4, 5))
    res = cluster_embeddings(X)
    assert res.k == 0 and (res.labels == -1).all() and "at least" in res.note


def test_themes_found_and_traceable():
    reviews = make_reviews(per_topic=8)
    rs, res, themes = _pipeline(reviews)
    assert 2 <= len(themes) <= C.MAX_THEMES
    ids = {r["review_id"] for r in rs}
    for t in themes:
        assert t["review_count"] == len(t["review_ids"])
        assert set(t["review_ids"]) <= ids
        assert 0 <= t["priority_score"] <= 100
        assert set(t["sentiment_distribution"]) == {"positive", "neutral", "negative"}
    assert [t["rank"] for t in themes] == list(range(1, len(themes) + 1))


def test_quotes_are_exact_original_text():
    reviews = make_reviews(per_topic=8)
    rs, res, themes = _pipeline(reviews)
    by_id = {r["review_id"]: r for r in rs}
    out = extract_quotes(themes[:3], by_id)
    assert out["status"] == "complete" and len(out["quotes"]) == 3
    originals = {r["review_id"]: r["review_text"] for r in reviews}
    for q in out["quotes"]:
        assert q["quote"] == originals[q["review_id"]]
    assert verify_quotes(out["quotes"], by_id) == []
    tampered = [{**out["quotes"][0], "quote": out["quotes"][0]["quote"] + " (edited)"}]
    assert verify_quotes(tampered, by_id)


def test_quotes_insufficient_when_no_eligible_reviews():
    out = extract_quotes([], {})
    assert out["status"] == C.INSUFFICIENT_EVIDENCE and out["quotes"] == []


def test_quotes_skip_reviews_with_personal_data():
    theme = {"theme_id": 0, "name": "t", "representative_review_ids": ["a", "b"], "review_ids": ["a", "b"],
             "sentiment_distribution": {"positive": 0, "neutral": 0, "negative": 2}}
    by_id = {"a": {"review_id": "a", "review_text": "Call me on 9876543210 about the withdrawal issue please",
                   "review_date": "2026-11-01", "rating": 1, "sentiment": "negative"},
             "b": {"review_id": "b", "review_text": "Withdrawal is stuck for five days with no reply from support",
                   "review_date": "2026-11-01", "rating": 1, "sentiment": "negative"}}
    out = extract_quotes([theme], by_id, n=1)
    assert out["quotes"][0]["review_id"] == "b"
