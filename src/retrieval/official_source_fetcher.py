"""Fetch official documentation pages and extract the text relevant to a fee.

Groww pages are server-rendered Next.js; besides visible HTML we also read the
embedded __NEXT_DATA__ JSON, which carries the pricing tables. Site-wide
navigation text is removed by subtracting lines that also appear on the site's
not-found page (a boilerplate fingerprint), so menu items such as "Brokerage
calculator" do not count as documentation.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable
from urllib.parse import urlparse

from src.utils.dates import today_utc
from src.utils.logging import get_logger
from src.utils.text_utils import normalize_text

log = get_logger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; FeedbackIntelligencePrototype/1.0)"
TIMEOUT = 20
BOILERPLATE_PROBE_PATH = "/pricing/__page-that-does-not-exist__"

GENERIC_FEE_TERMS = [r"charge", r"brokerage", r"\bfee", r"₹", r"\brs\.?\s?\d", r"\btax", r"\bgst\b", r"\bstt\b"]


@dataclass
class SourceDocument:
    url: str
    final_url: str | None
    ok: bool
    status_code: int | None
    title: str
    retrieved_at: str
    relevant_text: list[str] = field(default_factory=list)
    full_text_chars: int = 0
    error: str | None = None
    last_updated: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


HttpGet = Callable[[str], tuple[int, str, str]]  # url -> (status, final_url, html)


def _default_get(url: str) -> tuple[int, str, str]:
    import requests

    resp = requests.get(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en"},
                        timeout=TIMEOUT, allow_redirects=True)
    return resp.status_code, resp.url, resp.text


# Groww's pricing table uses "diffDayValues" for delivery (buy and sell on
# different days) and "sameDayValues" for intraday, matching the page's
# Delivery / Intraday columns.
_COLUMN_LABELS = {"diffDayValues": "Delivery", "sameDayValues": "Intraday"}


def _clean(v: Any) -> str:
    return re.sub(r"<br\s*/?>", " ", str(v)).strip()


def _row_text(obj: dict) -> str | None:
    """Render one pricing-table item as a single readable line, or None."""
    head = next((_clean(obj[k]) for k in ("title", "heading") if isinstance(obj.get(k), str)), None)
    if not head:
        return None
    parts: list[str] = []
    if isinstance(obj.get("subHeading"), str) and obj["subHeading"].strip():
        parts.append(_clean(obj["subHeading"]))
    if obj.get("amount") not in (None, ""):
        parts.append(f"{obj.get('prefix', '')}{obj['amount']}".strip())
    for k in ("value", "description", "description1", "description2"):
        if isinstance(obj.get(k), str) and obj[k].strip():
            parts.append(_clean(obj[k]))
    for key, label in _COLUMN_LABELS.items():
        col = obj.get(key)
        if isinstance(col, dict):
            vals = " ".join(_clean(col[k]) for k in ("titleLine1", "titleLine2") if col.get(k))
            sides = [s for s in ("buy", "sell") if col.get(s) is True]
            if vals:
                parts.append(f"{label}: {vals}" + (f" (on {' & '.join(sides)})" if sides else ""))
    return f"{head}: " + "; ".join(parts) if parts else None


def _flatten_json(obj: Any, out: list[str]) -> None:
    if isinstance(obj, dict):
        row = _row_text(obj)
        if row:
            out.append(row)
        for k, v in obj.items():
            if k in _COLUMN_LABELS:
                continue
            if isinstance(v, (dict, list)):
                _flatten_json(v, out)
            elif isinstance(v, str) and len(v) > 40 and not v.startswith(("http", "/", "#", "(function")):
                out.append(_clean(v))
    elif isinstance(obj, list):
        for v in obj:
            _flatten_json(v, out)


def extract_lines(html: str) -> tuple[str, list[str], str | None]:
    """Return (title, text lines, last-updated string if present)."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    title = normalize_text(soup.title.get_text()) if soup.title else ""
    lines: list[str] = []
    nd = soup.find("script", id="__NEXT_DATA__")
    if nd and nd.string:
        try:
            data = json.loads(nd.string)
            _flatten_json(data.get("props", {}).get("pageProps", {}), lines)
        except (ValueError, AttributeError):
            pass
    for tag in soup(["script", "style", "noscript", "svg", "nav", "header", "footer"]):
        tag.decompose()
    for chunk in soup.get_text("\n").split("\n"):
        t = normalize_text(chunk)
        if len(t) >= 3:
            lines.append(t)
    lines = [re.sub(r"<br\s*/?>", " ", l) for l in lines]
    text = " ".join(lines)
    m = re.search(r"(?:last updated|updated on)[:\s]+([0-9]{1,2}\s\w+\s[0-9]{4}|\w+\s[0-9]{1,2},?\s[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2})",
                  text, re.IGNORECASE)
    return title, list(dict.fromkeys(lines)), (m.group(1) if m else None)


class OfficialSourceFetcher:
    def __init__(self, http_get: HttpGet | None = None):
        self.http_get = http_get or _default_get
        self._boilerplate: dict[str, set[str]] = {}

    def _boilerplate_for(self, url: str) -> set[str]:
        host = urlparse(url).netloc
        if host not in self._boilerplate:
            probe = f"{urlparse(url).scheme}://{host}{BOILERPLATE_PROBE_PATH}"
            try:
                _, _, html = self.http_get(probe)
                _, lines, _ = extract_lines(html)
                self._boilerplate[host] = set(lines)
            except Exception as exc:
                log.info("Boilerplate probe failed for %s: %s", host, exc)
                self._boilerplate[host] = set()
        return self._boilerplate[host]

    def fetch(self, url: str, patterns: list[str] | None = None) -> SourceDocument:
        retrieved = today_utc().isoformat()
        try:
            status, final_url, html = self.http_get(url)
        except Exception as exc:
            return SourceDocument(url=url, final_url=None, ok=False, status_code=None, title="",
                                  retrieved_at=retrieved, error=f"{type(exc).__name__}: {exc}")
        if status != 200:
            return SourceDocument(url=url, final_url=final_url, ok=False, status_code=status, title="",
                                  retrieved_at=retrieved, error=f"HTTP {status}")
        title, lines, updated = extract_lines(html)
        boiler = self._boilerplate_for(url)
        # Drop navigation (lines shared with the not-found page) and title/meta lines.
        title_key = title.lower()
        content = [l for l in lines if l not in boiler and l.lower() != title_key
                   and not (title_key and title_key.split(" - ")[0] in l.lower() and len(l) < len(title) + 120
                            and not re.search(r"\d", l))]
        pats = [*(patterns or []), *GENERIC_FEE_TERMS] if patterns else GENERIC_FEE_TERMS
        specific = [l for l in content if patterns and any(re.search(p, l, re.IGNORECASE) for p in patterns)]
        generic = [l for l in content if l not in specific and any(re.search(p, l, re.IGNORECASE) for p in pats)]
        relevant = [l[:600] for l in (specific + generic)][:40]
        doc = SourceDocument(url=url, final_url=final_url, ok=True, status_code=status, title=title,
                             retrieved_at=retrieved, relevant_text=relevant,
                             full_text_chars=sum(len(l) for l in content), last_updated=updated)
        if not title:
            doc.ok = False
            doc.error = "Page has no title (likely a not-found page served with HTTP 200)."
        return doc

    def fetch_many(self, urls: list[str], patterns: list[str] | None = None) -> list[SourceDocument]:
        return [self.fetch(u, patterns) for u in urls]
