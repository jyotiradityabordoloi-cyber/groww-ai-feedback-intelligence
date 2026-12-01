from config import constants as C
from src.intelligence.fee_issue_detection import detect_fee_issue
from src.intelligence.sentiment import analyze_sentiment
from src.preprocessing.cleaning import clean_reviews
from tests.conftest import make_reviews


def _prep(rows):
    return analyze_sentiment(clean_reviews(rows))


def _row(rid, text, rating=1):
    return {"review_id": rid, "review_text": text, "rating": rating, "review_date": "2026-11-20"}


def test_recurring_dp_issue_identified_with_ids():
    rows = _prep(make_reviews(per_topic=6))
    res = detect_fee_issue(rows, min_evidence=3)
    assert res["status"] == "identified"
    assert res["fee_category"] == "dp_charges"
    assert res["evidence_count"] == len(res["supporting_review_ids"]) >= 3
    ids = {r["review_id"] for r in rows}
    assert set(res["supporting_review_ids"]) <= ids
    assert 0 < res["confidence"] <= 1
    for e in res["evidence"]:
        assert e["fee_terms"] and e["confusion_signals"]


def test_no_fee_issue_returns_insufficient_evidence():
    rows = _prep(make_reviews(per_topic=6, topics=("withdrawal", "crash", "easy")))
    res = detect_fee_issue(rows, min_evidence=3)
    assert res["status"] == C.INSUFFICIENT_EVIDENCE
    assert res["fee_name"] is None and res["supporting_review_ids"] == []


def test_single_mention_is_not_recurring():
    rows = _prep([_row("a", "why were dp charges deducted from my account?"),
                  _row("b", "app crashes all the time"), _row("c", "withdrawal stuck")])
    assert detect_fee_issue(rows, min_evidence=3)["status"] == C.INSUFFICIENT_EVIDENCE


def test_praise_mentioning_fees_is_not_confusion():
    rows = _prep([_row(str(i), "zero brokerage and low charges, great app for beginners", 5) for i in range(6)])
    assert detect_fee_issue(rows, min_evidence=3)["status"] == C.INSUFFICIENT_EVIDENCE


def test_copy_pasted_reviews_count_once():
    text = "hidden dp charges deducted without informing me"
    rows = _prep([_row(f"id{i}", text) for i in range(5)])
    res = detect_fee_issue(rows, min_evidence=3)
    assert res["status"] == C.INSUFFICIENT_EVIDENCE
    assert res["candidate_counts"]["dp_charges"] == 1


def test_misspelled_brokerage_detected():
    rows = _prep([_row("1", "too much brokrage charges on every order"),
                  _row("2", "heavy brokrage fee cut, why so high"),
                  _row("3", "brockarage charges should be shown before order, hidden charges"),
                  _row("4", "broker charges too high for intraday")])
    res = detect_fee_issue(rows, min_evidence=3)
    assert res["status"] == "identified" and res["fee_category"] == "brokerage"


def test_min_evidence_floor_is_two():
    rows = _prep([_row("1", "why dp charges deducted?")])
    assert detect_fee_issue(rows, min_evidence=1)["min_evidence_required"] == 2


def test_llm_description_only_accepted_when_grounded():
    rows = _prep(make_reviews(per_topic=6))
    ungrounded = detect_fee_issue(rows, 3, describer=lambda r, ev: {"confusion_description": "made up",
                                                                       "supporting_review_ids": ["not_an_id"]})
    assert ungrounded["description_source"] == "rule-based summary of evidence"
    grounded = detect_fee_issue(rows, 3, describer=lambda r, ev: {
        "confusion_description": "Customers did not expect DP charges on sell orders.",
        "supporting_review_ids": [ev[0]["review_id"]]})
    assert grounded["description_source"].startswith("llm")
