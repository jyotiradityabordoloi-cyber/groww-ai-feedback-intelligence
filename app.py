"""Streamlit shell: Groww AI Feedback Intelligence.

Run:  streamlit run app.py

Pages live in views/, reusable UI in ui/. This file only sets up the page, the sidebar
and navigation; all backend behaviour is in src/ and is unchanged by the UI.
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Feedback Intelligence · Groww", page_icon="📈", layout="wide",
                   initial_sidebar_state="expanded")

from src.utils.logging import setup_logging  # noqa: E402
from ui import nav  # noqa: E402
from ui.components import esc, html_block, pill  # noqa: E402
from ui.context import config_status, current_run_id, get_ctx, run_status  # noqa: E402
from ui.theme import inject_css  # noqa: E402
from views import approval, configuration, history, insights, overview, reports, review_intelligence  # noqa: E402

PAGE_SPECS = [
    ("overview", overview.render, "Overview", ":material/space_dashboard:", "overview"),
    ("reviews", review_intelligence.render, "Review Intelligence", ":material/reviews:", "reviews"),
    ("insights", insights.render, "AI Insights", ":material/insights:", "insights"),
    ("reports", reports.render, "Reports", ":material/description:", "reports"),
    ("approval", approval.render, "Approval Center", ":material/verified_user:", "approval"),
    ("history", history.render, "Run History", ":material/history:", "history"),
    ("config", configuration.render, "Configuration", ":material/tune:", "configuration"),
]

BRAND_MARK = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">'
              '<path d="M3 13h4l2.5-6 4 11 2.5-5H21" stroke="#141518" stroke-width="2.4" '
              'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def _sidebar(ctx, current_title: str) -> None:
    with st.sidebar:
        html_block(f'<div class="gfi-brand"><div class="mark">{BRAND_MARK}</div><div>'
                   '<div class="name">Feedback Intelligence</div>'
                   '<div class="ws">Groww · Product Ops</div></div></div>')
        html_block('<div class="gfi-side-label">Navigate</div>')
        rid = current_run_id(ctx)
        pending = bool(rid) and run_status(ctx, rid)["approval_status"] == "pending"
        for key, _, title, icon, _ in PAGE_SPECS:
            label = f"{title} (1)" if key == "approval" and pending else title
            # Streamlit does not expose the active link to CSS, so mark it with a keyed container.
            active = title == current_title
            with st.container(key=f"{'navon' if active else 'nav'}_{key}"):
                st.page_link(nav.PAGES[key], label=label, icon=icon, width="stretch")

        st.divider()
        s = ctx.settings
        status = config_status(s, f"{s.groq_configured}{s.notion_configured}{s.gmail_token_file.exists()}")

        def row(name: str, ok: bool, ok_text: str, bad_text: str) -> str:
            return (f'<div class="r"><span>{esc(name)}</span>'
                    f'{pill(ok_text, "green") if ok else pill(bad_text, "gray")}</div>')

        html_block('<div class="gfi-side-label" style="margin-top:0.2rem">Status</div><div class="gfi-side-foot">'
                   + f'<div class="r"><span>Environment</span>{pill(s.app_env, "blue", dot=False)}</div>'
                   + row("Groq", status["groq"]["configured"], "Configured", "Off")
                   + row("Notion", status["notion"]["configured"], "Configured", "Off")
                   + row("Gmail", status["gmail"]["authorised"], "Authorised", "Off")
                   + f'<div class="r"><span>MCP</span>{pill(status["mcp"]["transport"], "blue", dot=False)}</div>'
                   + (f'<div class="r" style="margin-top:6px"><span>Run</span>'
                      f'<span class="gfi-mono gfi-subtle">{esc(rid[-13:])}</span></div>' if rid else "")
                   + "</div>")


def main() -> None:
    ctx = get_ctx()
    setup_logging(ctx.settings.log_level)
    pages = {}
    for key, fn, title, icon, url in PAGE_SPECS:
        pages[key] = st.Page(fn, title=title, icon=icon, url_path=url, default=(key == "overview"))
        nav.register(key, pages[key])
    current = st.navigation(list(pages.values()), position="hidden")
    inject_css()
    _sidebar(ctx, current.title)
    current.run()


main()
