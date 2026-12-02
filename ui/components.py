"""Reusable UI building blocks.

All user-derived text (review text, theme names written by the LLM, URLs) goes through
`esc()` before it is placed in HTML: review text is untrusted input.
"""
from __future__ import annotations

import html
from typing import Any, Iterable

import pandas as pd
import streamlit as st

from ui.theme import SENTIMENT_COLORS

# Status vocabulary from the backend mapped to a visual tone.
STATUS_TONE = {
    "pending": "amber", "awaiting_approval": "amber", "in_progress": "amber",
    "approved": "green", "succeeded": "green", "completed": "green", "complete": "green", "identified": "accent",
    "generated": "blue", "configured": "green", "authorised": "green", "connected": "green", "passed": "green",
    "rejected": "red", "failed": "red", "error": "red", "partially_completed": "amber",
    "superseded": "gray", "not_started": "gray", "none": "gray", "not configured": "gray",
    "not authorised": "gray", "insufficient_evidence": "gray", "missing": "gray", "skipped": "gray",
}

STATUS_LABEL = {
    "not_started": "Not started", "in_progress": "In progress", "awaiting_approval": "Awaiting approval",
    "partially_completed": "Partially completed", "insufficient_evidence": "Insufficient evidence",
    "succeeded": "Succeeded", "failed": "Failed", "pending": "Pending", "approved": "Approved",
    "rejected": "Rejected", "superseded": "Superseded", "completed": "Completed", "identified": "Identified",
    "generated": "Generated", "none": "None",
}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def doc_html(text: Any, style: str = "") -> str:
    """Multi-line plain text as safe HTML. Newlines become <br> because Streamlit's markdown
    step collapses raw newlines inside HTML blocks."""
    body = esc(text).replace("\r\n", "\n").replace("\n", "<br>")
    return f'<div class="gfi-doc"{f" style={chr(34)}{style}{chr(34)}" if style else ""}>{body}</div>'


