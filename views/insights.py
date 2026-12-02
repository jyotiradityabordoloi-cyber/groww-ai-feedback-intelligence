"""AI Insights: themes with evidence, quotes, implications and fee-misunderstanding evidence."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from config import constants as C
from ui import nav
from ui.components import (banner, esc, html_block, page_header, pill, quote_html, review_meta, section_header,
                           theme_card_html)
from ui.context import get_ctx
from views._common import need_run, run_eyebrow

COMPONENT_LABELS = {"frequency": "Frequency", "negative": "Negative share", "recency": "Recency",
                    "severity": "Severity terms"}
WHY_LABELS = {"frequency": "how often it comes up", "negative": "how negative the reviews are",
              "recency": "how recent the reviews are", "severity": "severe wording (e.g. loss, fraud, stuck)"}


def _why_text(t: dict) -> str:
    """One readable line naming the two factors that contribute most to the theme's priority."""
    comps = t.get("priority_components") or {}
    weighted = sorted(((float(v) * C.PRIORITY_WEIGHTS.get(k, 0), k) for k, v in comps.items() if k in WHY_LABELS),
                      reverse=True)
    top = [WHY_LABELS[k] for w, k in weighted[:2] if w > 0]
    return ("Ranks here mainly because of " + " and ".join(top) + ".") if top else "No ranking details recorded."


def _components_html(t: dict) -> str:
    comps = t.get("priority_components") or {}
    rows = []
    for k, label in COMPONENT_LABELS.items():
        if k not in comps:
            continue
        v = float(comps[k])
        w = C.PRIORITY_WEIGHTS.get(k, 0)
        rows.append(
            f'<div style="margin:6px 0"><div class="gfi-row between" style="font-size:0.78rem">'
            f'<span class="gfi-muted">{label} <span class="gfi-subtle">· weight {int(w * 100)}%</span></span>'
            f'<span class="tnum gfi-muted">{v:.2f}</span></div>'
            f'<div class="gfi-sbar" style="height:4px;margin-top:3px"><span style="width:{min(v, 1) * 100:.0f}%;'
            f'background:var(--blue)"></span></div></div>')
    return "".join(rows) or '<span class="gfi-subtle">No priority components recorded.</span>'


def render() -> None:
    ctx = get_ctx()
    page_header("AI Insights", "Themes, evidence and implications from the current run.",
                icon_name="auto_awesome")
    state = need_run(ctx)
    if not state:
        return
    st.caption(run_eyebrow(state) + " · Priority (0–100) shows where to look first; it is not a measure of "
               "business impact.")

    themes = state.get("themes") or []
    pulse = state.get("weekly_pulse") or {}
    recs = {r["theme_id"]: r for r in ((pulse.get("content") or {}).get("recommendations") or [])}

    section_header("Themes", f"{len(themes)} themes found. Quotes are copied word for word from reviews.")
    if not themes:
        banner("No themes established", "There were too few informative reviews to form themes for this run.",
               tone="amber")
    for t in themes:
        with st.container(border=True, key=f"card_theme_{t['theme_id']}"):
            html_block(theme_card_html(t))
            a, b = st.columns([3, 2], gap="medium")
            with a:
                html_block('<div class="gfi-doc-h">Supporting quotations</div>' + "".join(
                    quote_html(ex["review_text"], review_meta(ex)) for ex in t.get("supporting_examples") or []))
                rec = recs.get(t["theme_id"])
                html_block('<div class="gfi-doc-h">Product implication '
                           + pill("AI suggestion", "blue", dot=False) + "</div>"
                           + (f'<p class="gfi-doc">{esc(rec["action"])}</p>'
                              if rec else '<div class="gfi-subtle">Suggestions are written for the top three '
                                          'themes only.</div>'))
            with b:
                html_block('<div class="gfi-doc-h">Why it ranks here</div>'
                           f'<p class="gfi-doc">{esc(_why_text(t))}</p>')
                with st.expander("Score details"):
                    html_block(_components_html(t))
            if st.button(f"View all {t['review_count']} reviews in this theme", key=f"ins_view_{t['theme_id']}"):
                nav.go("reviews", ri_theme=t["name"])

    # --------------------------------------------------------------- fee issue
    fee = state.get("fee_issue") or {}
    section_header("Fee misunderstanding", "Identified only when enough independent reviews support it.")
    with st.container(border=True, key="card_fee"):
        if fee.get("status") != "identified":
            html_block(f'<div class="gfi-row between"><span class="gfi-theme-name">No recurring fee issue</span>'
                       f'{pill("Not enough evidence", "gray")}</div><p class="gfi-muted" style="font-size:0.88rem">'
                       f'{esc(fee.get("confusion_description", "Fee detection did not run."))}</p>')
        else:
            level_tone = {"high": "green", "medium": "amber", "low": "red"}.get(fee.get("confidence_level"), "gray")
            html_block(
                f'<div class="gfi-row between"><span class="gfi-theme-name">{esc(fee["fee_name"])}</span>'
                f'{pill(f"{str(fee.get("confidence_level", "")).title()} confidence", level_tone)}</div>'
                f'<p class="gfi-doc" style="margin:0.6rem 0 0.3rem">{esc(fee["confusion_description"])}</p>'
                f'<div class="gfi-stats"><div class="gfi-stat"><div class="v">{fee["evidence_count"]}</div>'
                f'<div class="l">reviews show this confusion</div></div>'
                f'<div class="gfi-stat"><div class="v">{fee.get("fee_mentioning_reviews", 0)}</div>'
                f'<div class="l">reviews mention any fee</div></div></div>')
            ev = pd.DataFrame(fee.get("evidence") or [])
            if not ev.empty:
                st.dataframe(ev[["review_text", "rating", "review_date", "fee_terms"]],
                             width="stretch", hide_index=True, height=280,
                             column_config={"review_date": "Date",
                                            "rating": st.column_config.NumberColumn("Rating", format="%d ★"),
                                            "fee_terms": "Mentions",
                                            "review_text": st.column_config.TextColumn("Review", width="large")})

    # ---------------------------------------------------------- report quotes
    quotes = state.get("quotes") or []
    section_header("Quotes used in the weekly pulse", "One per top theme, word for word.")
    with st.container(border=True, key="card_quotes"):
        if not quotes:
            st.caption((state.get("quotes_result") or {}).get("note") or "No quotes selected.")
        for q in quotes:
            html_block(quote_html(q["quote"], review_meta(q) + f' · {esc(q.get("theme_name"))}'))
