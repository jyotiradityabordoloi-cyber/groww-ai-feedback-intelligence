from datetime import date, datetime, timedelta

import pytest

from src.ingestion.csv_loader import CSVValidationError, dataframe_to_records, load_reviews_csv
from src.ingestion.google_play import fetch_google_play_reviews
from src.ingestion.review_validator import fallback_review_id, validate_reviews


def test_empty_csv_gives_clear_error():
    with pytest.raises(CSVValidationError, match="empty"):
        load_reviews_csv(b"")


def test_header_only_csv_rejected():
    with pytest.raises(CSVValidationError, match="no review rows"):
        load_reviews_csv(b"review_id,review_text,review_date,rating\n")


def test_missing_required_columns_rejected():
    with pytest.raises(CSVValidationError, match="Missing required column"):
        load_reviews_csv(b"id,text\n1,hello\n")


def test_column_aliases_from_play_export():
    df = load_reviews_csv(b"reviewId,content,score,at\nabc,Synthetic text,4,2026-11-01 10:00:00\n")
    assert set(["review_id", "review_text", "rating", "review_date"]) <= set(df.columns)
    rec = dataframe_to_records(df)[0]
    assert rec["review_id"] == "abc" and rec["source"] == "csv_upload"


def test_invalid_ratings_and_dates_are_flagged_not_dropped_silently():
    rows = [
        {"review_id": "a", "review_text": "fine", "rating": "6", "review_date": "2026-11-01"},
        {"review_id": "b", "review_text": "fine", "rating": "4.5", "review_date": "2026-11-01"},
        {"review_id": "c", "review_text": "fine", "rating": "4", "review_date": "not a date"},
        {"review_id": "d", "review_text": "   ", "rating": "4", "review_date": "2026-11-01"},
        {"review_id": "e", "review_text": "fine", "rating": "5", "review_date": "2026-11-01"},
    ]
    rep = validate_reviews(rows)
    assert [r["review_id"] for r in rep.valid] == ["e"]
    reasons = {r["review_id"]: " ".join(r["reasons"]) for r in rep.invalid}
    assert "rating" in reasons["a"] and "rating" in reasons["b"]
    assert "invalid date" in reasons["c"]
    assert "empty review text" in reasons["d"]
    assert rep.summary["invalid_rows"] == 4


def test_duplicate_ids_reported():
    rows = [{"review_id": "x", "review_text": "t1", "rating": 3, "review_date": "2026-11-01"},
            {"review_id": "x", "review_text": "t2", "rating": 3, "review_date": "2026-11-02"}]
    rep = validate_reviews(rows)
    assert len(rep.valid) == 1 and rep.duplicate_ids == ["x"]
    assert rep.invalid[0]["duplicate"] is True


def test_fallback_id_is_stable_and_generated():
    rows = [{"review_text": "Synthetic text", "rating": 2, "review_date": "2026-11-03"}]
    a = validate_reviews(rows).valid[0]["review_id"]
    b = validate_reviews(rows).valid[0]["review_id"]
    assert a == b == fallback_review_id("Synthetic text", "2026-11-03", 2)
    assert a.startswith("gen_")


def _fake_play(pages):
    calls = []

    def fetch(app_id, lang, country, count, continuation_token=None):
        calls.append({"token": continuation_token, "count": count, "lang": lang, "country": country})
        idx = 0 if continuation_token is None else continuation_token
        batch = pages[idx] if idx < len(pages) else []
        return batch, (idx + 1 if idx + 1 < len(pages) else None)

    return fetch, calls


def _raw(i, d):
    return {"reviewId": f"gp_{i}", "content": f"synthetic {i}", "score": 3, "at": datetime(d.year, d.month, d.day, 12),
            "thumbsUpCount": 1, "userName": "SHOULD NOT BE STORED", "replyContent": None}


def test_google_play_pagination_stops_at_window_start():
    today = date(2026, 11, 30)
    p1 = [_raw(i, today - timedelta(days=i)) for i in range(0, 5)]
    p2 = [_raw(i, today - timedelta(days=i * 10)) for i in range(5, 12)]  # crosses the 12-week boundary
    fetch, calls = _fake_play([p1, p2, [_raw(99, today)]])
    res = fetch_google_play_reviews("com.nextbillion.groww", "in", "en", weeks=12, max_reviews=1000,
                                    batch_size=5, fetch_fn=fetch, today=today)
    assert res.stopped_because == "window_start_reached"
    assert len(calls) == 2 and calls[1]["token"] == 1
    assert all(c["country"] == "in" and c["lang"] == "en" for c in calls)
    assert all(r["review_date"] >= res.window_start for r in res.reviews)
    assert "userName" not in str(res.reviews)
    assert {"review_id", "review_text", "rating", "review_date", "thumbs_up", "developer_response"} <= set(res.reviews[0])


def test_google_play_respects_max_reviews_and_handles_errors():
    today = date(2026, 11, 30)
    fetch, _ = _fake_play([[_raw(i, today) for i in range(10)]])
    res = fetch_google_play_reviews("x", weeks=12, max_reviews=4, batch_size=10, fetch_fn=fetch, today=today)
    assert len(res.reviews) == 4 and res.stopped_because == "max_reviews_reached"

    def boom(*a, **k):
        raise ConnectionError("offline")

    res = fetch_google_play_reviews("x", weeks=12, max_reviews=4, fetch_fn=boom, today=today)
    assert res.reviews == [] and res.stopped_because == "error" and "offline" in res.errors[0]