def html_block(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ------------------------------------------------------------------ text
def icon(name: str, size: int | None = None) -> str:
    """Material Symbols Rounded glyph (the font Streamlit already ships for its own icons)."""
    style = f' style="font-size:{size}px"' if size else ""
    return f'<span class="gfi-icon" aria-hidden="true"{style}>{esc(name)}</span>'


def page_header(title: str, subtitle: str | None = None, eyebrow: str | None = None,
                icon_name: str | None = None) -> None:
    parts = []
    if eyebrow:
        parts.append(f'<div class="gfi-eyebrow">{esc(eyebrow)}</div>')
    parts.append(f'<h1 class="gfi-title">{esc(title)}</h1>')
    if subtitle:
        parts.append(f'<div class="gfi-subtitle">{subtitle}</div>')
    text = "<div>" + "".join(parts) + "</div>"
    if icon_name:
        html_block(f'<div class="gfi-ph"><div class="tile">{icon(icon_name)}</div>{text}</div>')
    else:
        html_block(text)


def section_header(title: str, description: str | None = None) -> None:
    desc = f"<p>{description}</p>" if description else ""
    html_block(f'<div class="gfi-section"><h3>{esc(title)}</h3>{desc}</div>')


# ---------------------------------------------------------------- status
def pill(text: str, tone: str | None = None, dot: bool = True) -> str:
    tone = tone or STATUS_TONE.get(str(text).lower(), "gray")
    label = STATUS_LABEL.get(str(text), str(text))
    return f'<span class="gfi-pill tone-{tone}{"" if dot else " nodot"}">{esc(label)}</span>'


def status_pill(status: str | None) -> str:
    s = status or "not_started"
    return pill(s, STATUS_TONE.get(s, "gray"))


def banner(title: str, body: str = "", tone: str = "blue") -> None:
    html_block(f'<div class="gfi-banner tone-{tone}"><span class="ico"></span><div>'
               f'<div class="t">{esc(title)}</div>{f"<div class=d>{body}</div>" if body else ""}</div></div>')


# ------------------------------------------------------------------ cards
_TONE_ALIAS = {"accent": "teal", None: "teal"}


def kpi_card(label: str, value: Any, sub: str | None = None, tone: str | None = None,
             icon_name: str | None = None, delta: tuple[str, str] | None = None) -> str:
    """KPI card: optional icon circle, value, label, sub-line and a delta badge.

    delta = (text, "up" | "down" | "flat"); only pass real comparisons (e.g. vs the previous run).
    """
    tone = _TONE_ALIAS.get(tone, tone)
    sub_html = f'<div class="gfi-kpi-sub" title="{esc(html.unescape(sub))}">{sub}</div>' if sub else ""
    arrow = {"up": "arrow_upward", "down": "arrow_downward", "flat": "remove"}
    delta_html = (f'<span class="gfi-delta {delta[1]}" title="Change vs the previous run">'
                  f'{icon(arrow.get(delta[1], "remove"), 14)}{esc(delta[0])}</span>' if delta else "")
    ico = f'<div class="ico">{icon(icon_name)}</div>' if icon_name else ""
    # .gfi-kpi is a size container: .kin switches to a stacked layout when the card is narrow.
    return (f'<div class="gfi-card gfi-kpi tone-{tone}"><div class="kin">{ico}<div class="body">'
            f'<div class="gfi-kpi-value">{esc(value)}</div><div class="gfi-kpi-label">{esc(label)}</div>'
            f'{sub_html}{delta_html}</div></div></div>')


def stars(rating: Any) -> str:
    try:
        n = max(0, min(5, int(rating)))
    except (TypeError, ValueError):
        n = 0
    return (f'<span class="gfi-stars" role="img" aria-label="{n} out of 5 stars">'
            + "★" * n + f'<span class="off">{"★" * (5 - n)}</span></span>')


def theme_chip(name: str | None) -> str:
    if not name or name == "Unassigned":
        return '<span class="gfi-tchip none">Unassigned</span>'
    return f'<span class="gfi-tchip">{esc(name)}</span>'


def sentiment_pill(sentiment: str | None) -> str:
    tone = {"positive": "green", "negative": "red", "neutral": "amber"}.get(sentiment or "", "gray")
    return pill((sentiment or "unknown").title(), tone)


def kpi_row(cards: list[str]) -> None:
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        with col:
            html_block(card)


def empty_state(title: str, body: str = "") -> None:
    html_block(f'<div class="gfi-empty"><div class="t">{esc(title)}</div>'
               f'{f"<div class=d>{body}</div>" if body else ""}</div>')


def sentiment_bar(dist: dict[str, int], legend: bool = True) -> str:
    total = sum(dist.get(k, 0) for k in ("positive", "neutral", "negative")) or 1
    segs = "".join(
        f'<span style="width:{100 * dist.get(k, 0) / total:.2f}%;background:{SENTIMENT_COLORS[k]}"></span>'
        for k in ("positive", "neutral", "negative") if dist.get(k, 0)
    )
    leg = ""
    if legend:
        leg = '<div class="gfi-legend">' + "".join(
            f'<span><i style="background:{SENTIMENT_COLORS[k]}"></i>{k.title()} {dist.get(k, 0)}</span>'
            for k in ("positive", "neutral", "negative")) + "</div>"
    return f'<div class="gfi-sbar" role="img" aria-label="Sentiment split">{segs}</div>{leg}'


def quote_html(text: str, meta: str) -> str:
    return f'<div class="gfi-quote"><div class="q">“{esc(text)}”</div><div class="m">{meta}</div></div>'


def fmt_date(iso: Any) -> str:
    """'2026-11-26' -> '26 Nov 2026' (falls back to the input)."""
    from datetime import date

    try:
        d = date.fromisoformat(str(iso)[:10])
        return f"{d.day} {d.strftime('%b %Y')}"
    except ValueError:
        return str(iso or "")


def fmt_range(a: Any, b: Any) -> str:
    """'21 Nov – 1 Dec 2026' style range."""
    from datetime import date

    try:
        d1, d2 = date.fromisoformat(str(a)[:10]), date.fromisoformat(str(b)[:10])
    except ValueError:
        return f"{a} – {b}"
    if d1 == d2:
        return fmt_date(d1.isoformat())
    left = f"{d1.day} {d1.strftime('%b')}" + ("" if d1.year == d2.year else f" {d1.year}")
    return f"{left} – {fmt_date(d2.isoformat())}"


def short_id(review_id: Any) -> str:
    """Short, hover-for-full review ID: keeps traceability without a wall of UUIDs."""
    rid = str(review_id or "")
    short = rid if len(rid) <= 10 else rid[:8]
    return f'<span class="gfi-mono" title="Review ID {esc(rid)}">#{esc(short)}</span>'


def review_meta(r: dict) -> str:
    return f'★{esc(r.get("rating"))} · {esc(fmt_date(r.get("review_date")))} · {short_id(r.get("review_id"))}'


def theme_card_html(t: dict, compact: bool = False) -> str:
    d = t.get("sentiment_distribution") or {}
    neg_share = round(100 * d.get("negative", 0) / max(t.get("review_count", 1), 1))
    head = (f'<div class="gfi-row between"><div class="gfi-row"><span class="gfi-rank">{esc(t.get("rank"))}</span>'
            f'<span class="gfi-theme-name">{esc(t.get("name"))}</span></div>'
            f'{pill(f"Priority {t.get("priority_score")}", "accent", dot=False)}</div>')
    stats = (f'<div class="gfi-stats"><div class="gfi-stat"><div class="v">{esc(t.get("review_count"))}</div>'
             f'<div class="l">reviews</div></div><div class="gfi-stat"><div class="v">{esc(t.get("percentage"))}%</div>'
             f'<div class="l">of analysed</div></div><div class="gfi-stat"><div class="v">{neg_share}%</div>'
             f'<div class="l">negative</div></div><div class="gfi-stat"><div class="v">{esc(t.get("avg_rating"))}</div>'
             f'<div class="l">avg rating</div></div></div>')
    body = sentiment_bar(d, legend=not compact)
    if not compact:
        body += f'<p class="gfi-muted" style="margin:0.7rem 0 0.4rem;font-size:0.88rem">{esc(t.get("description"))}</p>'
    return head + stats + body


# --------------------------------------------------------------- timeline
def timeline(steps: Iterable[dict]) -> None:
    """steps: {title, detail, state in done|current|failed|todo|skipped}"""
    items = "".join(
        f'<li class="{esc(s.get("state", "todo"))}"><span class="dot"></span><div class="t">{esc(s["title"])}</div>'
        f'{f"<div class=d>{esc(s.get("detail"))}</div>" if s.get("detail") else ""}</li>'
        for s in steps)
    html_block(f'<ul class="gfi-tl">{items}</ul>')


def flow_strip(steps: Iterable[dict]) -> None:
    """Compact horizontal workflow status."""
    tone = {"done": "green", "current": "amber", "failed": "red", "todo": "gray", "skipped": "gray"}
    parts = [pill(s["short"], tone.get(s.get("state"), "gray")) for s in steps]
    html_block('<div class="gfi-flow">' + '<span class="sep">›</span>'.join(parts) + "</div>")


# ------------------------------------------------------------ review table
REVIEW_COLUMNS = ["review_id", "review_date", "rating", "sentiment", "theme", "source", "review_text"]


def review_table(df: pd.DataFrame, key: str, height: int = 420) -> dict | None:
    """Selectable review table. Returns the selected row as a dict, if any."""
    if df.empty:
        empty_state("No reviews match these filters", "Clear a filter or widen the date range.")
        return None
    view = df[[c for c in REVIEW_COLUMNS if c in df.columns]].reset_index(drop=True)
    event = st.dataframe(
        view, key=key, height=height, width="stretch", hide_index=True, on_select="rerun",
        selection_mode="single-row",
        column_config={
            "review_id": st.column_config.TextColumn("Review ID", width="small"),
            "review_date": st.column_config.TextColumn("Date", width="small"),
            "rating": st.column_config.NumberColumn("Rating", format="%d ★", width="small"),
            "sentiment": st.column_config.TextColumn("Sentiment", width="small"),
            "theme": st.column_config.TextColumn("Theme", width="medium"),
            "source": st.column_config.TextColumn("Source", width="small"),
            "review_text": st.column_config.TextColumn("Review", width="large"),
        },
    )
    rows = (event.selection.rows if event and getattr(event, "selection", None) else []) or []
    return view.iloc[rows[0]].to_dict() if rows else None


def review_detail(r: dict, extra: dict | None = None) -> None:
    extra = extra or {}
    meta = [("Review ID", f'<span class="gfi-mono">{esc(r.get("review_id"))}</span>'),
            ("Source", esc(r.get("source"))), ("Date", esc(r.get("review_date"))),
            ("Rating", f'{esc(r.get("rating"))} ★'),
            ("Sentiment", pill(r.get("sentiment", "neutral"), {"positive": "green", "negative": "red"}.get(
                r.get("sentiment"), "gray"))),
            ("Theme", esc(r.get("theme") or "Unassigned"))]
    for k, v in extra.items():
        if v not in (None, "", "nan"):
            meta.append((k, esc(v)))
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in meta)
    html_block(f'<div class="gfi-card"><div class="gfi-row between"><span class="gfi-theme-name">Review detail</span>'
               f'</div>{doc_html(r.get("review_text"), "margin:0.6rem 0 0.8rem")}'
               f'<dl class="gfi-meta">{dl}</dl></div>')
