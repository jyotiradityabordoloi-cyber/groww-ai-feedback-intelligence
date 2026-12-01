"""Decide which fetched documents may support a fee explanation.

A source is valid when it is on an allowed official domain (HTTPS, exact host
match, not a community path), was fetched successfully with a real title, and
contains text specific to the identified fee. Two distinct valid sources are
required for a complete explainer; otherwise the explainer is marked
incomplete and routed to human review. Conflicting amounts and stale
"last updated" dates are flagged, not resolved automatically.
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from config import constants as C
from src.utils.dates import parse_date, today_utc
from src.utils.text_utils import stable_hash

_AMOUNT = re.compile(r"(?:₹|rs\.?)\s?(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s?%", re.IGNORECASE)


def is_official_url(url: str) -> tuple[bool, str]:
    try:
        p = urlparse(url)
    except ValueError:
        return False, "unparseable URL"
    if p.scheme != "https":
        return False, "not HTTPS"
    host = (p.hostname or "").lower()
    if host not in C.ALLOWED_OFFICIAL_DOMAINS:
        return False, f"domain {host or '?'} is not an official Groww domain"
    if any(p.path.lower().startswith(x) for x in C.EXCLUDED_PATH_PREFIXES):
        return False, "community/user-generated path"
    return True, "ok"


def _amounts(lines: list[str]) -> set[str]:
    out = set()
    for l in lines:
        for m in _AMOUNT.finditer(l):
            out.add(m.group(1) or (m.group(2) + "%"))
    return out


def validate_sources(
    docs: list[dict[str, Any]],
    fee_patterns: list[str],
    required: int = C.REQUIRED_OFFICIAL_SOURCES,
    stale_after_days: int = 365,
) -> dict[str, Any]:
    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    flags: list[str] = []
    seen_content: set[str] = set()

    for d in docs:
        url = d.get("url", "")
        ok, why = is_official_url(url)
        final = d.get("final_url") or url
        if ok and final != url:
            ok, why = is_official_url(final)
            why = f"redirected off official domain: {why}" if not ok else why
        if not ok:
            rejected.append({"url": url, "reason": why})
            continue
        if not d.get("ok"):
            rejected.append({"url": url, "reason": d.get("error") or "not accessible"})
            continue
        specific = [l for l in d.get("relevant_text", [])
                    if any(re.search(p, l, re.IGNORECASE) for p in fee_patterns)]
        if not specific:
            rejected.append({"url": url, "reason": "page does not mention the identified fee"})
            continue
        fingerprint = stable_hash(sorted(specific))
        if fingerprint in seen_content:
            rejected.append({"url": url, "reason": "same fee content as an earlier source (not independent)"})
            continue
        seen_content.add(fingerprint)
        if d.get("last_updated"):
            lu = parse_date(d["last_updated"])
            if lu and lu < today_utc() - timedelta(days=stale_after_days):
                flags.append(f"{url} reports last update {lu.isoformat()} (older than {stale_after_days} days).")
        valid.append({**d, "fee_specific_text": specific[:25]})

    selected = valid[:required]

    # Conflict check: only between the sources actually cited, and only for lines
    # that name the same fee term. Different products' amounts are not conflicts.
    for p in fee_patterns:
        per_source = []
        for v in selected:
            lines = [l for l in v["fee_specific_text"] if re.search(p, l, re.IGNORECASE)]
            amts = _amounts(lines)
            if amts:
                per_source.append((v["url"], amts))
        if len(per_source) >= 2 and not (per_source[0][1] & per_source[1][1]):
            (u1, a1), (u2, a2) = per_source[:2]
            flags.append(
                f"Possible conflict on '{p}': {u1} states {', '.join(sorted(a1))} and {u2} states "
                f"{', '.join(sorted(a2))}. Human review required."
            )
    status = "complete" if len(selected) >= required else "incomplete"
    if status == "incomplete":
        flags.append(
            f"Only {len(selected)} valid official source(s) found; {required} are required. "
            "The fee explainer is incomplete and needs human review."
        )
    return {"status": status, "selected": selected, "valid": valid, "rejected": rejected, "flags": flags,
            "needs_human_review": status != "complete" or bool(flags)}
