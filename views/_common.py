"""Helpers shared by page modules."""
from __future__ import annotations

import streamlit as st

from ui import nav
from ui.components import banner, empty_state, esc
from ui.context import Ctx, current_run


def need_run(ctx: Ctx, cta: bool = True) -> dict | None:
    """Return the current run, or render an empty/error state and return None."""
    state = current_run(ctx)
    if not state:
        empty_state("No analysis yet",
                    "Collect live Google Play reviews or upload a CSV to create the first run. "
                    "Nothing on this page is shown until real data exists.")
        if cta and st.button("Start a new analysis", type="primary", key="cta_new_analysis"):
            nav.go("reviews", open_collect=True)
        return None
    if state.get("run_status") == "failed":
        banner(f"Run {state['run_id']} failed", esc(state.get("error") or "Unknown error"), tone="red")
        if cta and st.button("Start a new analysis", key="cta_retry_analysis"):
            nav.go("reviews", open_collect=True)
        return None
    return state


def run_eyebrow(state: dict) -> str:
    return f"Run {state['run_id']} · {state.get('source', '').replace('_', ' ')}"


def data_range(state: dict) -> tuple[str, str] | None:
    dates = sorted(r["review_date"] for r in state.get("cleaned_reviews") or [])
    return (dates[0], dates[-1]) if dates else None
