"""Overview: executive dashboard for the current run."""
from __future__ import annotations

import streamlit as st

from ui import nav
from ui.charts import sentiment_donut
from ui.components import (banner, esc, flow_strip, html_block, kpi_card, kpi_row, page_header, pill,
                           quote_html, review_meta, section_header, theme_card_html)
from ui.context import get_ctx, run_status, workflow_steps
from views._common import data_range, need_run, run_eyebrow


def _highest_priority_issue(themes: list[dict]) -> dict | None:
    """Top-ranked theme whose reviews are mostly negative; falls back to the top theme."""
    negative = [t for t in themes if t.get("negative_share", 0) >= 0.4]
    return (negative or themes or [None])[0]


def render() -> None:
    ctx = get_ctx()
    head, action = st.columns([3, 1], vertical_alignment="bottom")
    state_preview = None
    with action:
        if st.button("New analysis", key="ov_new", width="stretch"):
            nav.go("reviews", open_collect=True)
    with head:
        from ui.context import current_run

        state_preview = current_run(ctx)
        if state_preview and state_preview.get("run_status") != "failed":
            rng = data_range(state_preview)
            sub = (f"Analysis period {esc(state_preview.get('start_date'))} – {esc(state_preview.get('end_date'))}"
                   + (f" · reviews dated {esc(rng[0])} – {esc(rng[1])}" if rng else ""))
            page_header("Executive overview", sub, run_eyebrow(state_preview), icon_name="space_dashboard")
        else:
            page_header("Executive overview", "Customer feedback intelligence for the Groww app.",
                        icon_name="space_dashboard")

    state = need_run(ctx)
    if not state:
        return
    status = run_status(ctx, state["run_id"])

    # ------------------------------------------------------ approval notice
    if status["approval_status"] == "pending":
        st.write("")
        # Button sits under the notice (not beside it) so it never truncates at tablet widths.
        banner("A report is waiting for your approval",
               "Nothing is written to Notion or Gmail until you approve the exact content.", tone="amber")
        if st.button("Review and approve →", type="primary", key="ov_go_approval"):
            nav.go("approval")

    # ------------------------------------------------------------- KPIs
    reviews = state.get("cleaned_reviews") or []
    n = len(reviews)
    s = state.get("sentiment_summary") or {}
    fee = state.get("fee_issue") or {}
    pct = lambda k: round(100 * s.get(k, 0) / n) if n else 0  # noqa: E731
    st.write("")
    with st.container(key="ov_kpis"):
      kpi_row([
        kpi_card("Reviews analysed", f"{n:,}", f"of {state.get('total_reviews', 0):,} collected", "blue", icon_name="forum"),
        kpi_card("Positive sentiment", f"{pct('positive')}%", f"{s.get('positive', 0):,} reviews", "green", icon_name="sentiment_satisfied"),
        kpi_card("Negative reviews", f"{s.get('negative', 0):,}", f"{pct('negative')}% of analysed", "red", icon_name="sentiment_dissatisfied"),
        kpi_card("Fee-related signals", f"{fee.get('evidence_count', 0)}",
                 esc(fee.get("fee_name")) if fee.get("status") == "identified" else "Insufficient evidence",
                 "accent" if fee.get("status") == "identified" else None, icon_name="stacks"),
      ])

    # ------------------------------------------------ sentiment + themes
    left, right = st.columns([2, 3], gap="medium")
    with left:
        section_header("Sentiment distribution", "Rating-led sentiment with a domain lexicon.")
        with st.container(border=True, key="card_ov_sent"):
            if n:
                st.plotly_chart(sentiment_donut(s), width="stretch", theme=None, config={"displayModeBar": False})
            else:
                st.caption("No reviews in this run.")
    with right:
        section_header("Top three themes", "Ranked by analytical priority (not business impact).")
        top = state.get("top_themes") or []
        with st.container(border=True, key="card_ov_themes"):
            if not top:
                st.caption("No themes could be established for this run (insufficient evidence).")
            for t in top:
                html_block(f'<div class="gfi-list-item">{theme_card_html(t, compact=True)}</div>')
            if top and st.button("Open AI insights", key="ov_insights"):
                nav.go("insights")

    # ------------------------------------------- highest priority issue
    issue = _highest_priority_issue(state.get("themes") or [])
    i1, i2 = st.columns([3, 2], gap="medium")
    with i1:
        section_header("Highest-priority customer issue",
                       "Top-ranked theme where at least 40% of reviews are negative.")
        with st.container(border=True, key="card_ov_issue"):
            if not issue:
                st.caption("No issue established.")
            else:
                d = issue["sentiment_distribution"]
                neg = next((ex for ex in issue["supporting_examples"]
                            if ex.get("rating", 5) <= 2), (issue["supporting_examples"] or [None])[0])
                html_block(f'<div class="gfi-row between"><span class="gfi-theme-name">{esc(issue["name"])}</span>'
                           f'{pill(f"{d.get("negative", 0)} negative of {issue["review_count"]}", "red")}</div>'
                           f'<p class="gfi-muted" style="font-size:0.88rem;margin:0.5rem 0 0">{esc(issue["description"])}</p>'
                           + (quote_html(neg["review_text"], review_meta(neg)) if neg else ""))
                if st.button(f"View {issue['review_count']} supporting reviews", key="ov_issue_reviews"):
                    nav.go("reviews", ri_theme=issue["name"])
    with i2:
        section_header("Workflow status", "From analysis to approved external actions.")
        with st.container(border=True, key="card_ov_flow"):
            flow_strip(workflow_steps(state, status))
            st.write("")
            notion, gmail = status["notion"].get("status"), status["gmail"].get("status")
            html_block(f'<div class="gfi-meta"><dt>Approval</dt><dd>{pill(status["approval_status"])}</dd>'
                       f'<dt>Notion entry</dt><dd>{pill(notion or "not_started")}</dd>'
                       f'<dt>Gmail draft</dt><dd>{pill(gmail or "not_started")}'
                       f'{" <span class=gfi-subtle>unsent</span>" if gmail == "succeeded" else ""}</dd></div>')
