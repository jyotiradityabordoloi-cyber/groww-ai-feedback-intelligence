"""Text helpers shared across modules."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

_WS = re.compile(r"\s+")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WORD = re.compile(r"\b[\w'’-]+\b", re.UNICODE)


def normalize_text(text: str) -> str:
    """Unicode-normalise, strip control characters and collapse whitespace."""
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL.sub(" ", text)
    return _WS.sub(" ", text).strip()


def comparison_key(text: str) -> str:
    """Lower-case, punctuation-light form used for duplicate detection."""
    text = normalize_text(text).lower()
    return re.sub(r"[^\w\s]", "", text).strip()


def word_count(text: str) -> int:
    return len(_WORD.findall(text or ""))


def stable_hash(obj) -> str:
    """SHA-256 of a canonical JSON representation."""
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def short_hash(text: str, length: int = 16) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]


def sanitize_for_prompt(text: str, max_chars: int = 600) -> str:
    """Neutralise review text before it is placed inside an LLM prompt.

    Review text is untrusted input. We strip delimiter look-alikes so a review
    cannot close the data block and inject instructions.
    """
    text = normalize_text(text)
    text = text.replace("<<<", "‹‹‹").replace(">>>", "›››").replace("```", "'''")
    return text[:max_chars]
