"""Text normalisation. `review_text` (original) is never modified; `clean_text` is added."""
from __future__ import annotations

import re
from typing import Any

from src.utils.text_utils import normalize_text

_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")
_REPEAT = re.compile(r"(.)\1{3,}")

# Very short reviews ("good", "nice app 👍") are kept for counts and sentiment
# but excluded from theme clustering: they carry no topic and would otherwise
# form one large "generic praise" cluster.
MIN_INFORMATIVE_CHARS = 15
MIN_INFORMATIVE_WORDS = 4


def clean_text(text: str) -> str:
    """Analysis-only text: PII masked, URLs removed, whitespace normalised, lower-cased."""
    t = normalize_text(text)
    t = _URL.sub(" ", t)
    t = _EMAIL.sub(" [email] ", t)
    t = _PHONE.sub(" [phone] ", t)
    t = _REPEAT.sub(r"\1\1", t)
    return normalize_text(t).lower()


def is_informative(clean: str) -> bool:
    return (len(re.sub(r"[^a-z0-9]", "", clean)) >= MIN_INFORMATIVE_CHARS
            and len(re.findall(r"[a-z0-9]+", clean)) >= MIN_INFORMATIVE_WORDS)


def clean_reviews(reviews: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in reviews:
        row = dict(r)
        row["clean_text"] = clean_text(r["review_text"])
        row["informative"] = is_informative(row["clean_text"])
        out.append(row)
    return out
