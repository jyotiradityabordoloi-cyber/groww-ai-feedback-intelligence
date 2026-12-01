"""Review Intelligence: collection, distributions, filterable review table with traceability."""
from __future__ import annotations

import dataclasses
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from src.ingestion.csv_loader import CSVValidationError, dataframe_to_records, load_reviews_csv
from ui.charts import sentiment_donut, theme_bars, unwrap_label
from ui.components import (banner, html_block, kpi_card, kpi_row, page_header, review_detail, review_table,
                           section_header)
from ui.context import get_ctx
from views._common import need_run, run_eyebrow

ALL_THEMES = "All themes"
UNASSIGNED = "Unassigned"


def _collect_form(ctx) -> None:
    s = ctx.settings
    with st.expander("New analysis — collect live reviews or upload a CSV",
                     expanded=bool(st.session_state.pop("open_collect", False)) or not st.session_state.get("run_id")):
        source = st.radio("Source", ["Google Play (live)", "Upload CSV"], horizontal=True, key="ri_source")
        c1, c2, c3 = st.columns(3)
        today = date.today()
        start = c1.date_input("Start date", today - timedelta(weeks=s.review_window_weeks) + timedelta(days=1),
                              key="ri_start")
        end = c2.date_input("End date", today, key="ri_end")
        max_reviews = c3.number_input("Max reviews (Google Play)", 50, 50000, s.max_reviews, step=250,
                                      key="ri_max")
        upload = None
        if source == "Upload CSV":
            upload = st.file_uploader("Reviews CSV — columns review_text, review_date, rating (review_id recommended)",
                                      type=["csv"], key="ri_upload")
        st.caption(f"App `{s.google_play_app_id}` · {s.google_play_country}/{s.google_play_language} · "
                   "the run stops at approval; nothing is written externally.")
        if st.button("Run analysis", type="primary", key="ri_run"):
            # Imported here: the workflow pulls in LangGraph and the ML stack, which would
            # otherwise add ~10 s to the first page load.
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


FILTER_KEYS = ("ri_search", "ri_sent", "ri_rating", "ri_dates", "ri_theme_chart")


def _clear_filters() -> None:
    for k in FILTER_KEYS:
        st.session_state.pop(k, None)
    st.session_state["ri_theme"] = ALL_THEMES


def _on_theme_click() -> None:
    sel = st.session_state.get("ri_theme_chart")
    points = (sel or {}).get("selection", {}).get("points", []) if sel else []
    if points:
        st.session_state["ri_theme"] = unwrap_label(points[0].get("y") or "") or ALL_THEMES


def _reviews_frame(state: dict) -> pd.DataFrame:
    df = pd.DataFrame(state.get("cleaned_reviews") or [])
    if df.empty:
        return df
    names = {t["theme_id"]: t["name"] for t in state.get("themes") or []}
    df["theme"] = df["theme_id"].map(lambda x: names.get(int(x), UNASSIGNED) if pd.notna(x) else UNASSIGNED)
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce").astype("Int64")
    return df


