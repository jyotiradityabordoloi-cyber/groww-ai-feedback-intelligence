"""First-time onboarding tutorial: welcome modal + three highlighted steps.

State:
- st.session_state["tour_step"]: None (hidden), 0 (welcome modal) or 1..3 (step cards).
- Completion is persisted per user in the user_settings table ("completed" or "skipped"),
  so the tutorial survives browser refreshes and app restarts and never re-appears on its own
  after it was finished or skipped. "Replay tutorial" only restarts it for the current session.

The tutorial only points at existing UI (sidebar links and the Review Intelligence header,
insight banner and charts); it does not create pages or change any workflow.
"""
from __future__ import annotations

import streamlit as st

from ui import nav
from ui.components import esc, html_block, icon
from ui.context import Ctx, get_ctx
from ui.theme import highlight

SETTING_KEY = "onboarding_tutorial"
STEPS = [
    {"title": "Analyse reviews",
     "text": "Start by collecting Groww customer reviews from Google Play or uploading your own CSV dataset.",
     "page": "reviews",
     "targets": ["hdr_controls", "nav_reviews", "navon_reviews"]},
    {"title": "Explore insights",
     "text": "Explore customer sentiment, recurring themes, real customer quotations and important issues "
             "discovered by AI.",
     "page": "reviews",
     "targets": ["hero_insight", "card_ri_sent", "card_ri_themes", "nav_insights", "navon_insights"]},
    {"title": "Approve reports",
     "text": "Review your weekly product report and fee explanation. Approve them before the application creates "
             "a Notion entry and Gmail draft.",
     "page": None,
     "targets": ["nav_approval", "navon_approval", "nav_approval_pending", "navon_approval_pending"]},
]


def user_id() -> str:
    """Signed-in user's email when Streamlit auth is configured; otherwise the local single user."""
    try:
        if getattr(st.user, "is_logged_in", False) and st.user.get("email"):
            return f"user:{st.user.get('email')}"
    except Exception:
        pass
    return "local"


def status(ctx: Ctx) -> str | None:
    if ctx.settings.demo_mode:  # public showcase: visitors share one database, so remember per session only
        return st.session_state.get("tour_outcome")
    return ctx.repo.get_setting(user_id(), SETTING_KEY)


def init(ctx: Ctx) -> None:
    """Decide once per session whether to start the tutorial automatically."""
    if "tour_step" not in st.session_state:
        st.session_state["tour_step"] = 0 if status(ctx) is None else None


def replay() -> None:
    st.session_state["tour_step"] = 0


def _finish(outcome: str) -> None:
    ctx = get_ctx()
    if ctx.settings.demo_mode:
        st.session_state["tour_outcome"] = outcome
    else:
        ctx.repo.set_setting(user_id(), SETTING_KEY, outcome)
    st.session_state["tour_step"] = None


def _skip() -> None:
    _finish("skipped")


def _complete() -> None:
    _finish("completed")


def _move(delta: int) -> None:
    st.session_state["tour_step"] = max(1, min(len(STEPS), st.session_state.get("tour_step", 1) + delta))


@st.dialog("Welcome to Groww Feedback Intelligence", width="medium", on_dismiss=_skip)
def _welcome() -> None:
    html_block(
        '<p class="gfi-muted" style="font-size:1rem;margin-top:-0.4rem">Turn customer reviews into meaningful product '
        'insights with AI.</p><ul class="gfi-welcome" style="list-style:none;padding:0;margin:0.6rem 0 1rem">'
        f'<li>{icon("forum")}Analyse customer reviews</li>'
        f'<li>{icon("insights")}Discover customer themes and problems</li>'
        f'<li>{icon("task_alt")}Generate and approve product reports</li></ul>'
        '<div class="gfi-subtle">A three-step tour. You can replay it any time from Configuration.</div>')
    st.write("")
    a, b = st.columns(2)
    if a.button("Skip Tutorial", width="stretch", key="tour_skip_welcome"):
        _skip()
        st.rerun()
    if b.button("Get Started", type="primary", width="stretch", key="tour_start"):
        st.session_state["tour_step"] = 1
        st.rerun()


def render(current_page: str) -> None:
    """Draw the tutorial for the current session state. Call after the page has rendered."""
    step = st.session_state.get("tour_step")
    if step is None:
        return
    if step == 0:
        _welcome()
        return
    spec = STEPS[step - 1]
    if spec["page"] and current_page != spec["page"]:
        nav.go(spec["page"])  # reuse the existing page; the step needs its controls on screen
        return
    highlight(spec["targets"])
    with st.container(key="tour_card"):
        dots = "".join(f'<span class="{"on" if i < step else ""}"></span>' for i in range(len(STEPS)))
        html_block(f'<div class="gfi-tour-step">STEP {step} OF {len(STEPS)}</div>'
                   f'<div class="gfi-tour-t">{esc(spec["title"])}</div>'
                   f'<div class="gfi-tour-d">{esc(spec["text"])}</div>'
                   f'<div class="gfi-dots" role="progressbar" aria-valuemin="1" aria-valuemax="{len(STEPS)}" '
                   f'aria-valuenow="{step}">{dots}</div>')
        c1, c2, c3 = st.columns([1.1, 1, 1.3], vertical_alignment="center")
        c1.button("Skip", key="tour_skip", type="tertiary", on_click=_skip)
        c2.button("Previous", key="tour_prev", on_click=_move, args=(-1,), disabled=step == 1, width="stretch")
        if step < len(STEPS):
            c3.button("Next", key="tour_next", type="primary", on_click=_move, args=(1,), width="stretch")
        else:
            c3.button("Finish Tutorial", key="tour_finish", type="primary", on_click=_complete, width="stretch")
