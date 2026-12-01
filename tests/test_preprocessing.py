from datetime import date

from src.preprocessing.cleaning import clean_reviews
from src.preprocessing.date_filter import filter_by_date, resolve_window
from src.preprocessing.deduplication import deduplicate


def _r(rid, text="Synthetic text here", d="2026-11-10", rating=3):
    return {"review_id": rid, "review_text": text, "review_date": d, "rating": rating}


def test_duplicate_ids_removed():
    unique, removed = deduplicate([_r("a"), _r("a", "other"), _r("b")])
    assert [r["review_id"] for r in unique] == ["a", "b"]
    assert removed[0]["duplicate_reason"] == "same review_id"


def test_generated_id_content_duplicates_removed_but_distinct_ids_kept():
    rows = [_r("real1", "Good app"), _r("real2", "Good app"), _r("gen_abc", "good app!")]
    unique, removed = deduplicate(rows)
    # two different customers wrote the same words: both kept
    assert {r["review_id"] for r in unique} == {"real1", "real2"}
    assert removed[0]["review_id"] == "gen_abc"


def test_reviews_outside_window_excluded():
    start, end = resolve_window(12, end=date(2026, 11, 30))
    assert start == date(2026, 9, 8)
    inside, outside = filter_by_date([_r("in", d="2026-11-01"), _r("old", d="2026-08-01"),
                                      _r("future", d="2026-12-05"), _r("edge", d="2026-09-08")], start, end)
    assert {r["review_id"] for r in inside} == {"in", "edge"}
    assert {r["review_id"] for r in outside} == {"old", "future"}


def test_explicit_window_validated():
    import pytest

    with pytest.raises(ValueError):
        resolve_window(12, start="2026-11-30", end="2026-11-01")


def test_cleaning_preserves_original_and_masks_pii():
    original = "Call me at 9876543210 or x@y.com   — app   CRASHES"
    out = clean_reviews([_r("a", original)])[0]
    assert out["review_text"] == original
    assert "9876543210" not in out["clean_text"] and "x@y.com" not in out["clean_text"]
    assert out["clean_text"] == out["clean_text"].lower()


def test_short_reviews_not_informative():
    out = clean_reviews([_r("a", "good"), _r("b", "nice app 👍"), _r("c", "withdrawal stuck for three days now")])
    assert [r["informative"] for r in out] == [False, False, True]
