"""Review Intelligence: insight banner, KPIs, distributions, assistant and a filterable review list.

All figures are computed from the selected run's reviews (optionally narrowed by the date
range in the header). Deltas are shown only when a previous run exists to compare against.
"""
from __future__ import annotations

import dataclasses
import html as _html
import re
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from src.ingestion.csv_loader import CSVValidationError, dataframe_to_records, load_reviews_csv
from ui import nav
from ui.assistant import QUESTIONS, answer
from ui.charts import sentiment_donut, sentiment_legend_html, theme_bars, unwrap_label
from ui.components import (banner, esc, html_block, icon, kpi_card, kpi_row, page_header, review_detail,
                           sentiment_pill, stars, theme_card_html, theme_chip)
from ui.context import get_ctx
from views._common import need_run

ALL_THEMES = "All themes"
UNASSIGNED = "Unassigned"
ALL_SENT = "All sentiment"
ALL_RATINGS = "All ratings"
RATING_OPTIONS = [ALL_RATINGS, "5 ★", "4 ★", "3 ★", "2 ★", "1 ★", "1–2 ★ (low)", "4–5 ★ (high)"]
SORT_OPTIONS = ["Newest first", "Oldest first", "Lowest rating", "Highest rating"]
PAGE_SIZE = 12
FILTER_KEYS = ("ri_search", "ri_sent", "ri_rating", "ri_sort", "ri_dates", "ri_theme_chart", "ri_page", "ri_open",
               "ri_asst")


# ------------------------------------------------------------------ callbacks
def _on_theme_click() -> None:
    sel = st.session_state.get("ri_theme_chart")
    points = (sel or {}).get("selection", {}).get("points", []) if sel else []
    if points:
        st.session_state["ri_theme"] = _html.unescape(unwrap_label(points[0].get("y") or "")) or ALL_THEMES
        st.session_state["ri_page"] = 0


def _set_theme(name: str) -> None:
    st.session_state["ri_theme"] = name
    st.session_state["ri_page"] = 0


def _reset_page() -> None:
    st.session_state["ri_page"] = 0


def _toggle(review_id: str) -> None:
    st.session_state["ri_open"] = None if st.session_state.get("ri_open") == review_id else review_id


def _page(delta: int) -> None:
    st.session_state["ri_page"] = max(0, st.session_state.get("ri_page", 0) + delta)


def _ask(qid: str) -> None:
    st.session_state["ri_asst"] = qid


# ---------------------------------------------------------------- collection
@st.dialog("New analysis", width="large")
def _new_analysis_dialog() -> None:
    ctx = get_ctx()
    s = ctx.settings
    st.caption(f"App `{s.google_play_app_id}` · {s.google_play_country}/{s.google_play_language}. "
               "The run stops at approval: nothing is written to Notion or Gmail.")
    source = st.radio("Review source", ["Google Play (live)", "Upload CSV"], horizontal=True, key="na_source")
    c1, c2, c3 = st.columns(3)
    today = date.today()
    start = c1.date_input("Start date", today - timedelta(weeks=s.review_window_weeks) + timedelta(days=1),
                          key="na_start")
    end = c2.date_input("End date", today, key="na_end")
    max_reviews = c3.number_input("Max reviews (Google Play)", 50, 50000, s.max_reviews, step=250, key="na_max")
    upload = None
    if source == "Upload CSV":
        upload = st.file_uploader("Reviews CSV — columns review_text, review_date, rating (review_id recommended)",
                                  type=["csv"], key="na_upload")
    if st.button("Run analysis", type="primary", key="na_run"):
        # Imported here: the workflow pulls in LangGraph and the ML stack (~10 s on first import).
        from src.generation.groq_client import get_llm
        from src.workflow.graph import run_analysis
        from src.workflow.nodes import WorkflowDeps

        settings = dataclasses.replace(s, max_reviews=int(max_reviews))
        records, src = None, "google_play"
        if source == "Upload CSV":
            if upload is None:
                st.error("Choose a CSV file first.")
                return
            try:
                records = dataframe_to_records(load_reviews_csv(upload.getvalue()))
            except CSVValidationError as exc:
                st.error(f"CSV rejected: {exc}")
                return
            src = "csv_upload"
        try:
            llm = get_llm(settings)
        except Exception as exc:  # Groq misconfigured: deterministic generators are used
            st.warning(f"Groq unavailable ({exc}); using deterministic generators.")
            llm = None
        with st.status("Running analysis workflow…", expanded=False) as box:
            state = run_analysis(WorkflowDeps(settings=settings, repo=ctx.repo, llm=llm), src, records,
                                 start.isoformat(), end.isoformat())
            box.update(label=f"Finished: {state.get('run_status')}",
                       state="error" if state.get("run_status") == "failed" else "complete")
        st.session_state["run_id"] = state["run_id"]
        st.session_state.pop("ri_theme", None)
        st.rerun()


