"""Streamlit shell: Groww AI Feedback Intelligence.

Run:  streamlit run app.py

Pages live in views/, reusable UI in ui/. This file only sets up the page, the sidebar,
navigation and the onboarding tutorial; all backend behaviour is in src/ and is unchanged
by the UI.
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Groww Feedback Intelligence", page_icon="📈", layout="wide",
                   initial_sidebar_state="expanded")

from src.integrations.integration_status import integration_status  # noqa: E402
from src.utils.logging import setup_logging  # noqa: E402
from ui import nav, onboarding  # noqa: E402
from ui.components import esc, html_block, icon, pill  # noqa: E402
from ui.context import current_run_id, get_ctx, run_status  # noqa: E402
from ui.theme import inject_css  # noqa: E402
from views import approval, configuration, history, insights, overview, reports, review_intelligence  # noqa: E402
from views._common import run_label  # noqa: E402

PAGE_SPECS = [
    ("overview", overview.render, "Overview", ":material/space_dashboard:", "overview"),
    ("reviews", review_intelligence.render, "Review Intelligence", ":material/analytics:", "reviews"),
    ("insights", insights.render, "AI Insights", ":material/auto_awesome:", "insights"),
    ("reports", reports.render, "Reports", ":material/description:", "reports"),
    ("approval", approval.render, "Approval Center", ":material/verified_user:", "approval"),
    ("history", history.render, "Run History", ":material/history:", "history"),
    ("config", configuration.render, "Configuration", ":material/settings:", "configuration"),
]


@st.cache_data(ttl=900, show_spinner=False)
def _live_status(_settings, cache_key: str) -> dict:
    """Read-only connection check (Groq model list, Notion database read, Gmail token), cached 15 min."""
    return integration_status(_settings, live=True)


def _status_pill(info: dict, configured_key: str = "configured") -> str:
    if info.get("connected") is True:
        return pill("Connected", "green")
    if info.get("connected") is False:
        return pill("Error", "red")
    return pill("Configured", "blue") if info.get(configured_key) else pill("Off", "gray")


def _sidebar(ctx, current_title: str) -> None:
    with st.sidebar:
        html_block('<div class="gfi-brand"><div class="mark"></div><div>'
                   '<div class="name">Groww<br>Feedback Intelligence</div>'
                   '<div class="ws">AI Product Feedback Insights</div></div></div>')
        if ctx.settings.demo_mode:
            html_block('<div class="gfi-subtle" style="margin-top:10px">Showcase: a real run on 1,000 Google Play '
                       'reviews. Read-only; nothing is sent to Notion or Gmail.</div>')
        st.write("")
        rid = current_run_id(ctx)
        pending = bool(rid) and run_status(ctx, rid)["approval_status"] == "pending"
        for key, _, title, page_icon, _ in PAGE_SPECS:
            # Streamlit does not expose the active link to CSS, so mark it with a keyed container.
            prefix = "navon" if title == current_title else "nav"
            suffix = "_pending" if key == "approval" and pending else ""
            with st.container(key=f"{prefix}_{key}{suffix}"):
                st.page_link(nav.PAGES[key], label=title, icon=page_icon, width="stretch")

        st.write("")
        s = ctx.settings
        info = _live_status(s, f"{s.groq_api_key[-6:]}{s.notion_database_id}{s.gmail_token_file.exists()}")
        gm = info["gmail"]
        html_block('<div class="gfi-sys"><div class="h">System Status</div>'
                   f'<div class="r"><span class="k">{icon("check_circle")}Groq</span>{_status_pill(info["groq"])}</div>'
                   f'<div class="r"><span class="k">{icon("check_circle")}Notion</span>{_status_pill(info["notion"])}</div>'
                   f'<div class="r"><span class="k">{icon("check_circle")}Gmail</span>{_status_pill(gm, "authorised")}</div>'
                   + (f'<div class="r"><span class="k">Analysis</span><span class="gfi-subtle">'
                      f'{esc(run_label(rid).removeprefix("Analysis · ").removesuffix(" UTC"))}</span></div>'
                      if rid else "")
                   + "</div>")
        st.button("Replay tutorial", icon=":material/help:", type="tertiary", key="side_replay",
                  on_click=onboarding.replay)


def main() -> None:
    ctx = get_ctx()
    setup_logging(ctx.settings.log_level)
    pages = {}
    for key, fn, title, page_icon, url in PAGE_SPECS:
        pages[key] = st.Page(fn, title=title, icon=page_icon, url_path=url, default=(key == "overview"))
        nav.register(key, pages[key])
    current = st.navigation(list(pages.values()), position="hidden")
    inject_css()
    onboarding.init(ctx)
    _sidebar(ctx, current.title)
    current.run()
    current_key = next((k for k, p in pages.items() if p.title == current.title), "overview")
    onboarding.render(current_key)


main()
