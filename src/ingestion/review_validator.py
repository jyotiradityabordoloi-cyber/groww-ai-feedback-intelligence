"""Row-level validation. Invalid rows are reported with reasons, never silently dropped."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.utils.dates import parse_date
from src.utils.text_utils import comparison_key, normalize_text, short_hash


@dataclass
class ValidationReport:
    valid: list[dict[str, Any]]
    invalid: list[dict[str, Any]]  # {"row": n, "review_id": ..., "reasons": [...], "record": {...}}
    duplicate_ids: list[str] = field(default_factory=list)
    generated_ids: int = 0

    @property
    def summary(self) -> dict[str, int]:
        return {
            "total_rows": len(self.valid) + len(self.invalid),
            "valid_rows": len(self.valid),
            "invalid_rows": len(self.invalid),
            "duplicate_ids": len(self.duplicate_ids),
            "generated_ids": self.generated_ids,
        }


def _parse_rating(value: Any) -> int | None:
    if value is None:
        return None
    try:
        f = float(str(value).strip())
    except ValueError:
        return None
    if not f.is_integer():
        return None
    return int(f)


def fallback_review_id(text: str, review_date: str, rating: Any) -> str:
    """Stable ID derived from content, so re-uploads of the same review map to the same ID."""
    return "gen_" + short_hash(f"{comparison_key(text)}|{review_date}|{rating}")


def validate_reviews(records: list[dict[str, Any]]) -> ValidationReport:
    valid: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    duplicates: list[str] = []
    generated = 0

    for i, rec in enumerate(records, start=1):
        reasons: list[str] = []
        text_raw = rec.get("review_text")
        text = text_raw if isinstance(text_raw, str) else ("" if text_raw is None else str(text_raw))
        if not normalize_text(text):
            reasons.append("empty review text")

        d = parse_date(rec.get("review_date"))
        if d is None:
            reasons.append(f"invalid date: {rec.get('review_date')!r}")

        rating = _parse_rating(rec.get("rating"))
        if rating is None or not 1 <= rating <= 5:
            reasons.append(f"rating must be an integer 1-5, got {rec.get('rating')!r}")

        rid = rec.get("review_id")
        rid = str(rid).strip() if rid not in (None, "") else ""
        if not rid and not reasons:
            rid = fallback_review_id(text, d.isoformat(), rating)
            generated += 1

        if reasons:
            invalid.append({"row": i, "review_id": rid or None, "reasons": reasons, "record": rec})
            continue

        if rid in seen_ids:
            duplicates.append(rid)
            invalid.append(
                {
                    "row": i,
                    "review_id": rid,
                    "reasons": [f"duplicate review_id (first seen on row {seen_ids[rid]})"],
                    "record": rec,
                    "duplicate": True,
                }
            )
            continue
        seen_ids[rid] = i

        out = dict(rec)
        out.update(
            {
                "review_id": rid,
                "review_text": text,  # original wording preserved for quotations
                "rating": rating,
                "review_date": d.isoformat(),
                "source": rec.get("source") or "csv_upload",
            }
        )
        valid.append(out)

    return ValidationReport(valid=valid, invalid=invalid, duplicate_ids=duplicates, generated_ids=generated)