# ------------------------------------------------------------------- helpers
def _reviews_frame(state: dict) -> pd.DataFrame:
    df = pd.DataFrame(state.get("cleaned_reviews") or [])
    if df.empty:
        return df
    names = {t["theme_id"]: t["name"] for t in state.get("themes") or []}
    df["theme"] = df["theme_id"].map(lambda x: names.get(int(x), UNASSIGNED) if pd.notna(x) else UNASSIGNED)
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce").fillna(0).astype(int)
    return df


def _previous_run(ctx, run_id: str) -> dict | None:
    runs = ctx.repo.list_runs(limit=50)
    ids = [r["run_id"] for r in runs]
    if run_id not in ids:
        return None
    for r in runs[ids.index(run_id) + 1:]:
        if r["status"] != "failed" and r["analyzed_reviews"]:
            return ctx.repo.get_run(r["run_id"])
    return None


def _fmt_date(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return iso or ""


def _rating_filter(view: pd.DataFrame, choice: str) -> pd.DataFrame:
    if choice == ALL_RATINGS:
        return view
    if choice.startswith("1–2"):
        return view[view["rating"] <= 2]
    if choice.startswith("4–5"):
        return view[view["rating"] >= 4]
    return view[view["rating"] == int(choice[0])]


# ---------------------------------------------------------------------- page
def render() -> None:
    ctx = get_ctx()
    state = need_run(ctx, cta=False)
    head, controls = st.columns([3, 2], vertical_alignment="center")
    with head:
        page_header("Review Intelligence", "Analyse customer reviews, sentiment and key themes with AI.",
                    icon_name="bar_chart")
    df_all = _reviews_frame(state) if state else pd.DataFrame()
    with controls:
        with st.container(key="hdr_controls", horizontal=True, horizontal_alignment="right",
                          vertical_alignment="center"):
            if not df_all.empty:
                lo = min(date.fromisoformat(state.get("start_date") or df_all["review_date"].min()),
                         date.fromisoformat(df_all["review_date"].min()))
                hi = max(date.fromisoformat(state.get("end_date") or df_all["review_date"].max()),
                         date.fromisoformat(df_all["review_date"].max()))
                st.date_input("Review date range", (lo, hi), min_value=lo, max_value=hi, key="ri_dates",
                              label_visibility="collapsed", on_change=_reset_page, width=250, format="DD/MM/YYYY")
            if st.button("New Analysis", type="primary", icon=":material/add:", key="ri_new"):
                _new_analysis_dialog()
    if st.session_state.pop("open_collect", False):
        _new_analysis_dialog()
    if not state:
        if st.button("Start a new analysis", type="primary", key="ri_empty_new"):
            _new_analysis_dialog()
        return

    if st.session_state.get("ri_for_run") != state["run_id"]:
        # Filters belong to a run: a date range from another run may fall outside this one.
        for k in FILTER_KEYS:
            st.session_state.pop(k, None)
        st.session_state["ri_for_run"] = state["run_id"]
        st.rerun()

    if df_all.empty:
        banner("This run has no reviews to show", tone="amber")
        return

    # ------------------------------------------------------- date range scope
    dates = st.session_state.get("ri_dates")
    df = df_all
    full_range = True
    if isinstance(dates, (tuple, list)) and len(dates) == 2:
        df = df_all[(df_all["review_date"] >= dates[0].isoformat()) & (df_all["review_date"] <= dates[1].isoformat())]
        full_range = len(df) == len(df_all)
    themes = state.get("themes") or []
    theme_counts = df["theme"].value_counts()
    scoped_themes = [{**t, "review_count": int(theme_counts.get(t["name"], 0)),
                      "percentage": round(100 * theme_counts.get(t["name"], 0) / max(len(df), 1), 1)}
                     for t in themes]
    scoped_themes = [t for t in scoped_themes if t["review_count"]] if not full_range else scoped_themes
    fee = state.get("fee_issue") or {}
    fee_ids = set(fee.get("supporting_review_ids") or [])
    fee_in_scope = int(df["review_id"].isin(fee_ids).sum())
    n = len(df)
    sent = {k: int((df["sentiment"] == k).sum()) for k in ("positive", "neutral", "negative")}
    pct = {k: (100 * v / n if n else 0.0) for k, v in sent.items()}

    # --------------------------------------------------------- insight hero
    st.write("")
    with st.container(key="hero_insight"):
        h1, h2 = st.columns([5, 1.1], vertical_alignment="center")
        with h1:
            if scoped_themes:
                top = max(scoped_themes, key=lambda t: t["review_count"])
                title = (f"The largest theme is “{esc(top['name'])}”: {top['review_count']:,} reviews "
                         f"({top['percentage']}% of analysed).")
            else:
                title = "No themes could be established for these reviews."
            desc = (f"{fee_in_scope} reviews show recurring confusion around {esc(fee['fee_name'].lower())}."
                    if fee.get("status") == "identified" and fee_in_scope else
                    "No recurring fee misunderstanding is supported by enough reviews.")
            html_block(f'<div class="gfi-hero"><span class="spark">{icon("auto_awesome")}</span>'
                       f'<span class="tag">AI Insight</span><div><div class="t">{title}</div>'
                       f'<div class="d">{desc}</div></div></div>')
        with h2:
            if st.button("Explore with AI", icon=":material/arrow_forward:", icon_position="right", key="ri_explore",
                         width="stretch"):
                nav.go("insights")

    # -------------------------------------------------------------- KPIs
    prev = _previous_run(ctx, state["run_id"]) if full_range else None
    d_reviews = d_pos = None
    if prev:
        pn = len(prev.get("cleaned_reviews") or [])
        if pn:
            change = 100 * (n - pn) / pn
            d_reviews = (f"{change:+.0f}%", "up" if change > 0 else "down" if change < 0 else "flat")
            pp = pct["positive"] - 100 * (prev.get("sentiment_summary") or {}).get("positive", 0) / pn
            d_pos = (f"{pp:+.1f} pp", "up" if pp > 0.05 else "down" if pp < -0.05 else "flat")
    st.write("")
    with st.container(key="ri_kpis"):
      kpi_row([
        kpi_card("Reviews analysed", f"{n:,}", tone="blue", icon_name="forum", delta=d_reviews),
        kpi_card("Positive sentiment", f"{pct['positive']:.1f}%", tone="green", icon_name="sentiment_satisfied",
                 delta=d_pos),
        kpi_card("Neutral sentiment", f"{pct['neutral']:.1f}%", tone="amber", icon_name="sentiment_neutral"),
        kpi_card("Negative sentiment", f"{pct['negative']:.1f}%", tone="red", icon_name="sentiment_dissatisfied"),
        kpi_card("Fee-related reviews", f"{fee_in_scope}", tone="teal", icon_name="stacks"),
      ])
    coll = state.get("collection") or {}
    vs = state.get("validation_summary") or {}
    st.caption(f"Run `{state['run_id']}` · {state.get('source', '').replace('_', ' ')} · "
               f"{vs.get('total_rows', 0):,} rows received, {vs.get('invalid_rows', 0)} invalid (flagged), "
               f"{len(state.get('duplicates_removed') or [])} duplicates removed, {state.get('outside_window', 0)} outside window"
               + (" · collection cap reached: newest reviews only" if coll.get("stopped_because") == "max_reviews_reached" else ""))

    # ------------------------------------------- main column + assistant
    # Layout follows the design: charts and the tabbed review list on the left, the assistant as a
    # full-height column on the right.
    body = st.container(key="ri_body")
    main, side = body.columns([8.5, 3.5], gap="medium")
    with main:
        c1, c2 = st.container(key="ri_charts").columns([4, 4.6], gap="medium")
        with c1:
            with st.container(border=True, key="card_ri_sent"):
                html_block(f'<div class="gfi-card-title">Sentiment Distribution {icon("info")}</div>')
                d1, d2 = st.columns([1.05, 1], vertical_alignment="center")
                with d1:
                    st.plotly_chart(sentiment_donut(sent), width="stretch", theme=None,
                                    config={"displayModeBar": False})
                with d2:
                    html_block(sentiment_legend_html(sent))
        with c2:
            with st.container(border=True, key="card_ri_themes"):
                html_block(f'<div class="gfi-card-title" title="Click a bar to filter the reviews below">'
                           f'Theme Distribution {icon("info")}</div>')
                if scoped_themes:
                    current = st.session_state.get("ri_theme")
                    st.plotly_chart(theme_bars(scoped_themes, height=270,
                                               highlight=None if current in (None, ALL_THEMES) else current),
                                    width="stretch", theme=None, key="ri_theme_chart", on_select=_on_theme_click,
                                    selection_mode="points", config={"displayModeBar": False})
                else:
                    st.caption("No themes established for these reviews.")

        tab_reviews, tab_themes, tab_fee = st.tabs([f":material/list: Reviews ({n:,})",
                                                    f":material/category: Themes ({len(scoped_themes)})",
                                                    f":material/currency_rupee: Fee Confusion ({fee_in_scope})"])
        with tab_reviews:
            _reviews_tab(df, scoped_themes)
        with tab_themes:
            if not scoped_themes:
                st.caption("No themes established for these reviews.")
            for t in scoped_themes:
                with st.container(border=True, key=f"card_th_{t['theme_id']}"):
                    html_block(theme_card_html(t, compact=False))
                    st.button(f"Show these {t['review_count']} reviews in the Reviews tab",
                              key=f"th_filter_{t['theme_id']}", on_click=_set_theme, args=(t["name"],))
        with tab_fee:
            _fee_tab(state, df)

    with side:
        with st.container(border=True, key="card_ri_asst"):
            html_block(f'<div class="gfi-asst-head">{icon("smart_toy")}<span class="n">AI Feedback Assistant</span>'
                       f'<span class="gfi-pill tone-teal nodot">Beta</span></div>'
                       '<div class="gfi-muted" style="font-size:0.88rem;margin:6px 0 10px">Ask questions about '
                       'customer reviews and insights. Answers come from this run’s data.</div>')
            active = st.session_state.get("ri_asst")
            for qid, q in QUESTIONS:
                key = f"asstq_{'on_' if qid == active else ''}{qid}"
                if qid == "report":
                    if st.button(q, key=key, icon=":material/arrow_forward:", icon_position="right", width="stretch"):
                        nav.go("reports")
                else:
                    st.button(q, key=key, icon=":material/arrow_forward:", icon_position="right", width="stretch",
                              on_click=_ask, args=(qid,))
            if active and active != "report":
                html_block(f'<div class="gfi-answer"><div class="gfi-card-title" style="margin-bottom:6px;font-size:0.9rem">'
                           f'{esc(dict(QUESTIONS).get(active, ""))}</div>'
                           f'{answer(active, {**state, "cleaned_reviews": df.to_dict("records")})}'
                           '<div class="gfi-subtle" style="margin-top:8px">Computed from the analysed reviews; '
                           'quotes are verbatim with their review IDs.</div></div>')


def _reviews_tab(df: pd.DataFrame, themes: list[dict]) -> None:
    options = [ALL_THEMES] + [t["name"] for t in themes] + [UNASSIGNED]
    if st.session_state.get("ri_theme") not in options:
        st.session_state["ri_theme"] = ALL_THEMES
    f1, f2, f3, f4, f5 = st.container(key="rv_filters").columns([2.3, 2.2, 1.9, 1.7, 1.9])
    search = f1.text_input("Search", key="ri_search", placeholder="Search review text or ID…",
                           label_visibility="collapsed", on_change=_reset_page, icon=":material/search:")
    theme = f2.selectbox("Theme", options, key="ri_theme", label_visibility="collapsed", on_change=_reset_page)
    sent = f3.selectbox("Sentiment", [ALL_SENT, "positive", "neutral", "negative"], key="ri_sent",
                        label_visibility="collapsed", on_change=_reset_page,
                        format_func=lambda x: x if x == ALL_SENT else x.title())
    rating = f4.selectbox("Rating", RATING_OPTIONS, key="ri_rating", label_visibility="collapsed",
                          on_change=_reset_page)
    sort = f5.selectbox("Sort", SORT_OPTIONS, key="ri_sort", label_visibility="collapsed", on_change=_reset_page)

    view = df
    if search:
        q = search.strip().lower()
        view = view[view["review_text"].str.lower().str.contains(q, regex=False)
                    | view["review_id"].astype(str).str.lower().str.contains(q, regex=False)]
    if theme != ALL_THEMES:
        view = view[view["theme"] == theme]
    if sent != ALL_SENT:
        view = view[view["sentiment"] == sent]
    view = _rating_filter(view, rating)
    order = {"Newest first": (["review_date", "rating"], [False, True]),
             "Oldest first": (["review_date"], [True]),
             "Lowest rating": (["rating", "review_date"], [True, False]),
             "Highest rating": (["rating", "review_date"], [False, False])}[sort]
    view = view.sort_values(order[0], ascending=order[1])

    pages = max(1, -(-len(view) // PAGE_SIZE))
    page = min(st.session_state.get("ri_page", 0), pages - 1)
    h1, h2 = st.columns([5, 1], vertical_alignment="center")
    h1.caption(f"Showing **{len(view):,}** of {len(df):,} reviews"
               + (f" · theme **{theme}**" if theme != ALL_THEMES else ""))
    h2.download_button("CSV", view.drop(columns=["clean_text", "informative"], errors="ignore")
                       .to_csv(index=False).encode("utf-8"), file_name="reviews_filtered.csv",
                       mime="text/csv", key="ri_dl", width="stretch", icon=":material/download:",
                       help="Download the filtered reviews as CSV")
    if view.empty:
        html_block('<div class="gfi-empty"><div class="t">No reviews match these filters</div>'
                   '<div class="d">Clear a filter or widen the date range.</div></div>')
        return

    widths = [5, 1.4, 2, 1.3, 1.4, 0.6]
    with st.container(border=True, key="card_rv_list"):
        hc = st.container(key="rv_head").columns(widths, vertical_alignment="center")
        for col, label in zip(hc, ["Review", "Rating", "Theme", "Sentiment", "Date", ""]):
            col.markdown(f'<span class="gfi-rv-head">{label}</span>', unsafe_allow_html=True)
        open_id = st.session_state.get("ri_open")
        for r in view.iloc[page * PAGE_SIZE:(page + 1) * PAGE_SIZE].to_dict("records"):
            rid = str(r["review_id"])
            with st.container(key=f"rvrow_{re.sub(r'[^A-Za-z0-9_-]', '_', rid)}"):
                cols = st.columns(widths, vertical_alignment="center")
                text = r["review_text"] if len(r["review_text"]) <= 180 else r["review_text"][:177].rstrip() + "…"
                cols[0].markdown(f'<div class="gfi-rv-text">{esc(text)}</div>', unsafe_allow_html=True)
                cols[1].markdown(stars(r["rating"]), unsafe_allow_html=True)
                cols[2].markdown(theme_chip(r["theme"]), unsafe_allow_html=True)
                cols[3].markdown(sentiment_pill(r["sentiment"]), unsafe_allow_html=True)
                cols[4].markdown(f'<span class="gfi-rv-date">{esc(_fmt_date(r["review_date"]))}</span>',
                                 unsafe_allow_html=True)
                cols[5].button("", key=f"open_{rid}", on_click=_toggle, args=(rid,),
                               icon=":material/expand_less:" if open_id == rid else ":material/chevron_right:",
                               help="Show full review and traceability details")
                if open_id == rid:
                    review_detail(r, extra={"App version": r.get("app_version"), "Thumbs up": r.get("thumbs_up"),
                                            "Developer response": r.get("developer_response")})
    p1, p2, p3 = st.columns([1, 2, 1], vertical_alignment="center")
    p1.button("Previous", key="ri_prev", on_click=_page, args=(-1,), disabled=page == 0, icon=":material/chevron_left:")
    p2.markdown(f'<div class="gfi-subtle" style="text-align:center">Page {page + 1} of {pages}</div>',
                unsafe_allow_html=True)
    with p3:
        with st.container(horizontal=True, horizontal_alignment="right"):
            st.button("Next", key="ri_next", on_click=_page, args=(1,), disabled=page >= pages - 1,
                      icon=":material/chevron_right:", icon_position="right")


def _fee_tab(state: dict, df: pd.DataFrame) -> None:
    fee = state.get("fee_issue") or {}
    if fee.get("status") != "identified":
        html_block('<div class="gfi-empty"><div class="t">No recurring fee misunderstanding</div>'
                   f'<div class="d">{esc(fee.get("confusion_description", ""))}</div></div>')
        return
    in_scope = set(df["review_id"])
    evidence = [e for e in fee.get("evidence") or [] if e["review_id"] in in_scope]
    html_block(f'<div class="gfi-card"><div class="gfi-row between"><span class="gfi-theme-name">{esc(fee["fee_name"])}'
               f'</span><span class="gfi-pill tone-teal">Confidence {fee["confidence"]} · {esc(fee["confidence_level"])}'
               f'</span></div><p class="gfi-muted" style="margin:0.5rem 0 0;font-size:0.9rem">'
               f'{esc(fee["confusion_description"])}</p></div>')
    st.dataframe(pd.DataFrame(evidence)[["review_id", "review_date", "rating", "fee_terms", "confusion_signals",
                                         "review_text"]] if evidence else pd.DataFrame(),
                 width="stretch", hide_index=True,
                 column_config={"review_id": "Review ID", "review_date": "Date",
                                "rating": st.column_config.NumberColumn("Rating", format="%d ★"),
                                "fee_terms": "Fee terms", "confusion_signals": "Signals",
                                "review_text": st.column_config.TextColumn("Review", width="large")})
