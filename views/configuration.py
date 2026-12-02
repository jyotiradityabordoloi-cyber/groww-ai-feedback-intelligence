"""Configuration: integration status, source and workflow settings. Secrets are masked."""
from __future__ import annotations

import streamlit as st

from config import constants as C
from src.integrations.integration_status import integration_status
from src.retrieval.groww_sources import load_sources
from ui.components import banner, esc, html_block, page_header, pill, section_header


def mask(value: str, keep: int = 4) -> str:
    """Show only the first few characters (key type), never the secret part."""
    if not value:
        return "Not set"
    return esc(value[:keep]) + "••••••••"


def _card(title: str, status_html: str, rows: list[tuple[str, str]], note: str = "") -> str:
    dl = "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in rows)
    return (f'<div class="gfi-card"><div class="gfi-row between"><span class="gfi-theme-name">{esc(title)}</span>'
            f'{status_html}</div><dl class="gfi-meta" style="margin-top:10px">{dl}</dl>'
            + (f'<div class="gfi-subtle" style="margin-top:8px">{note}</div>' if note else "") + "</div>")


def _status(info: dict, ok_key: str = "configured") -> str:
    if "connected" in info:
        return pill("Connected", "green") if info["connected"] else pill("Connection failed", "red")
    return pill("Configured", "green") if info.get(ok_key) else pill("Not configured", "gray")


def render() -> None:
    from ui.context import get_ctx

    ctx = get_ctx()
    s = ctx.settings
    head, act = st.columns([4, 1], vertical_alignment="bottom")
    with head:
        page_header("Configuration", "Read from .env. Secrets are masked and never shown in full.",
                    icon_name="settings")
    with act:
        live = st.button("Check connections", key="cfg_live", width="stretch",
                         help="Read-only calls: lists Groq models, reads the Notion database, refreshes the Gmail token.")
    with st.spinner("Checking connections (read-only)…") if live else st.container():
        info = integration_status(s, live=live)
    if live:
        st.caption("Live check complete. Nothing was written.")

    problems = s.validate()
    for e in problems["errors"]:
        banner("Configuration error", esc(e), tone="red")

    # ----------------------------------------------------- help & tutorial
    from ui import onboarding

    tut = onboarding.status(ctx)
    with st.container(border=True, key="card_cfg_help"):
        h1, h2 = st.columns([4, 1], vertical_alignment="center")
        with h1:
            state_txt = {"completed": pill("Completed", "green"), "skipped": pill("Skipped", "gray")}.get(
                tut, pill("Not started", "amber"))
            html_block(f'<div class="gfi-row between"><span class="gfi-theme-name">Help & tutorial</span>{state_txt}'
                       '</div><div class="gfi-muted" style="font-size:0.88rem;margin-top:4px">A three-step tour of '
                       'collecting reviews, exploring insights and approving reports. It only appears automatically '
                       'on first use.</div>')
        with h2:
            st.button("Replay tutorial", key="cfg_replay", type="primary", icon=":material/play_circle:",
                      on_click=onboarding.replay, width="stretch")

    g, n = info["groq"], info["notion"]
    gm = info["gmail"]
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        html_block(_card("Groq (LLM)", _status(g), [
            ("API key", f'<span class="gfi-mono">{mask(s.groq_api_key)}</span>'),
            ("Model", f'<span class="gfi-mono">{esc(s.groq_model)}</span>'),
            ("Retries", esc(s.groq_max_retries)), ("Temperature", esc(s.groq_temperature)),
        ], esc(g.get("detail")) or "Without a key, reports are written with the built-in template."))
        html_block(_card("Notion", _status(n), [
            ("API key", f'<span class="gfi-mono">{mask(s.notion_api_key)}</span>'),
            ("Database", f'<span class="gfi-mono">{mask(s.notion_database_id)}</span>'),
            ("Expected name", esc(C.NOTION_DATABASE_NAME)),
            ("Write mode", "New dated entry per approved run; never overwrites"),
        ], esc(n.get("detail"))))
        html_block(_card("Google Play source", pill("Public data", "blue"), [
            ("App ID", f'<span class="gfi-mono">{esc(s.google_play_app_id)}</span>'),
            ("Country / language", f"{esc(s.google_play_country)} / {esc(s.google_play_language)}"),
            ("Review window", f"{s.review_window_weeks} weeks"), ("Max reviews", f"{s.max_reviews:,}"),
            ("Batch size", esc(s.review_batch_size)),
        ], "Reviewer names are never stored."))
    with c2:
        gm_status = (_status(gm) if "connected" in gm else
                     pill("Authorised", "green") if gm.get("authorised") else
                     pill("Client found, not authorised", "amber") if gm.get("configured") else pill("Not configured", "gray"))
        html_block(_card("Gmail (OAuth)", gm_status, [
            ("OAuth client", "credentials.json found" if gm.get("configured") else "credentials.json missing"),
            ("Token", "token.json found" if gm.get("authorised") else "Not authorised"),
            ("Scope", '<span class="gfi-mono">gmail.compose</span> (drafts only)'),
            ("Sending", "Not possible: there is no send tool"),
        ], esc(gm.get("detail"))))
        html_block(_card("Workflow", pill(s.app_env, "blue", dot=False), [
            ("Embeddings", f'{esc(s.embedding_backend)} · <span class="gfi-mono">{esc(s.embedding_model.split("/")[-1])}</span>'),
            ("Clustering", f"{esc(s.clustering_method)} · max {C.MAX_THEMES} themes"),
            ("Theme ranking", esc(s.theme_ranking)), ("Min fee evidence", f"{s.min_fee_evidence} reviews"),
            ("Limits", f"pulse ≤ {C.PULSE_MAX_WORDS} words · ≤ {C.FEE_MAX_BULLETS} bullets · "
                       f"{C.REQUIRED_OFFICIAL_SOURCES} official sources"),
            ("MCP transport", f'<span class="gfi-mono">{esc(s.mcp_transport)}</span>'),
        ]))
        html_block(_card("MCP write tools", pill("Approval-gated", "accent", dot=False), [
            ("Tool", '<span class="gfi-mono">append_weekly_pulse_to_notion</span>'),
            ("Tool", '<span class="gfi-mono">create_gmail_draft</span>'),
            ("Send email", "No tool exists"),
        ], "Each action re-checks your approval before it writes anything."))

    for w in problems["warnings"]:
        st.caption(f"Note: {w}")
    section_header("Official Groww source list", "Only these groww.in pages may support a fee explanation.")
    with st.expander("Show configured URLs by fee category"):
        for cat, urls in load_sources(s.official_sources_file).items():
            html_block(f'<div class="gfi-list-item"><b>{esc(cat.replace("_", " "))}</b>' + "".join(
                f'<div class="gfi-mono gfi-muted">{esc(u)}</div>' for u in urls) + "</div>")