def render() -> None:
    ctx = get_ctx()
    state_hint = st.session_state.get("run_id")
    page_header("Review Intelligence", "Every insight traces back to a review ID and its source.")
    _collect_form(ctx)
    state = need_run(ctx, cta=False)
    if not state:
        return
    if state_hint is None:
        st.session_state["run_id"] = state["run_id"]
    if st.session_state.get("ri_for_run") != state["run_id"]:
        # Filters belong to a run: a date range from another run may fall outside this one.
        for k in FILTER_KEYS:
            st.session_state.pop(k, None)
        st.session_state["ri_for_run"] = state["run_id"]
    st.caption(run_eyebrow(state))

    coll = state.get("collection") or {}
    vs = state.get("validation_summary") or {}
    kpi_row([
        kpi_card("Rows received", f"{vs.get('total_rows', 0):,}"),
        kpi_card("Valid", f"{vs.get('valid_rows', 0):,}"),
        kpi_card("Invalid (flagged)", f"{vs.get('invalid_rows', 0):,}", tone="amber" if vs.get("invalid_rows") else None),
        kpi_card("Duplicates removed", f"{len(state.get('duplicates_removed') or []):,}"),
        kpi_card("Outside window", f"{state.get('outside_window', 0):,}"),
    ])
    if coll.get("stopped_because") == "max_reviews_reached":
        st.write("")
        banner("Collection cap reached", "Only the newest reviews in the window were analysed. "
               "Raise <b>Max reviews</b> in New analysis to cover the full window.", tone="blue")
    if state.get("invalid_rows"):
        with st.expander(f"Invalid rows ({len(state['invalid_rows'])}) — reported, not silently dropped"):
            st.dataframe(pd.DataFrame(state["invalid_rows"]), width="stretch", hide_index=True)

    df = _reviews_frame(state)
    if df.empty:
        banner("This run has no reviews to show", tone="amber")
        return
    themes = state.get("themes") or []

    # ---------------------------------------------------------------- charts
    c1, c2 = st.columns([2, 3], gap="medium")
    with c1:
        section_header("Sentiment distribution")
        with st.container(border=True, key="card_ri_sent"):
            st.plotly_chart(sentiment_donut(state.get("sentiment_summary") or {}), width="stretch", theme=None,
                            config={"displayModeBar": False})
    with c2:
        section_header("Theme distribution", "Click a bar to filter the reviews below.")
        with st.container(border=True, key="card_ri_themes"):
            if themes:
                current = st.session_state.get("ri_theme")
                st.plotly_chart(theme_bars(themes, height=240,
                                           highlight=None if current in (None, ALL_THEMES) else current),
                                width="stretch", theme=None, key="ri_theme_chart", on_select=_on_theme_click,
                                selection_mode="points", config={"displayModeBar": False})
                note = (state.get("clustering") or {}).get("note")
                if note:
                    st.caption(note + " Short reviews (under 4 words) are counted but not clustered.")
            else:
                st.caption("No themes established for this run.")

    # --------------------------------------------------------------- filters
    section_header("Reviews", "Search and filter, then select a row to see full details.")
    options = [ALL_THEMES] + [t["name"] for t in themes] + [UNASSIGNED]
    if st.session_state.get("ri_theme") not in options:
        st.session_state["ri_theme"] = ALL_THEMES
    dmin, dmax = date.fromisoformat(df["review_date"].min()), date.fromisoformat(df["review_date"].max())
    f1, f2, f3 = st.columns([3, 2, 2])
    search = f1.text_input("Search review text or ID", key="ri_search", placeholder="e.g. withdrawal, brokerage")
    theme = f2.selectbox("Theme", options, key="ri_theme")
    sentiments = f3.multiselect("Sentiment", ["positive", "neutral", "negative"], key="ri_sent",
                                placeholder="All sentiments")
    g1, g2, g3 = st.columns([2, 3, 2])
    rating = g1.slider("Rating", 1, 5, (1, 5), key="ri_rating")
    dates = g2.date_input("Review date", (dmin, dmax), min_value=dmin, max_value=dmax, key="ri_dates")
    with g3:
        st.write("")
        st.button("Clear filters", key="ri_clear", width="stretch", on_click=_clear_filters)

    view = df
    if search:
        q = search.strip().lower()
        view = view[view["review_text"].str.lower().str.contains(q, regex=False)
                    | view["review_id"].astype(str).str.lower().str.contains(q, regex=False)]
    if theme != ALL_THEMES:
        view = view[view["theme"] == theme]
    if sentiments:
        view = view[view["sentiment"].isin(sentiments)]
    view = view[(view["rating"] >= rating[0]) & (view["rating"] <= rating[1])]
    if isinstance(dates, (tuple, list)) and len(dates) == 2:
        view = view[(view["review_date"] >= dates[0].isoformat()) & (view["review_date"] <= dates[1].isoformat())]
    view = view.sort_values(["review_date", "rating"], ascending=[False, True])

    h1, h2 = st.columns([4, 1], vertical_alignment="center")
    h1.caption(f"Showing **{len(view):,}** of {len(df):,} reviews"
               + (f" · theme **{theme}**" if theme != ALL_THEMES else ""))
    h2.download_button("Download CSV", view.drop(columns=["clean_text", "informative"], errors="ignore")
                       .to_csv(index=False).encode("utf-8"), file_name=f"reviews_{state['run_id']}.csv",
                       mime="text/csv", key="ri_dl", width="stretch")
    selected = review_table(view, key=f"ri_table_{state['run_id']}")
    if selected:
        full = df[df["review_id"] == selected["review_id"]].iloc[0].to_dict()
        review_detail(full, extra={"App version": full.get("app_version"), "Thumbs up": full.get("thumbs_up"),
                                   "Developer response": full.get("developer_response")})
    else:
        st.caption("Select a row to see the full review and its traceability details.")
