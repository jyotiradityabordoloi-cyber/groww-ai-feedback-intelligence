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


SOURCE_LABEL = {"google_play": "Google Play", "csv_upload": "CSV upload"}


def run_label(run_id: str) -> str:
    """'run_20261201_202554_e1c1c7' -> 'Analysis · 1 Dec 2026, 20:25 UTC'."""
    try:
        _, d, t, _ = run_id.split("_", 3)
        from datetime import datetime

        dt = datetime.strptime(d + t, "%Y%m%d%H%M%S")
        return f"Analysis · {dt.day} {dt.strftime('%b %Y, %H:%M')} UTC"
    except (ValueError, AttributeError):
        return f"Analysis {run_id}"


def run_eyebrow(state: dict) -> str:
    """Readable run line for page headers; the raw run ID stays out of the UI copy."""
    return f"{run_label(state['run_id'])} · {SOURCE_LABEL.get(state.get('source'), state.get('source', ''))}"


def data_range(state: dict) -> tuple[str, str] | None:
    dates = sorted(r["review_date"] for r in state.get("cleaned_reviews") or [])
    return (dates[0], dates[-1]) if dates else None
