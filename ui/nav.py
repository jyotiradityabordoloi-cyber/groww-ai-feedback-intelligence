"""Page registry so views can link to each other without importing app.py."""
from __future__ import annotations

import streamlit as st

PAGES: dict[str, "st.Page"] = {}


def register(key: str, page) -> None:
    PAGES[key] = page


def go(key: str, **state) -> None:
    """Set session state (e.g. a filter) and switch page. Use from buttons, not callbacks."""
    for k, v in state.items():
        st.session_state[k] = v
    if key in PAGES:
        st.switch_page(PAGES[key])
